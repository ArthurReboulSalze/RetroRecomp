"""The two pinned engine checkouts of the 16-bit consoles, and their setup. The Mega Drive's holds the 68000 decoder and instruction bodies that
every machine with native 68000 steps reads; the Super Nintendo's is its own."""
from __future__ import annotations

from .conversion_common import pinned_checkout
from .core import ConversionError, run, serialized_setup, toolchain
from .paths import ROOT
from .platforms import build_executable, build_jobs, cmake_target_args, sdl_install, sdl_library

REPOSITORIES = {
    'md': ('mstan/segagenesisrecomp', '00c60bc855a7998f92e5614585d52bca8fffcaf2', 'segagenesisrecomp'),
    'snes': ('RetroPortingToolKit/snesrecomp', 'fb8cf15d9296c59e7653e495ef38c9136546e9c1', 'snesrecomp'),
}


@serialized_setup
def dependencies16(system_id: str, emit):
    from .platforms import require_backend
    require_backend(system_id)
    cmake, generator = toolchain()
    sdl = sdl_install()
    if not (sdl / sdl_library()).is_file():
        from .core import dependencies
        _, sdl, cmake, generator = dependencies(emit)
    repo, revision, directory = REPOSITORIES[system_id]
    checkout = ROOT / '.deps' / directory

    def git(*arguments, **options):
        return run(['git', *arguments], cwd=checkout, **options)

    def clone():
        emit(f'Downloading pinned {repo} sources…')
        run(['git', 'clone', '--no-checkout', f'https://github.com/{repo}.git', checkout], timeout=600)

    def pin():
        git('fetch', '--depth', '1', 'origin', revision, timeout=600)
        git('checkout', '--detach', revision)
    # A --no-checkout clone has an empty index/worktree, which Git reports as staged deletions. Populate our new
    # cache before the tracked-edit guard; never reset an existing source checkout.
    pinned_checkout(checkout, revision, git, present=(checkout / '.git').exists(), clone=clone, fill=pin,
                    upstream=repo, emit=emit, options=dict(timeout=600), submodules=False,
                    dirty=lambda: ConversionError(f'Dependency checkout has tracked edits: {checkout}'), dirty_first=True)
    engine = checkout
    if system_id == 'md':
        run(['git', 'submodule', 'update', '--init', '--depth', '1',
             'external/m68k-recomp-core', 'external/rbengine', 'external/z80-recomp-core'], cwd=engine, timeout=600)
        build = ROOT / '.build/megadrive-compiler'
        compiler = build_executable(build,'GenesisRecomp')
        if not compiler.is_file():
            run([cmake, '-S', engine / 'recompiler', '-B', build, '-G', generator, *cmake_target_args()], log=build / 'configure.log')
            run([cmake, '--build', build, '--config', 'Release', '--parallel', build_jobs()], log=build / 'build.log')
    else:
        compiler = None   # the Super Nintendo analysis runs inside the converter
    return engine, compiler, sdl, cmake, generator
