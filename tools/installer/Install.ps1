# Zero Hour Earth - Open World: installer.
#
# Needs: Command & Conquer Generals Zero Hour (Steam, EA app or a CD install) and Generals Vanguard (GeneralsX)
# installed with its own installer. The world server's Python comes with the package (python\); an older package
# without it falls back to Python 3.10+ on the PC.
#
# The mod is installed into a folder of its own (by default "Zero Hour Earth - Open World" on the desktop): a full
# copy of the Vanguard install with the mod's engine, maps and world server on top. Vanguard, the game and the
# player's profile are never changed, and updating Vanguard does not touch the mod. Run this again to repair, or to
# take a newer Vanguard's data (only with a mod package built for that Vanguard release).
#
#   Install.cmd                                    (double-click; the same as below with the defaults)
#   powershell -ExecutionPolicy Bypass -File Install.ps1 [-InstallDir <dir>] [-VanguardDir <dir>] [-ZHDir <dir>]
#                                                  [-NoShortcuts] [-SkipPython]
param(
    # A folder of its own on the desktop: a full copy of Vanguard with the mod on top, so a later Vanguard update
    # never breaks the mod, and the mod never changes Vanguard.
    [string]$InstallDir = (Join-Path ([Environment]::GetFolderPath('Desktop')) 'Zero Hour Earth - Open World'),
    [string]$VanguardDir = '',
    [string]$ZHDir = '',
    [switch]$NoShortcuts,
    [switch]$SkipPython,          # leave the world server's Python environment alone
    [switch]$InstallPython,       # install Python 3.12 without asking when it is missing
    [switch]$NoPythonInstall      # never install Python (only report that it is missing)
)
$ErrorActionPreference = 'Stop'
$payload = Join-Path $PSScriptRoot 'payload'
function Say($m, $c = 'Gray') { Write-Host $m -ForegroundColor $c }
function Fail($m) { Write-Host "`nERROR: $m" -ForegroundColor Red; exit 1 }

if (-not (Test-Path "$payload\game\generalszh.exe")) { Fail "payload\game\generalszh.exe is missing - run Install.cmd from the unpacked folder." }
$modVersion = (Get-Content "$payload\VERSION.txt" -ErrorAction SilentlyContinue | Select-Object -First 1)
Say "Zero Hour Earth - Open World $modVersion" Cyan

# --- Generals Vanguard (GeneralsX) ---------------------------------------------------------------------------
function Find-Vanguard {
    $c = @()
    foreach ($hive in 'HKCU', 'HKLM') {
        $k = "${hive}:\Software\Microsoft\Windows\CurrentVersion\Uninstall\{8F3C1D42-6A21-4B7E-9F0C-2E5A7D9B4C11}_is1"
        $p = (Get-ItemProperty $k -ErrorAction SilentlyContinue).InstallLocation
        if ($p) { $c += $p }
    }
    $c += (Join-Path $env:LOCALAPPDATA 'Programs\GeneralsVanguard'), (Join-Path $env:LOCALAPPDATA 'Programs\GeneralsX')
    foreach ($d in $c) { if ($d -and (Test-Path (Join-Path $d 'd3d8.dll')) -and (Test-Path (Join-Path $d 'Data'))) { return $d.TrimEnd('\') } }
    return $null
}
if (-not $VanguardDir) { $VanguardDir = Find-Vanguard }
if (-not $VanguardDir -or -not (Test-Path (Join-Path $VanguardDir 'd3d8.dll'))) {
    Fail "Generals Vanguard (GeneralsX) was not found. Install it first (github.com/wh1ter0se69/GeneralsVanguard/releases), or pass -VanguardDir <folder>."
}
Say "Vanguard:   $VanguardDir"
$built = (Get-Content "$payload\BUILT_ON.txt" -ErrorAction SilentlyContinue | Select-Object -First 1)
if ($built) { Say "            (this mod's engine is built on Vanguard $built; its data comes from the install above)" DarkGray }

# --- Zero Hour ------------------------------------------------------------------------------------------------
function Find-ZH {
    $name = 'Command & Conquer Generals - Zero Hour'
    $c = @()
    if ($env:CNC_GENERALS_ZH_PATH) { $c += $env:CNC_GENERALS_ZH_PATH }
    $steam = (Get-ItemProperty 'HKLM:\SOFTWARE\WOW6432Node\Valve\Steam' -ErrorAction SilentlyContinue).InstallPath
    if (-not $steam) { $steam = (Get-ItemProperty 'HKCU:\Software\Valve\Steam' -ErrorAction SilentlyContinue).SteamPath }
    if ($steam) {
        $c += Join-Path $steam "steamapps\common\$name"
        $vdf = Join-Path $steam 'steamapps\libraryfolders.vdf'
        if (Test-Path $vdf) {
            foreach ($m in [regex]::Matches((Get-Content $vdf -Raw), '"path"\s+"([^"]+)"')) {
                $c += Join-Path ($m.Groups[1].Value -replace '\\\\', '\') "steamapps\common\$name"
            }
        }
    }
    foreach ($k in 'HKLM:\SOFTWARE\WOW6432Node\Electronic Arts\EA Games\Command and Conquer Generals Zero Hour',
                   'HKLM:\SOFTWARE\WOW6432Node\EA Games\Command and Conquer Generals Zero Hour') {
        $p = (Get-ItemProperty $k -ErrorAction SilentlyContinue).InstallPath
        if ($p) { $c += $p }
    }
    $c += "${env:ProgramFiles(x86)}\Steam\steamapps\common\$name"
    foreach ($d in $c) {
        if ($d -and ((Test-Path (Join-Path $d 'INIZH.big')) -or (Test-Path (Join-Path $d 'WindowZH.big')))) { return $d.TrimEnd('\') }
    }
    return $null
}
if (-not $ZHDir) { $ZHDir = Find-ZH }
if (-not $ZHDir) { Fail "Command & Conquer Generals Zero Hour was not found. Pass -ZHDir <the folder with INIZH.big>." }
Say "Zero Hour:  $ZHDir"
Say "Install to: $InstallDir"

# --- Is the game running? -----------------------------------------------------------------------------------
$running = Get-Process generalszh -ErrorAction SilentlyContinue | Where-Object { $_.Path -and $_.Path.StartsWith($InstallDir, 'OrdinalIgnoreCase') }
if ($running) { Fail 'Zero Hour Earth is running from the install folder - close the game first.' }

# --- Files ----------------------------------------------------------------------------------------------------
function Robo($from, $to, [string[]]$extra = @()) {
    robocopy $from $to /E /NFL /NDL /NJH /NJS /NP @extra | Out-Null
    if ($LASTEXITCODE -ge 8) { Fail "copying $from failed (robocopy $LASTEXITCODE)" }
}
$game = Join-Path $InstallDir 'game'
$needGB = 2.5
$drive = (Get-Item (Split-Path -Qualifier ([IO.Path]::GetFullPath($InstallDir))) -ErrorAction SilentlyContinue)
if ($drive -and -not (Test-Path $game)) {
    $free = (Get-PSDrive $drive.Name.TrimEnd(':\') -ErrorAction SilentlyContinue).Free / 1GB
    if ($free -and $free -lt $needGB) { Fail ("{0:N1} GB free, about {1} GB needed" -f $free, $needGB) }
}
New-Item -ItemType Directory -Force $InstallDir, $game, "$game\userdata" | Out-Null

Say "`n[1/5] A copy of Vanguard (about 2 GB; on a repair only changed files are copied) ..." Cyan
# everything but its uninstaller, logs and shader caches; its generalszh.exe is replaced by the mod's in step 2
Robo $VanguardDir $game @('/XF', 'unins*.exe', 'unins*.dat', '*.log', '*.dxvk-cache', '*.dxvk-ffkeys', '*.off', '/XD', 'userdata')

Say '[2/5] The mod: engine, maps, world server ...' Cyan
Robo "$payload\game" $game                      # generalszh.exe, its dlls, Maps\WorldExploration*, overrides
foreach ($d in 'worldserver', 'generator', 'tools') {
    if (Test-Path "$payload\$d") { Robo "$payload\$d" (Join-Path $InstallDir $d) @('/XD', '__pycache__', '.venv', 'cache') }
}
# THE MOUSE CURSORS (6/12/2026, the owner: "no cursor on the other PC"): Windows loads them with LoadCursorFromFile
# from game\Data\Cursors\*.ANI, loose files only (never from the .big archives) - a Vanguard install without them
# leaves the game with no cursor at all. Take them from the game when Vanguard has none.
$cursors = Join-Path $game 'Data\Cursors'
if (@(Get-ChildItem $cursors -Filter '*.ani' -ErrorAction SilentlyContinue).Count -eq 0) {
    $src = @((Join-Path $ZHDir 'Data\Cursors'), (Join-Path (Split-Path $ZHDir -Parent) 'Command and Conquer Generals\Data\Cursors'),
             (Join-Path (Split-Path $ZHDir -Parent) 'Command & Conquer Generals\Data\Cursors')) |
        Where-Object { @(Get-ChildItem $_ -Filter '*.ani' -ErrorAction SilentlyContinue).Count -gt 0 } | Select-Object -First 1
    if ($src) { Robo $src $cursors; Say "      mouse cursors from $src" DarkGray }
    else { Say '      WARNING: no mouse cursors (Data\Cursors\*.ani) in Vanguard or the game - the cursor will be invisible' Yellow }
}
# the world server's own Python (6/12/2026): mirrored, so a newer package leaves no old files behind
if (Test-Path "$payload\python") { Robo "$payload\python" (Join-Path $InstallDir 'python') @('/PURGE') }
Copy-Item "$payload\Play OpenWorld.cmd", "$payload\README.txt", "$payload\VERSION.txt" $InstallDir -Force -ErrorAction SilentlyContinue
Copy-Item "$PSScriptRoot\Install.ps1", "$PSScriptRoot\Uninstall.ps1" $InstallDir -Force

# where the launcher finds the game (read by Play OpenWorld.cmd)
@"
@rem Written by Install.ps1. Run the installer again to change it.
set "CNC_GENERALS_ZH_PATH=$ZHDir\"
set "ZHE_VANGUARD_DIR=$VanguardDir"
"@ | Set-Content (Join-Path $InstallDir 'zhe-paths.cmd') -Encoding Ascii

# first run: the player's existing settings (resolution, volume, keys)
# (Vanguard 0.9.74+ keeps them in Documents\GeneralsVanguard\GeneralsZH; older GeneralsX in Documents\GeneralsX\GeneralsZH)
$docs = [Environment]::GetFolderPath('MyDocuments')
$profileDir = @((Join-Path $docs 'GeneralsVanguard\GeneralsZH'), (Join-Path $docs 'GeneralsX\GeneralsZH')) | Where-Object { Test-Path (Join-Path $_ 'Options.ini') } | Select-Object -First 1
if (-not $profileDir) { $profileDir = Join-Path $docs 'GeneralsVanguard\GeneralsZH' }
foreach ($f in 'Options.ini', 'GXUserKeys.ini', 'GXHud.ini', 'SagePatch.ini') {
    if ((Test-Path "$profileDir\$f") -and -not (Test-Path "$game\userdata\$f")) { Copy-Item "$profileDir\$f" "$game\userdata" }
}
# The mod runs on Vanguard's native Vulkan renderer (6/12/2026: far fewer stutters, the drawing leaves the game's main thread).
# Vanguard's own Options.ini often says GXRenderer = classic; switch it ONCE (the marker), so a player who later picks classic
# in the options keeps it. A PC whose Vulkan cannot start falls back to classic by itself.
$rendMark = Join-Path $game 'userdata\zhe-renderer-native.done'
$opts = Join-Path $game 'userdata\Options.ini'
if (-not (Test-Path $rendMark)) {
    if (Test-Path $opts) {
        # Latin-1 maps every byte to one char and back, so whatever else the file holds is written back unchanged
        $latin1 = [Text.Encoding]::GetEncoding(28591)
        $lines = @([IO.File]::ReadAllLines($opts, $latin1) | Where-Object { $_ -notmatch '^\s*(\xEF\xBB\xBF)?GXRenderer\s*=' })
        [IO.File]::WriteAllLines($opts, [string[]]($lines + 'GXRenderer = native'), $latin1)
    }
    Set-Content $rendMark 'Install.ps1 set GXRenderer = native once; delete this file to have it done again.' -Encoding Ascii
}

# --- Python for the world server ------------------------------------------------------------------------------
Say '[3/5] Python for the world server ...' Cyan
$venvPy = Join-Path $InstallDir 'worldserver\.venv\Scripts\python.exe'
$bundledPy = Join-Path $InstallDir 'python\python.exe'
if ($SkipPython) { Say '      skipped (-SkipPython)' DarkGray }
elseif (Test-Path $bundledPy) {
    # the package brings its own Python with the server's packages: nothing to install, no internet needed
    $ErrorActionPreference = 'Continue'
    $v = @(& $bundledPy -c 'import numpy, PIL, requests, platform; print(platform.python_version())' 2>$null)
    $code = $LASTEXITCODE
    $ErrorActionPreference = 'Stop'
    if ($code -ne 0) { Fail "the bundled Python ($bundledPy) does not start - unpack the zip again and rerun Install.cmd" }
    Say ("      bundled Python {0} (comes with the mod, nothing to install)" -f "$($v[0])".Trim()) DarkGray
    # an older install's venv is no longer used
    if (Test-Path (Join-Path $InstallDir 'worldserver\.venv')) { Remove-Item (Join-Path $InstallDir 'worldserver\.venv') -Recurse -Force -ErrorAction SilentlyContinue }
}
else {
    # Native tools write warnings to stderr; under 'Stop' Windows PowerShell 5.1 turns those into terminating
    # errors. Here success is judged by $LASTEXITCODE alone.
    $ErrorActionPreference = 'Continue'
    function Find-Python {
        # the PATH of this process may predate a Python installed a moment ago: take the current one from the registry
        $env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' + [Environment]::GetEnvironmentVariable('Path', 'User')
        $cands = @(@('py', '-3'), @('python'), @('python3'))
        foreach ($p in (Get-ChildItem "$env:LOCALAPPDATA\Programs\Python\Python3*\python.exe", "$env:ProgramFiles\Python3*\python.exe" -ErrorAction SilentlyContinue |
                Sort-Object FullName -Descending)) { $cands += ,@($p.FullName) }
        foreach ($cand in $cands) {
            $exe = Get-Command $cand[0] -ErrorAction SilentlyContinue
            if (-not $exe -or $exe.Source -like '*WindowsApps*') { continue }   # the Store's stub only opens the Store
            $args0 = @($cand | Select-Object -Skip 1)
            # no quotes inside the code: Windows PowerShell 5.1 strips them when it passes arguments to a native exe
            # (no Select-Object -First here: it stops the pipeline early and the exit code becomes -1)
            $out = @(& $exe.Source @args0 -c 'import sys; print(sys.version_info[0]*100+sys.version_info[1])' 2>$null)
            $code = $LASTEXITCODE
            $v = if ($out.Count) { "$($out[0])".Trim() } else { '' }
            if ($code -eq 0 -and $v -match '^\d+$' -and [int]$v -ge 310) { return ,(@($exe.Source) + $args0) }
        }
        return $null
    }
    $py = Find-Python
    if (-not $py -and -not $NoPythonInstall) {
        # Python for this user only: no administrator rights, nothing else on the computer changes.
        Say '      Python 3.10+ is not installed. The world server needs it (about 30 MB, from python.org).' Yellow
        $answer = 'y'
        if (-not $InstallPython) {
            try { $answer = Read-Host '      Install Python 3.12 now? [Y/n]' } catch { $answer = 'y' }
        }
        if ($answer -notmatch '^(n|no|nie)$') {
            $winget = Get-Command winget -ErrorAction SilentlyContinue
            if ($winget) {
                Say '      installing Python 3.12 with winget ...'
                & $winget.Source install -e --id Python.Python.3.12 --scope user --silent --accept-package-agreements --accept-source-agreements --disable-interactivity | Out-Host
                $py = Find-Python
            }
            if (-not $py) {
                $url = 'https://www.python.org/ftp/python/3.12.10/python-3.12.10-amd64.exe'
                $setup = Join-Path $env:TEMP 'python-3.12.10-amd64.exe'
                Say "      downloading $url ..."
                try {
                    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
                    Invoke-WebRequest -Uri $url -OutFile $setup -UseBasicParsing
                    Say '      installing Python 3.12 (for this user, about a minute) ...'
                    $p = Start-Process $setup -ArgumentList '/quiet', 'InstallAllUsers=0', 'PrependPath=1', 'Include_launcher=1', 'Include_test=0' -Wait -PassThru
                    if ($p.ExitCode -ne 0) { Say "      the Python installer ended with code $($p.ExitCode)" Yellow }
                } catch { Say "      download failed: $($_.Exception.Message)" Yellow }
                Remove-Item $setup -ErrorAction SilentlyContinue
                $py = Find-Python
            }
        }
    }
    if (-not $py) {
        Say '      Python 3.10+ is still missing. Install it (python.org, or: winget install Python.Python.3.12)' Yellow
        Say '      and run this installer again - the game runs, but World Exploration needs the world server.' Yellow
    } else {
        Say ("      Python: {0}" -f ($py -join ' ')) DarkGray
        if (-not (Test-Path $venvPy)) {
            $pyExe = $py[0]; $pyArgs = @($py | Select-Object -Skip 1)
            & $pyExe @pyArgs -m venv (Join-Path $InstallDir 'worldserver\.venv')
            if ($LASTEXITCODE -ne 0) { Fail 'creating the Python environment failed' }
        }
        Say '      installing numpy, pillow, requests (from PyPI) ...'
        & $venvPy -m pip install --disable-pip-version-check -q -r (Join-Path $InstallDir 'worldserver\requirements.txt')
        if ($LASTEXITCODE -ne 0) { Fail 'pip install failed (is the internet reachable?)' }
    }
    $ErrorActionPreference = 'Stop'
}

# --- Shortcuts --------------------------------------------------------------------------------------------
Say '[4/5] Shortcuts ...' Cyan
if (-not $NoShortcuts) {
    $sh = New-Object -ComObject WScript.Shell
    $targets = @([Environment]::GetFolderPath('Desktop'), (Join-Path ([Environment]::GetFolderPath('Programs')) 'Zero Hour Earth'))
    foreach ($dir in $targets) {
        New-Item -ItemType Directory -Force $dir | Out-Null
        $lnk = $sh.CreateShortcut((Join-Path $dir 'Zero Hour Earth - Open World.lnk'))
        $lnk.TargetPath = Join-Path $InstallDir 'Play OpenWorld.cmd'
        $lnk.WorkingDirectory = $InstallDir
        $lnk.IconLocation = (Join-Path $game 'generalszh.exe') + ',0'
        $lnk.WindowStyle = 7
        $lnk.Save()
    }
} else { Say '      skipped' DarkGray }

Say '[5/5] Check ...' Cyan
$exe = Get-Item "$game\generalszh.exe"
$maps = @(Get-ChildItem "$game\Maps" -Directory -Filter 'WorldExploration*' -ErrorAction SilentlyContinue).Count
Say ("      engine {0:N0} bytes, {1} World Exploration maps, {2} mouse cursors" -f $exe.Length, $maps, @(Get-ChildItem (Join-Path $game 'Data\Cursors') -Filter '*.ani' -ErrorAction SilentlyContinue).Count)
Say "`nDone. Start 'Zero Hour Earth - Open World' (desktop), then MAIN MENU > WORLD EXPLORATION." Green
Say "To update after a new Vanguard release: install the matching Zero Hour Earth package and run Install.cmd." DarkGray
