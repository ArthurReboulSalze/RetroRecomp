param([switch]$NoInstall)
$ErrorActionPreference = 'Stop'
$projectRoot = [System.IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
Push-Location -LiteralPath $projectRoot
try {
    # Each builder's last line is the file it made: the first time, in a fresh tree, it also says what it compiles.
    $creditsAudio = python tools/build_credits_audio.py | Select-Object -Last 1
    if ($LASTEXITCODE -ne 0) { throw 'La compilation du lecteur MOD a échoué.' }
    $playerGamepad = python -B tools/build_player_gamepad.py | Select-Object -Last 1
    if ($LASTEXITCODE -ne 0) { throw 'La compilation du contrôleur a échoué.' }
    # The window (gui/, Rust): the program the player starts, the converter appended to it below (make_one_file).
    $window = python -c "from pathlib import Path; from tools.prepare_publication import build_window; print(build_window(Path('.').resolve()))" | Select-Object -Last 1
    if ($LASTEXITCODE -ne 0) { throw 'La compilation de la fenêtre (gui) a échoué.' }
    python -c "from pathlib import Path; from retrorecomp.metadata import write_converter_version; write_converter_version(Path('.build/converter-version.txt'))"
    if ($LASTEXITCODE -ne 0) { throw 'Les métadonnées Windows sont indisponibles.' }
    # Bundle declared resources only; local game profiles and old logos stay local.
    $resourcePaths = @(python -c "from tools.prepare_publication import BUNDLED_FILES; print(chr(10).join(sorted(BUNDLED_FILES)))")
    if ($LASTEXITCODE -ne 0) { throw 'La liste des ressources est indisponible.' }
    $resourceArguments = @()
    foreach ($resourcePath in $resourcePaths) {
        $resourceArguments += '--add-data'
        $resourceDestination = [System.IO.Path]::GetDirectoryName($resourcePath)
        if ([string]::IsNullOrEmpty($resourceDestination)) { $resourceDestination = '.' }
        $resourceDestination = $resourceDestination.Replace('\', '/')
        $resourceArguments += ((Join-Path $projectRoot $resourcePath) + ';' + $resourceDestination)
    }
    # Public modules no application path imports yet must still be frozen:
    # a generated hook lists them (too many for the command line).
    python -c "from pathlib import Path; from tools.prepare_publication import write_module_hook; write_module_hook(Path('.build/packaging-hooks'))"
    if ($LASTEXITCODE -ne 0) { throw 'La liste des modules est indisponible.' }
    $resourceArguments += '--additional-hooks-dir'
    $resourceArguments += (Join-Path $projectRoot '.build\packaging-hooks')
    # The modules' forms its stamps read (stamp label v4): written from the same public sources, bundled at the root.
    python -c "from pathlib import Path; from tools.prepare_publication import write_module_forms; print(write_module_forms(Path('.build/packaging-forms')))"
    if ($LASTEXITCODE -ne 0) { throw 'Les formes des modules sont indisponibles.' }
    $resourceArguments += '--add-data'
    $resourceArguments += ((Join-Path $projectRoot '.build\packaging-forms\module-forms.json') + ';.')
    # What the converter never uses stays out, so its one unpacking writes less (packaging_exclude_args: Tk, Tcl,
    # Pillow's AVIF codec). Packaging is qualified with one PyInstaller (prepare_publication.PYINSTALLER_VERSION).
    python -c "import sys, PyInstaller; from tools.prepare_publication import PYINSTALLER_VERSION as v; sys.exit(0 if PyInstaller.__version__ == v else 'PyInstaller ' + PyInstaller.__version__ + ' found, ' + v + ' needed (tools/prepare_publication.py).')"
    if ($LASTEXITCODE -ne 0) { throw 'Version de PyInstaller inattendue.' }
    python -c "import sys, PIL; from tools.prepare_publication import PILLOW_VERSION as v; sys.exit(0 if PIL.__version__ == v else 'Pillow ' + PIL.__version__ + ' found, ' + v + ' needed: its notice is licenses/Pillow.md (tools/prepare_publication.py).')"
    if ($LASTEXITCODE -ne 0) { throw 'Version de Pillow inattendue.' }
    $excludeArguments = @(python -c "import json; from tools.prepare_publication import packaging_exclude_args; print(json.dumps(packaging_exclude_args()))" | ConvertFrom-Json)
    if ($LASTEXITCODE -ne 0 -or $excludeArguments.Count -lt 2) { throw 'La liste des modules exclus est indisponible.' }
    # A folder build: the window carries it and unpacks it once per version (tools/runtime_payload.py, gui/src/runtime.rs),
    # rather than a onefile converter that unpacks itself at every start.
    $pyinstallerArguments = @('--noconfirm', '--onedir', '--contents-directory', '_internal', '--windowed', '--name', 'Retro-Recomp',
        '--icon', "$projectRoot\assets\Retro-Recomp.ico",
        '--version-file', "$projectRoot\.build\converter-version.txt",
        '--add-binary', "$creditsAudio;credits-runtime",
        '--add-binary', "$playerGamepad;player-runtime",
        '--distpath', '.build/packaged', '--workpath', '.build/packaging', '--specpath', '.build') + $excludeArguments +
        $resourceArguments + @('RetroRecomp.py')
    # Over five hundred bundled files make a command longer than Windows accepts (32,767 characters):
    # the arguments go to PyInstaller through a file, the same ones in the same order.
    $argumentsFile = Join-Path $projectRoot '.build\pyinstaller-args.json'
    ConvertTo-Json -InputObject $pyinstallerArguments | Set-Content -LiteralPath $argumentsFile -Encoding UTF8
    python -c "import json, sys; import PyInstaller.__main__ as main; main.run(json.load(open(sys.argv[1], encoding='utf-8-sig')))" $argumentsFile
    if ($LASTEXITCODE -ne 0) { throw 'La compilation de Retro-Recomp.exe a échoué.' }
    # The one file: the window, with the converter's icon and version details, and the audited folder build appended.
    $oneFile = Join-Path $projectRoot '.build\packaged\Retro-Recomp.exe'
    python -X utf8 -c "import sys; from pathlib import Path; from tools.prepare_publication import make_one_file; print(make_one_file(*map(Path, sys.argv[1:5]), icon=Path(sys.argv[5]), version_file=Path(sys.argv[6]))['build'])" $window "$projectRoot\.build\packaged\Retro-Recomp" $oneFile $projectRoot "$projectRoot\assets\Retro-Recomp.ico" "$projectRoot\.build\converter-version.txt"
    if ($LASTEXITCODE -ne 0) { throw "L'assemblage de Retro-Recomp.exe a échoué." }
    # -NoInstall leaves Export untouched (checks of the packaged build only).
    if ($NoInstall) {
        Write-Output $oneFile
        return
    }
    python -X utf8 tools/install_converter.py $oneFile "$projectRoot\Export\Retro-Recomp.exe"
    if ($LASTEXITCODE -ne 0) { throw "L'installation de Retro-Recomp.exe a échoué." }
    Write-Output (Join-Path $projectRoot 'Export\Retro-Recomp.exe')
} finally {
    Pop-Location
}
