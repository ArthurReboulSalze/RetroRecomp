"""Share compilation discoveries as one ROM-free file.

An export holds, for each exact ROM identity, the numeric hints that the
user's own successful conversions added to the base's qualified paths, and the raw
gameplay observations not yet turned into hints by a conversion, as positions
in the ROM: no ROM byte, path, image or code. An import validates the file like the qualified
bank and adds it to a separate imported bank; every later conversion still
checks native code against the reference CPU, so a wrong hint costs at most
a fallback, never a different game. Paths fetched from the shared base before
a batch (`import_fetched`) join the same banks under the same checks.
"""

from __future__ import annotations

# knowledge_exchange.py is the entry point of its two parts (docs/STANDARDS.md rule 12): every name stays importable
# from here.
from .knowledge_document import (  # noqa: F401
    SYSTEMS, FORMAT, VERSION, LATEST_VERSION, READ_VERSIONS, SUFFIX, TITLE_LIMIT, CACHE_NAME, CONSOLE_LIMIT,
    DROPPED_KEYS, new_dropped, add_dropped, schema3_only, validate_mixed_payload, split_payload, _same_rom, _entries,
    _bundled, unknown_hints, without_known, adds_to, _side_bank, _imported_bank, _observation_bank, _merge,
    _observation_key, shareable_observations, _local_keys, CACHE_SCHEMA, _cache_path, clear_discoveries_cache,
    _read_cache, _load_cache, WATCH_PARTS, recount_reason, recount_line, CACHE_CHECKPOINT, _save_cache,
    _validated_payload, _signature, _empty_outcome, _current_engines, _collect_neo_geo, _collect_schema3, _collect_cps1,
    collect_knowledge, paths_to_v3, paths_from_v3, without_schema3_only, write_knowledge, game_document,
    export_knowledge, _shared_path, _contributions, pending_since_shared, forget_shared, mark_shared, read_exchange,
    validate_exchange, PATH_LIMIT, _path_key, discovery_paths, _unknown_observations, preview_import, import_knowledge,
    import_document, _valid_record, _salvaged_record, salvaged_record, import_fetched, _stored, merge_into,
    _import_document, report_game_key)
from .knowledge_base_archive import (  # noqa: F401
    BASE_FORMAT, BASE_PARTS_LIMIT, QUALIFIED_BY, ENGINE_LIMIT, canonical_bytes, record_engine, current_engines,
    record_to_v3, record_from_v3, entry_to_v3, base_entry, split_qualified, usable_part, INSTALLER_BASE,
    BASE_INDEX_FORMATS, BASE_INDEX_JSON_LIMIT, BASE_ENTRY_LIMIT, BASE_MANIFEST_LIMIT, BASE_ZIP_MEMBERS,
    BASE_UNPACKED_LIMIT, BASE_CEILING_HISTORY, BASE_DISK_MARGIN, base_unpacked_ceiling, BaseRoomError, require_room_for,
    BASE_ORIGINS, _GAME_KEY, _SHA256, _ENTRY_NAME, BaseArchiveError, installer_base_path, base_directory,
    qualified_bank_path, _atomic_write, _count, _short, parse_base_index, _member, read_archive_head, _installer_head,
    installer_base, _state_path, read_base_state, write_base_state, _downloaded_base, local_base, settle_local_base,
    BaseEntries, RESUME_KEPT, clean_leftovers, prune_entries, drop_held_entries, BASE_WRITERS, BASE_WAITING_BYTES,
    _write_flushed, apply_base_archive, base_facts, missing_entries, read_qualified_bank, write_qualified_bank)
