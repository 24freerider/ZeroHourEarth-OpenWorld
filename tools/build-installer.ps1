# Pack Zero Hour Earth - Open World into an installer package: dist\ZeroHourEarth-OpenWorld-<version>.zip
# (unpack, double-click Install.cmd). Run after tools\build-engine.ps1.
#
#   powershell -ExecutionPolicy Bypass -File tools\build-installer.ps1 [-WithPdb] [-NoZip]
param(
    [switch]$WithPdb,     # ship generalszh.pdb (crash dumps with symbols; much bigger)
    [switch]$NoZip        # leave the folder, skip the zip
)
$ErrorActionPreference = 'Stop'
$root  = Split-Path -Parent $PSScriptRoot
$build = Join-Path $root 'engine\build\win64'
$zh    = Join-Path $build 'GeneralsMD\RelWithDebInfo'
foreach ($f in "$zh\generalszh.exe", "$zh\zlib1.dll", "$build\_deps\openal_soft-build\RelWithDebInfo\OpenAL32.dll") {
    if (-not (Test-Path $f)) { throw "missing $f - run tools\build-engine.ps1 first" }
}

$git = (Get-Command git -ErrorAction SilentlyContinue).Source
if (-not $git) { $git = (Get-ChildItem "$env:LOCALAPPDATA\GitHubDesktop\app-*\resources\app\git\cmd\git.exe" | Sort-Object FullName -Descending | Select-Object -First 1).FullName }
$engine = Join-Path $root 'engine'
$commit = (& $git -C $engine rev-parse --short HEAD)
$branch = (& $git -C $engine rev-parse --abbrev-ref HEAD)
$base   = (& $git -C $engine describe --tags --abbrev=0 HEAD)
if (& $git -C $engine status --porcelain --untracked-files=no) { Write-Warning 'engine\ has uncommitted changes: the package will not match a commit' }
$version = '{0}-{1}-{2}' -f (Get-Date -Format 'yyyy.MM.dd'), ($base -replace '^v', 'vanguard'), $commit

$name = "ZeroHourEarth-OpenWorld-$version"
$out  = Join-Path $root "dist\$name"
if (Test-Path $out) { Remove-Item $out -Recurse -Force }
$pl = Join-Path $out 'payload'
New-Item -ItemType Directory -Force "$pl\game", "$pl\worldserver", "$pl\generator" | Out-Null

function Robo($from, $to, [string[]]$extra = @()) {
    robocopy $from $to /E /NFL /NDL /NJH /NJS /NP @extra | Out-Null
    if ($LASTEXITCODE -ge 8) { throw "copying $from failed ($LASTEXITCODE)" }
}

# engine
Copy-Item "$zh\generalszh.exe", "$zh\zlib1.dll", "$build\_deps\openal_soft-build\RelWithDebInfo\OpenAL32.dll" "$pl\game"
# (13/12/2026) the build machine's user name out of their paths
& (Join-Path $root 'worldserver\.venv\Scripts\python.exe') (Join-Path $PSScriptRoot 'scrub_paths.py') "$pl\game\generalszh.exe" "$pl\game\zlib1.dll" "$pl\game\OpenAL32.dll"
if ($LASTEXITCODE -ne 0) { throw 'scrub_paths.py failed' }
if ($WithPdb -and (Test-Path "$zh\generalszh.pdb")) { Copy-Item "$zh\generalszh.pdb" "$pl\game" }
# our loose data: the World Exploration maps (with their map.ini) and whatever else gamedata\ overrides
Robo (Join-Path $root 'gamedata') "$pl\game"
# world server and the generator modules it imports (no caches, no venv, no builds)
Robo (Join-Path $root 'worldserver') "$pl\worldserver" @('/XD', '__pycache__', '.venv', 'cache', '/XF', '*.pyc', 'config.json')
Robo (Join-Path $root 'generator') "$pl\generator" @('/XD', '__pycache__', 'build', 'dist', '.venv', '/XF', '*.pyc', '*.exe', '*.spec')

# PYTHON, BUNDLED (6/12/2026, the owner: "can it work without Python?"): python.org's embeddable Python of the same
# version as the world server's development venv, with the venv's exact packages (numpy, pillow, requests) - the
# player installs nothing and pip never runs; the folder can be copied to another PC. Windows x64 only (Linux and
# macOS would need their own Python; the iPad cannot run a second process at all).
$venvPy = Join-Path $root 'worldserver\.venv\Scripts\python.exe'
if (-not (Test-Path $venvPy)) { throw "missing $venvPy - the world server's venv gives the Python version and packages" }
$pyVer = (& $venvPy -c 'import platform; print(platform.python_version())').Trim()
$pyDir = Join-Path $root 'cache\python'
$embed = Join-Path $pyDir "python-$pyVer-embed-amd64.zip"
if (-not (Test-Path $embed)) {
    New-Item -ItemType Directory -Force $pyDir | Out-Null
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
    $url = "https://www.python.org/ftp/python/$pyVer/python-$pyVer-embed-amd64.zip"
    Write-Host "downloading $url"
    Invoke-WebRequest -Uri $url -OutFile "$embed.part" -UseBasicParsing
    Move-Item "$embed.part" $embed -Force
}
$pp = Join-Path $pl 'python'
Expand-Archive $embed $pp -Force
# its search path (the ._pth file: no PYTHONPATH, no user site): the packages and the mod's own modules
$pth = Get-ChildItem $pp -Filter 'python*._pth' | Select-Object -First 1
$zipLib = (Get-Content $pth.FullName | Where-Object { $_ -match '\.zip$' } | Select-Object -First 1)
Set-Content $pth.FullName @($zipLib, '.', 'Lib\site-packages', '..\worldserver', '..\generator', 'import site') -Encoding Ascii
# the venv's packages, pinned to the versions the server is tested with (pip only here, on the build machine)
$reqs = Join-Path $out 'python-requirements.txt'
& $venvPy -m pip freeze --exclude-editable | Where-Object { $_ -notmatch '^(pip|setuptools|wheel)==' } | Set-Content $reqs -Encoding Ascii
& $venvPy -m pip install --disable-pip-version-check -q --no-compile --target (Join-Path $pp 'Lib\site-packages') -r $reqs
if ($LASTEXITCODE -ne 0) { throw 'pip install into the bundled Python failed' }
Remove-Item $reqs
Get-ChildItem (Join-Path $pp 'Lib\site-packages') -Recurse -Directory -Filter '__pycache__' | Remove-Item -Recurse -Force
Get-ChildItem (Join-Path $pp 'Lib\site-packages') -Directory | Where-Object { $_.Name -match '^(pip|setuptools|wheel)' -or $_.Name -eq 'bin' } | Remove-Item -Recurse -Force
# proof: the bundled Python imports what the server needs, on its own paths
& (Join-Path $pp 'python.exe') -c 'import numpy, PIL.Image, requests, ssl, sqlite3, ctypes, multiprocessing, zlib; print(numpy.__version__)'
if ($LASTEXITCODE -ne 0) { throw 'the bundled Python cannot import the server packages' }

# installer itself
$inst = Join-Path $PSScriptRoot 'installer'
Copy-Item "$inst\Install.cmd", "$inst\Install.ps1", "$inst\Uninstall.ps1", "$inst\README.txt" $out
Copy-Item "$inst\Play OpenWorld.cmd", "$inst\README.txt" $pl
Set-Content "$pl\VERSION.txt" $version -Encoding Ascii
Set-Content "$pl\BUILT_ON.txt" $base -Encoding Ascii
Set-Content "$out\VERSION.txt" "$version`r`nengine branch $branch, commit $commit, Generals Vanguard $base" -Encoding Ascii

$size = (Get-ChildItem $out -Recurse -File | Measure-Object Length -Sum).Sum / 1MB
Write-Host ("package folder {0}  ({1:N0} MB)" -f $out, $size)
if (-not $NoZip) {
    $zip = "$out.zip"
    if (Test-Path $zip) { Remove-Item $zip -Force }
    Compress-Archive -Path $out -DestinationPath $zip -CompressionLevel Optimal
    Write-Host ("zip {0}  ({1:N0} MB)" -f $zip, ((Get-Item $zip).Length / 1MB))
}
