param([switch]$NoInstall)
$ErrorActionPreference = 'Stop'
$projectRoot = [System.IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
Push-Location -LiteralPath $projectRoot
try {
    $creditsAudio = python tools/build_credits_audio.py
    if ($LASTEXITCODE -ne 0) { throw 'La compilation du lecteur MOD a échoué.' }
    $playerGamepad = python -B tools/build_player_gamepad.py
    if ($LASTEXITCODE -ne 0) { throw 'La compilation du contrôleur a échoué.' }
    python -X utf8 tools/prepare_logo.py
    if ($LASTEXITCODE -ne 0) { throw 'La préparation du logo a échoué.' }
    python -c "from pathlib import Path; from retrorecomp.metadata import write_converter_version; write_converter_version(Path('.build/converter-version.txt'))"
    python -B tools/build_splash.py .build/splash.png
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
    # What the converter never uses stays out, so the onefile unpack at each start writes less (packaging_exclude_args; the
    # hook above leaves Tcl's time zones and message catalogues out the same way).
    # The _tkinter hook copies one PyInstaller's (prepare_publication.PYINSTALLER_VERSION): any other version stops here.
    python -c "import sys, PyInstaller; from tools.prepare_publication import PYINSTALLER_VERSION as v; sys.exit(0 if PyInstaller.__version__ == v else 'PyInstaller ' + PyInstaller.__version__ + ' found, ' + v + ' needed (tools/prepare_publication.py).')"
    if ($LASTEXITCODE -ne 0) { throw 'Version de PyInstaller inattendue.' }
    $excludeArguments = @(python -c "import json; from tools.prepare_publication import packaging_exclude_args; print(json.dumps(packaging_exclude_args()))" | ConvertFrom-Json)
    if ($LASTEXITCODE -ne 0 -or $excludeArguments.Count -lt 2) { throw 'La liste des modules exclus est indisponible.' }
    $pyinstallerArguments = @('--noconfirm', '--onefile', '--windowed', '--name', 'Retro-Recomp',
        '--icon', "$projectRoot\assets\Retro-Recomp.ico",
        '--splash', "$projectRoot\.build\splash.png",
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
    # -NoInstall leaves Export untouched (checks of the packaged build only).
    if ($NoInstall) {
        Write-Output (Join-Path $projectRoot '.build\packaged\Retro-Recomp.exe')
        return
    }
    python -X utf8 tools/install_converter.py "$projectRoot\.build\packaged\Retro-Recomp.exe" "$projectRoot\Export\Retro-Recomp.exe"
    if ($LASTEXITCODE -ne 0) { throw "L'installation de Retro-Recomp.exe a échoué." }
    Write-Output (Join-Path $projectRoot 'Export\Retro-Recomp.exe')
} finally {
    Pop-Location
}
