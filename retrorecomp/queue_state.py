"""Small local batch checkpoints, recovered explicitly through Convert.

ROMs and executables are never copied here. The definition is written when
the batch starts and again, whole, when rows join it while it runs (extend);
completed row numbers are checkpointed separately. An OS lock distinguishes
an interrupted run from another converter instance still doing useful work.
A run with no row left is deleted (`BatchJournal.delete`), its definition
first: what a kill leaves in between is cleaned at the next start (`recover`).
"""
from contextlib import suppress
from dataclasses import asdict
import json
import os
from pathlib import Path
import re
import threading
import time
from typing import NamedTuple
import uuid

from .library import atomic_json, atomic_text
from .platforms import target_id

MAX_BYTES = 16 * 1024 * 1024
MAX_ITEMS = 8192
UNREAD = '.unread'            # a saved file that could not be read, kept (set_aside)


def _read(path, limit=None):
    limit = MAX_BYTES if limit is None else limit
    with path.open('rb') as stream:
        raw = stream.read(limit + 1)
    if len(raw) > limit:
        raise ValueError('Batch recovery file exceeds its size limit.')
    return json.loads(raw)


def set_aside(path) -> str:
    """A saved file that cannot be read is kept under another name, never written over: that name ('' when it cannot be renamed)."""
    path = Path(path)
    kept = path.with_name(f'{path.stem}-{time.strftime("%Y%m%d-%H%M%S")}{UNREAD}')
    try:
        os.replace(path, kept)
    except OSError:
        return ''
    return kept.name


def _lock(path):
    stream = path.open('a+b')
    try:
        if os.name == 'nt':
            import msvcrt
            stream.seek(0);msvcrt.locking(stream.fileno(),msvcrt.LK_NBLCK,1)
        else:
            import fcntl
            fcntl.flock(stream,fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BaseException:
        stream.close();raise
    return stream


class BatchJournal:
    def __init__(self, path, stream, definition, done=None):
        self.path,self.stream,self.definition=path,stream,definition
        self.done=dict(done or {})
        self.lock=threading.RLock()         # the line's threads and the window's requests both settle rows
        self._places={}                     # {(file, game): its numbers}, over the rows counted in `_placed`
        self._placed=0

    @staticmethod
    def rows(items):
        rows=[]
        for item in items:
            row=asdict(item)
            row.update(path=str(item.path),cover=str(item.cover) if item.cover else None)
            rows.append(row)
        return rows

    @classmethod
    def create(cls, directory, items, output):
        if not 1 <= len(items) <= MAX_ITEMS:
            raise ValueError('Batch recovery supports 1–8192 rows.')
        directory.mkdir(parents=True,exist_ok=True)
        rows=cls.rows(items)
        definition={'schema':1,'target':target_id(),'output':str(output.resolve()),'items':rows}
        if len(json.dumps(definition).encode('utf-8')) > MAX_BYTES:
            raise ValueError('Batch recovery file exceeds its size limit.')
        path=directory/(uuid.uuid4().hex+'.json');stream=_lock(path.with_suffix('.lock'))
        journal=cls(path,stream,definition)
        try:
            journal.save(False)             # the definition last: the run exists from that moment, whole
            atomic_json(path,definition);return journal
        except BaseException:
            journal.delete();raise

    def extend(self, items):
        """Rows that joined the running batch (live_queue): the definition is written again with them at its end, so
        their numbers follow the first rows' and a crash recovers them too. Same schema: an older reader sees a batch."""
        if not items:return
        with self.lock:
            rows=self.definition['items']+self.rows(items)
            if len(rows) > MAX_ITEMS:
                raise ValueError('Batch recovery supports 1–8192 rows.')
            definition={**self.definition,'items':rows}
            if len(json.dumps(definition).encode('utf-8')) > MAX_BYTES:
                raise ValueError('Batch recovery file exceeds its size limit.')
            atomic_json(self.path,definition)
            self.definition=definition

    @property
    def progress(self):
        return self.path.with_suffix('.progress.json')

    @property
    def unfinished(self):
        """A row of this run was neither converted nor removed."""
        return len(self.done) < len(self.definition['items'])

    def save(self, finished):
        with self.lock:
            atomic_json(self.progress,{'schema':1,'finished':bool(finished),'done':self.done})

    def result(self, index, value):
        if type(index) is not int or not 0 <= index < len(self.definition['items']):
            raise ValueError('Invalid batch recovery row.')
        if value['status']=='stopped':return        # killed by « Stop now »: still to convert
        with self.lock:
            self.done[str(index)]=value['status'];self.save(False)

    def places(self):
        """{(file, game in it): the numbers of its rows} (docs/ARCHITECTURE.md, « Variants »: two games of one archive share a path)."""
        items=self.definition['items']
        for index in range(self._placed,len(items)):
            row=items[index]
            self._places.setdefault((row['path'],row.get('variant','')),[]).append(index)
        self._placed=len(items)
        return self._places

    def settle(self, rows, status):
        """Rows ((file, game)) this run has nothing more to do for, whatever their number in one write."""
        with self.lock:
            places=self.places()
            fresh=[str(index) for row in rows for index in places.get(row,()) if str(index) not in self.done]
            if not fresh:return
            self.done.update(dict.fromkeys(fresh,status))
            self.save(False)

    def finish(self, record):
        """The run ended: deleted when nothing is left of it, else still held, for this window or the next start."""
        if record.get('pending',0)==0 or not self.unfinished:self.discard()
        else:self.save(False)

    def discard(self):
        try:self.save(True)                 # a definition that cannot be deleted now (held by an antivirus) says it is over
        finally:self.delete()

    def delete(self):
        """This run's files, its definition first: without it there is no run, whatever a kill leaves of the others."""
        with self.lock:
            stream,self.stream=self.stream,None
            _delete_run(self.path.parent,_stem(self.path),stream)

    def close(self):
        if self.stream is not None:
            self.stream.close();self.stream=None

    def pending_items(self):
        from .batch import BatchItem
        result=[]
        for index,row in enumerate(self.definition['items']):
            if str(index) in self.done:continue
            values={**row,'path':Path(row['path']),'cover':Path(row['cover']) if row['cover'] else None}
            result.append(BatchItem(**values))
        return result


class UnfinishedRuns:
    """The unfinished runs this converter holds, newest first: those its start found (`recover`) and those stopped since. A row
    converted or removed is settled in every run that has it; a run left with no row is deleted. So a row never comes back from an
    older run once a newer one, or the player, settled it."""

    def __init__(self, journals=()):
        self.journals=list(journals)
        self.lock=threading.RLock()         # the line's threads and the window's requests both settle rows

    def __len__(self):
        return len(self.journals)

    def __bool__(self):
        return bool(self.journals)

    def add(self, journal):
        with self.lock:self.journals.insert(0,journal)

    def pending_items(self):
        """The rows left; one that two runs hold comes from the newer, with its choices."""
        found,newer=[],set()
        for journal in self.journals:
            left=[item for item in journal.pending_items() if (str(item.path),item.variant) not in newer]
            newer.update((str(item.path),item.variant) for item in left)
            found.extend(left)
        return found

    def settle(self, rows, status):
        if status=='stopped':return
        rows=set(rows)
        with self.lock:
            for journal in list(self.journals):
                journal.settle(rows,status)
                if not journal.unfinished:
                    self.journals.remove(journal);journal.discard()

    def discard(self):
        """All of them are over, whatever rows they still had."""
        with self.lock:
            while self.journals:self.journals.pop().discard()

    def close(self):
        for journal in self.journals:journal.close()


# The fields every saved queue row has had; the others have a default (`BatchItem`).
REQUIRED_FIELDS = frozenset(('path', 'title', 'system', 'sha256', 'size', 'error', 'cover'))


def _stem(path):
    """The name all the files of one run share (its definition, its progress, its lock, what an interrupted write leaves)."""
    return path.name.split('.',1)[0]


def _delete_run(directory, stem, stream):
    """The files of one run, whose lock `stream` holds: the definition first (while it is there, the run's progress must be too), the
    lock last, closed just before (Windows deletes no open file)."""
    definition,lock=directory/(stem+'.json'),directory/(stem+'.lock')
    try:
        definition.unlink(missing_ok=True)
        for path in directory.glob(stem+'.*'):
            if path!=lock and path.suffix!=UNREAD:
                with suppress(OSError):path.unlink(missing_ok=True)
    except OSError:
        if stream is not None:stream.close()
        return                              # in use: its progress says it is over, the next start deletes it
    if stream is not None:stream.close()
    with suppress(OSError):lock.unlink(missing_ok=True)


def recover(directory, note=lambda name: None):
    """The unfinished runs of `directory`, reserved for this converter (UnfinishedRuns), or None; no ROM is opened or identified.

    Every file of the folder is settled here: a run of another living converter (its lock is held) or of another system is left
    alone; a finished one is deleted, with what a kill left of a run being created or deleted; one that cannot be read is kept
    under another name, which `note` receives. A row two runs hold belongs to the newer one, finished or not: the older run's is
    settled (up to 1.15.6 a run stopped, then converted again, came back at a later start)."""
    try:
        names=[path for path in directory.iterdir() if path.suffix!=UNREAD]
        definitions=[path for path in names if path.suffix=='.json' and not path.name.endswith('.progress.json')]
        definitions.sort(key=lambda path:path.stat().st_mtime_ns,reverse=True)
    except OSError:
        return None
    for stem in {_stem(path) for path in names}-{_stem(path) for path in definitions}:
        with suppress(OSError):_delete_run(directory,stem,_lock(directory/(stem+'.lock')))
    held=[]
    for path in definitions:
        try:stream=_lock(path.with_suffix('.lock'))
        except OSError:continue
        try:held.append((path,stream,_checkpoint(path)))
        except OSError:stream.close()       # its progress cannot be read now: the next start will
    last=max((number for number,(_,_,(finished,_)) in enumerate(held) if not finished),default=-1)
    newer,kept,over=set(),[],[]
    for number,(path,stream,(finished,done)) in enumerate(held):
        if number>last:over.append((path,stream));continue
        try:journal=_run(path,stream,done)
        except OSError:stream.close();continue
        except (ValueError,KeyError,TypeError,AttributeError):
            if finished:over.append((path,stream));continue
            name=set_aside(path)
            if name:
                note(name);_delete_run(directory,_stem(path),stream)
            else:stream.close()
            continue
        if journal is None:stream.close();continue      # another system's, in a data folder two share
        if not finished:
            try:journal.settle(newer,'superseded')
            except OSError:pass                          # settled again at the next start
        newer.update(journal.places())
        if finished or not journal.unfinished:over.append((path,stream))
        else:kept.append(journal)
    # last: until here a kill leaves each older run beside the newer one that settles its rows
    for path,stream in over:_delete_run(directory,_stem(path),stream)
    return UnfinishedRuns(kept) if kept else None


def _checkpoint(path):
    """(finished, {row number: status}) of a run. Nothing done when it has no progress yet (1.15.6 wrote it after the definition) or
    one that cannot be understood: its rows are converted again rather than lost."""
    try:
        checkpoint=_read(path.with_suffix('.progress.json'))
        if (checkpoint['schema']!=1 or type(checkpoint['finished']) is not bool or not isinstance(checkpoint['done'],dict)
                or not all(isinstance(status,str) for status in checkpoint['done'].values())):
            return False,{}
        return checkpoint['finished'],checkpoint['done']
    except (FileNotFoundError,ValueError,KeyError,TypeError):
        return False,{}


def _run(path, stream, done):
    """The run `path` defines, checked: ValueError (or the like) when it cannot be read, None for another system's."""
    definition=_read(path)
    if definition['schema']!=1:raise ValueError('Unknown batch recovery schema.')
    if definition['target']!=target_id():return None
    if (not Path(definition['output']).is_absolute()
            or not isinstance(definition['items'],list) or not 1<=len(definition['items'])<=MAX_ITEMS):
        raise ValueError('Invalid batch recovery definition.')
    from .batch import BatchItem
    from .systems import system_ids
    fields=set(BatchItem.__dataclass_fields__)
    consoles=('',)+system_ids()
    for row in definition['items']:
        # A queue saved before a field was added (`refusal`, `variant`: 1.15.0) is still read; that field takes its default.
        if (not isinstance(row,dict) or not set(row)<=fields or not REQUIRED_FIELDS<=set(row) or not isinstance(row['path'],str)
                or not Path(row['path']).is_absolute()
                or not isinstance(row['title'],str) or not isinstance(row['system'],str)
                or row['system'] not in consoles
                or not isinstance(row['sha256'],str)
                or row['sha256'] and not re.fullmatch('[0-9a-f]{64}',row['sha256'])
                or row['cover'] is not None and not isinstance(row['cover'],str)
                or not isinstance(row.get('variant',''),str) or not isinstance(row.get('refusal',''),str)):
            raise ValueError('Invalid batch recovery item.')
    count=len(definition['items'])
    return BatchJournal(path,stream,definition,
                        {index:status for index,status in done.items() if index.isdecimal() and int(index)<count})


# ---------------------------------------------------------------------------
# Concurrent conversions per console.
#
# The shared value (Options > General) stays the default and the overall cap;
# a console may lower it. batch.convert_batch takes one number of workers for
# the whole queue and is a game-side module, so a queue that mixes consoles with
# different numbers is cut into groups, each run by one convert_batch with its
# own number. Groups never run more games together than the shared value.
# ---------------------------------------------------------------------------

def normalize_console_jobs(raw):
    """The well-formed entries of the saved per-console numbers: 1 to what this PC may run, known consoles."""
    from .core_budget import max_conversions
    from .scan_levels import CONSOLES
    if not isinstance(raw, dict):
        return {}
    return {console: value for console, value in raw.items() if console in CONSOLES
            and type(value) is int and 1 <= value <= max_conversions()}


def console_jobs(shared, per_console, console):
    """Games of one console converted at once: its own number, never above the shared one."""
    return min(per_console.get(console, shared), shared)


class JobGroup:
    """Rows of the queue converted together, with the workers they get."""

    def __init__(self, console, rows, jobs):
        self.console, self.rows, self.jobs = console, rows, jobs

    @property
    def need(self):
        # Workers that can really be busy at once; what the shared cap counts.
        return min(self.jobs, len(self.rows))


def job_groups(items, shared, per_console):
    """Cut the queue into groups, in the order each first appears.

    A console whose number is below the shared one has a group of its own;
    every other row, whatever its console, stays in one group with the shared
    number: with nothing set, the queue is a single group, as before.
    """
    own = {console for console, value in per_console.items() if min(value, shared) < shared}
    groups = {}
    for index, item in enumerate(items):
        groups.setdefault(item.system if item.system in own else '', []).append(index)
    return [JobGroup(console, rows, console_jobs(shared, per_console, console) if console else shared)
            for console, rows in groups.items()]


class GroupCancel:
    """The queue's cancel event as one group sees it.

    convert_batch clears the process-wide Stop flag when it starts, unless its
    caller passes clear_stop=False (the window does). A group that starts just
    after "Stop now" would clear it for the games already running, so a group that
    sees the cancel raises that flag again when Stop now was chosen.
    """

    def __init__(self, cancel, now=None):
        self.cancel, self.now = cancel, now

    def is_set(self):
        if not self.cancel.is_set():
            return False
        if self.now is not None and self.now.is_set():
            from .core import stop_processes, stop_requested
            if not stop_requested():
                stop_processes()
        return True


def merge_records(items, results, groups, records, shared, elapsed, output):
    """One summary for the queue, from the groups' own summaries and the results by row."""
    from . import __version__
    from datetime import datetime, timezone
    games = [result for result in results if result is not None]
    total = lambda key: sum(record.get(key, 0) for record in records)
    stopped = total('stopped')
    return {"tool": "Retro-Recomp", "version": __version__,
            "created_utc": datetime.now(timezone.utc).isoformat(), "output": str(output),
            "requested": len(items), "jobs": shared,
            "cancelled": len(records) < len(groups) or any(record.get('cancelled') for record in records),
            # Rows of a group that never started, or killed by Stop, were not converted.
            "pending": len(items) - len(games) + stopped, "stopped": stopped,
            "succeeded": total('succeeded'), "failed": total('failed'),
            "unrecognized": total('unrecognized'), "skipped": total('skipped'), "measured": total('measured'),
            "duplicates": total('duplicates'), "games": games,
            "existing": total('existing'), "current": total('current'),
            "pending_installations": total('pending_installations'),
            "elapsed_seconds": round(elapsed, 3)}


def memory_wait_line(system_id: str, running: int) -> str:
    """The log line of a conversion kept waiting for memory, in English: ``PlayStation: waiting for memory (3 running)``. The
    window shows it in the player's language (i18n.LOG_SENTENCES, key ``waiting_for_memory``, the count in place of {log})."""
    try:
        from .systems import get_profile
        name = get_profile(system_id).name
    except (ValueError, ImportError):
        name = system_id or 'Conversion'
    return f'{name}: waiting for memory ({running} running)'


def convert_in_groups(items, output, *, jobs, per_console=None, cancel=None, stop_now=None,
                      on_event=lambda kind, index, value: None, emit=print, convert=None, **options):
    """convert_batch (see below) with the memory waits of core_budget.admission told to `emit`: when a conversion waits
    more than a few seconds for memory, one line says so (waiting for memory, n running)."""
    from . import core_budget
    with core_budget.wait_notices(lambda system_id, running: emit(memory_wait_line(system_id, running))):
        return _convert_in_groups(items, output, jobs=jobs, per_console=per_console, cancel=cancel, stop_now=stop_now,
                                  on_event=on_event, emit=emit, convert=convert, **options)


def _convert_in_groups(items, output, *, jobs, per_console=None, cancel=None, stop_now=None,
                       on_event=lambda kind, index, value: None, emit=print, convert=None, **options):
    """convert_batch for a queue whose consoles may have their own number of workers.

    With no console below the shared value this is one convert_batch call, as
    before. Otherwise each group runs its own, together while their workers fit
    in `jobs` (a group waits for room; the first that fits starts), with events
    by row of the whole queue, one cancel and one summary.
    """
    if convert is None:
        from .batch import convert_batch as convert
    plan = job_groups(items, jobs, per_console or {})
    if len(plan) <= 1:
        return convert(items, output, cancel=cancel, on_event=on_event, emit=emit,
                       jobs=plan[0].jobs if plan else jobs, **options)
    import time
    from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
    from threading import Event, Lock
    started = time.perf_counter()
    cancel = cancel if cancel is not None else Event()
    results, records, lock = [None] * len(items), [], Lock()

    def run(group):
        def forward(kind, local, value):
            # The handler was written for one scheduler thread: one at a time.
            with lock:
                row = group.rows[local]
                if kind == 'result':
                    results[row] = value
                on_event(kind, row, value)
        return convert([items[row] for row in group.rows], output, cancel=GroupCancel(cancel, stop_now),
                       on_event=forward, emit=emit, jobs=group.jobs, **options)

    waiting, running, load, failure = list(plan), {}, 0, None
    with ThreadPoolExecutor(max_workers=len(plan), thread_name_prefix='retro-recomp-group') as pool:
        while waiting or running:
            if failure is None and not cancel.is_set():
                for group in list(waiting):
                    if load + group.need <= jobs:
                        waiting.remove(group)
                        load += group.need
                        running[pool.submit(run, group)] = group
            if not running:
                break
            finished, _ = wait(running, return_when=FIRST_COMPLETED)
            for future in sorted(finished, key=lambda value: running[value].rows[0]):
                load -= running.pop(future).need
                try:
                    records.append(future.result())
                except Exception as exc:
                    failure = failure or exc
    if failure is not None:
        raise failure
    record = merge_records(items, results, plan, records, jobs, time.perf_counter() - started,
                           Path(output).resolve())
    directory = Path(output).resolve() / "datas"
    directory.mkdir(parents=True, exist_ok=True)
    atomic_json(directory / "Retro-Recomp-batch.json", record)
    return record


def run_limited(entries, console, jobs, per_console, work, finished):
    """Run work(entry) with at most `jobs` at once and `per_console` of one console.

    Entries start in order, each when its console has a free place. finished(entry,
    future) is called here as each one ends. (Reconvert from the collection.)
    """
    from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
    waiting, running, busy = list(entries), {}, {}
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        while waiting or running:
            for entry in list(waiting):
                if len(running) >= jobs:
                    break
                kind = console(entry)
                if busy.get(kind, 0) < console_jobs(jobs, per_console, kind):
                    waiting.remove(entry)
                    busy[kind] = busy.get(kind, 0) + 1
                    running[pool.submit(work, entry)] = entry
            done, _ = wait(running, return_when=FIRST_COMPLETED)
            for future in done:
                entry = running.pop(future)
                busy[console(entry)] -= 1
                finished(entry, future)


# The queue as the player left it (F-V12, 1.15.4): its rows' files and what each row holds of the player's choices, written as the
# queue changes and when the window closes, read at the next start (the window's « Load the ROMS folder at start » adds that
# folder's games to it). Schema 2 (1.15.5) also keeps, per row, what reading its file found (`ident`: the game's identity, title and
# machine, or why there is none; never ROM bytes) with the file's size and modification time (`file`): a file unchanged since is
# restored from it without being read or hashed again, a file changed or new is read as a drop is. Schema 1 files are still read
# (no `ident`: every file is read). Since 1.20.0 the file is compact and says with which `reading` its readings were made.
QUEUE_FILE = 'queue.json'
QUEUE_SCHEMA = 2
ALSO_FOR = ('android',)                  # what a row may make beside the PC's game (BatchItem.also_for)
QUEUE_SCHEMAS = (1, 2)
# The most a saved queue holds; a longer one says so (bridge save_queue). The bytes are the writer's limit as well as the reader's.
MAX_QUEUE_ROWS = 200_000
QUEUE_BYTES = 256 * 1024 * 1024
IDENT_TEXT = ('title', 'system', 'sha256', 'video_hint', 'selected_system', 'file_title', 'error', 'refusal')
IDENT_FLAGS = ('title_checked', 'unknown', 'skipped')
# Raised when reading the same file can give another row than before (another machine, title, identity, refusal): the readings saved
# with an older number are dropped and the files read again, once. tests/test_reading_revision.py fails when the code that
# recognises a file changes, until this number or its pins say that the change was looked at.
# 2 (1.20.0): a ColecoVision cartridge dumped as `.bin` or `.rom` is recognised in any folder.
# 3 (1.20.0): a playlist of PlayStation discs is read whole (each disc checked, a disc in its own ZIP read): only `.m3u` is read again.
# 4 (1.20.0): two CPS-1 sets refused until now are taken (Street Fighter II World and USA 910228, sf2ee and sf2ue): only `.zip` is
#   read again.
# 5 (1.20.0): an Amiga WHDLoad install on a hard-disk image (`.hdf`) is read (it was an unread format): only `.hdf` is read again.
# 6 (1.20.0): a zipped disc that holds its `.sbi` record is taken: only `.zip` is read again.
# 7 (1.20.0): the romsets of Mitchell's board (Pang, Super Pang, Block Block, Dokaben, Capcom's quizzes) are taken: only `.zip` is
#   read again.
# 8 (1.20.0): a game on Amiga floppy disks (`.adf`, `.adz`, `.dms`, or a `.zip` or an `.m3u` of them) is the Amiga's, refused until now: only
#   those are read again.
# 9 (1.20.0): a playlist of Atari ST disks is the Atari ST's, refused until now: only `.m3u` is read again.
# 10 (1.20.0): the discs of the Amiga CD32 and of the Commodore CDTV are read: a `.bin` track without its sheet, refused until now, is read
#   again (a `.cue`, a `.chd` or an `.iso` that gave no game is always read again: ANSWERED_AGAIN).
# 13 (1.20.0): a WHDLoad slave named as an AGA game's without the flag is the Amiga 1200's, the Amiga 500's until now: only `.lha`, `.lzh` and
#   `.hdf` are read again.
# 14 (1.20.0): the discs of the Sega Saturn are read: a `.bin` image without its sheet, refused until now, is read again (the other
#   containers that gave no game always are: ANSWERED_AGAIN). 11 was this change alone, in developer builds; no build carried 12.
# 15 (1.21): a .mgw file is an LCD handheld's, refused until now: only `.mgw` is read again (a ZIP that gave no game always is: ANSWERED_AGAIN).
READING_REVISION = 15
# An older revision whose difference touches a few kinds of file only: {number: the suffixes read again}. The other readings stay
# good, so a large library on a network drive is not read whole for it. A revision that is not here is dropped whole.
READ_AGAIN_SINCE = {1: ('.bin', '.rom', '.m3u', '.zip', '.hdf', '.adf', '.adz', '.dms', '.lha', '.lzh', '.mgw'),
                    2: ('.bin', '.m3u', '.zip', '.hdf', '.adf', '.adz', '.dms', '.lha', '.lzh', '.mgw'),
                    3: ('.bin', '.m3u', '.zip', '.hdf', '.adf', '.adz', '.dms', '.lha', '.lzh', '.mgw'),
                    4: ('.bin', '.m3u', '.zip', '.hdf', '.adf', '.adz', '.dms', '.lha', '.lzh', '.mgw'),
                    5: ('.bin', '.m3u', '.zip', '.adf', '.adz', '.dms', '.lha', '.lzh', '.hdf', '.mgw'),
                    6: ('.bin', '.m3u', '.zip', '.adf', '.adz', '.dms', '.lha', '.lzh', '.hdf', '.mgw'),
                    7: ('.bin', '.m3u', '.zip', '.adf', '.adz', '.dms', '.lha', '.lzh', '.hdf', '.mgw'),
                    8: ('.bin', '.m3u', '.lha', '.lzh', '.hdf', '.mgw'),
                    9: ('.bin', '.lha', '.lzh', '.hdf', '.mgw'),
                    10: ('.bin', '.lha', '.lzh', '.hdf', '.mgw'),
                    11: ('.lha', '.lzh', '.hdf', '.mgw'),
                    13: ('.bin', '.mgw'),
                    14: ('.mgw',)}
# Written by a converter that saved its version in place of this number: the readings it made are those of revision 1.
READING_OF_VERSION = {'1.15.6': 1}
# Why such a file gives no game may change without it: it names other files (a playlist's discs, a sheet's tracks), or a tool that
# was missing reads it (a CHD, an adventure in a ZIP or on a disc).
ANSWERED_AGAIN = ('.m3u', '.cue', '.ccd', '.chd', '.iso', '.img', '.pbp', '.zip')


def _kept_reading(item) -> bool:
    """What reading this row's file found holds as long as the file is the same: a game read cleanly, or a file no machine
    recognises or takes. An error of any other kind (a drive that failed, a missing tool, a set beside it) is read again."""
    if getattr(item, 'unknown', False) or getattr(item, 'skipped', False) or getattr(item, 'refusal', ''):
        return Path(item.path).suffix.casefold() not in ANSWERED_AGAIN
    return bool(getattr(item, 'system', '') and getattr(item, 'sha256', '') and not getattr(item, 'error', ''))


def queue_row(item) -> dict:
    """What the queue keeps of one row: its file, its game in that file, the console menu's choice, its video timing and box art,
    and, for a file whose size and time were taken before the reading (`item.file_stat`), what the reading found
    (`_kept_reading`)."""
    cover = getattr(item, 'cover', None)
    row = {'path': str(item.path), 'variant': getattr(item, 'variant', '') or '',
           'system': getattr(item, 'selected_system', '') or '', 'video': getattr(item, 'standard_override', None),
           'cover': str(cover) if cover else None}
    if getattr(item, 'replace_earlier', False):
        row['replace_earlier'] = True           # « Replace » for the disc exes made before (earlier_exports); absent: « Keep both »
    if getattr(item, 'also_for', ()):
        row['also_for'] = list(item.also_for)   # « PC and Android »; absent: the PC's game alone
    stat = getattr(item, 'file_stat', None)
    if stat and _kept_reading(item):
        row['file'] = [int(stat[0]), int(stat[1])]
        found = {**{name: getattr(item, name, '') or '' for name in IDENT_TEXT}, 'size': int(getattr(item, 'size', 0) or 0),
                 **{name: bool(getattr(item, name, False)) for name in IDENT_FLAGS}}
        row['ident'] = {name: value for name, value in found.items() if value}       # what is left out is empty (`_ident`)
    return row


def save_queue(path, rows) -> bool:
    """Write the queue's rows (queue_row), atomically; False when they cannot be written (the file stays as it was)."""
    from . import __version__
    text = json.dumps({'schema': QUEUE_SCHEMA, 'app': __version__, 'reading': READING_REVISION,
                       'rows': list(rows)[:MAX_QUEUE_ROWS]}, separators=(',', ':'))        # ASCII: a path may hold any character
    if len(text) > QUEUE_BYTES:
        return False
    try:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        atomic_text(Path(path), text)
        return True
    except OSError:
        return False


def _ident(value, file) -> dict | None:
    """A saved reading, when well formed (and its file's size and time with it); None otherwise: the file is then read."""
    from .systems import system_ids
    if not (isinstance(value, dict) and isinstance(file, list) and len(file) == 2
            and all(type(number) is int for number in file)):
        return None
    if not (all(isinstance(value.get(name, ''), str) for name in IDENT_TEXT) and type(value.get('size', 0)) is int
            and all(isinstance(value.get(name, False), bool) for name in IDENT_FLAGS)):
        return None
    ident = {**{name: value.get(name, '') for name in IDENT_TEXT}, 'size': value.get('size', 0),
             **{name: value.get(name, False) for name in IDENT_FLAGS}}
    if ident['error']:
        return ident if ident['system'] in ('', *system_ids()) else None
    return ident if ident['system'] in system_ids() and re.fullmatch('[0-9a-f]{64}', ident['sha256']) else None


class QueueRead(NamedTuple):
    """A saved queue as read: its rows, how many could not be understood, and whether the whole file could not."""
    rows: list
    refused: int = 0
    damaged: bool = False


def read_queue(path) -> QueueRead:
    """The rows `save_queue` wrote, each checked. A row of schema 2 carries `ident` and `file` (its reading and its file's size and
    time) when it was read with today's READING_REVISION; otherwise the row stays and its file is read again. No file: no rows.
    OSError when the file is there and cannot be read now."""
    try:
        data = _read(Path(path), QUEUE_BYTES)
    except FileNotFoundError:
        return QueueRead([])
    except ValueError:
        return QueueRead([], damaged=True)
    if not isinstance(data, dict) or data.get('schema') not in QUEUE_SCHEMAS or not isinstance(data.get('rows'), list):
        return QueueRead([], damaged=True)
    made_with = data.get('reading', READING_OF_VERSION.get(str(data.get('app'))))
    again = () if made_with == READING_REVISION else READ_AGAIN_SINCE.get(made_with) if isinstance(made_with, int) else None
    trusted = data['schema'] == QUEUE_SCHEMA and again is not None
    rows = []
    for row in data['rows']:
        if not (isinstance(row, dict) and isinstance(row.get('path'), str) and Path(row['path']).is_absolute()
                and isinstance(row.get('variant', ''), str) and isinstance(row.get('system', ''), str)
                and isinstance(row.get('video'), (str, type(None))) and isinstance(row.get('cover'), (str, type(None)))):
            continue
        kept = {'path': row['path'], 'variant': row.get('variant', ''), 'system': row.get('system', ''),
                'video': row.get('video'), 'cover': row.get('cover')}
        if row.get('replace_earlier') is True:
            kept['replace_earlier'] = True
        if isinstance(row.get('also_for'), list) and (also := [one for one in row['also_for'] if one in ALSO_FOR]):
            kept['also_for'] = also
        ident = _ident(row.get('ident'), row.get('file')) if trusted and Path(row['path']).suffix.casefold() not in again else None
        if ident is not None:
            kept['ident'], kept['file'] = ident, list(row['file'])
        rows.append(kept)
    return QueueRead(rows, len(data['rows']) - len(rows))


def saved_queue(path) -> list[dict]:
    """The rows of `read_queue`; [] for a file that cannot be read."""
    try:
        return read_queue(path).rows
    except OSError:
        return []


def by_file(rows, held=frozenset()) -> dict:
    """{normalised path: {game in the file: row}} of the saved rows that are not in the queue already (`held`: (normalised path, game)
    of each): the rows of an unfinished run (`recover`) are restored first and win, row by row; the saved queue brings the rest."""
    choices = {}
    for row in rows:
        place = os.path.normcase(row['path'])
        if (place, row['variant']) not in held:
            choices.setdefault(place, {})[row['variant']] = row
    return choices


def reachable(choices) -> tuple[dict, list[str]]:
    """Of the files of `choices` (by_file), those that can be reached now: ({normalised path: (size, modification time)}, their
    paths). A drive or a share that does not answer is asked once, not once per file."""
    stats, found, drives = {}, [], {}
    for place, games in choices.items():
        file = next(iter(games.values()))['path']
        drive = os.path.normcase(Path(file).anchor)
        if drives.get(drive) is False:
            continue
        try:
            info = os.stat(file)
        except OSError:
            if drive not in drives:
                drives[drive] = os.path.isdir(drive)
            continue
        drives[drive] = True
        stats[place] = (info.st_size, info.st_mtime_ns)
        found.append(file)
    return stats, found


class QueueSaver:
    """Writes the queue off the requests' thread: `changed` asks for a write within SAVE_AFTER seconds, one for all the changes of
    that time; `stop` before the last write, made by the one who closes."""
    SAVE_AFTER = 1.0

    def __init__(self, write):
        self.write, self.lock, self.timer, self.stopped = write, threading.Lock(), None, False

    def changed(self):
        with self.lock:
            if self.timer is None and not self.stopped:
                self.timer = threading.Timer(self.SAVE_AFTER, self.run)
                self.timer.daemon, self.timer.name = True, 'retro-recomp-queue'
                self.timer.start()

    def run(self):
        with self.lock:
            self.timer = None                   # a change from now on asks for another write
        self.write()

    def stop(self):
        with self.lock:
            self.stopped = True
            if self.timer is not None:
                self.timer.cancel()
