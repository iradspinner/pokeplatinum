# One double-click to start playing (Ian, 2026-12-26). It starts what is not
# already running, then puts OxiDex Live and melonDS side by side on the main
# monitor:
#
#   1. in WSL, the OxiDex server and the battle recorder (services.sh);
#   2. melonDS, with the ROM whose save the OxiDex watches, so it is always the
#      one his run is on (Ian, 2026-12-26: its recent list put an older one first);
#   3. OxiDex Live in a Chrome window of its own, with no tabs or address bar.
#
# Safe to run again at any time: whatever is running is left running, and the
# two windows only go back to their places. It never closes, restarts or
# reads anything in melonDS. Ian runs it; no agent does (standing rulings: an
# agent never starts an emulator on his PC).
#
# Written for Windows PowerShell 5.1, the one every Windows has. -Plan says what
# it would do and does none of it. -Install copies this file to Windows and puts
# "Play Platinum Oxide" on the desktop, and starts nothing; run it again after a
# change here.
param(
    [switch]$Plan,
    [switch]$Install,
    [string]$Melon = "$env:USERPROFILE\melonDS-oxide\melonDS.exe",
    [string]$Chrome = "$env:ProgramFiles\Google\Chrome\Application\chrome.exe",
    [string]$Distro = "Ubuntu",
    [string]$Services = "/home/ian/pokeplatinum/.claude/worktrees/ian-tool/tools/oxide/play/services.sh",
    [string]$Settings = "/home/ian/.config/oxidex/settings.json",
    [string]$Site = "http://localhost:8765"
)
$ErrorActionPreference = "Stop"

Add-Type -TypeDefinition @"
using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using System.Text;
public static class OxideWindows {
    public delegate bool Each(IntPtr h, IntPtr l);
    [StructLayout(LayoutKind.Sequential)] public struct Rect { public int Left, Top, Right, Bottom; }
    [DllImport("user32.dll")] static extern bool EnumWindows(Each f, IntPtr l);
    [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr h);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern int GetWindowText(IntPtr h, StringBuilder s, int n);
    [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
    [DllImport("user32.dll")] static extern bool GetWindowRect(IntPtr h, out Rect r);
    [DllImport("dwmapi.dll")] static extern int DwmGetWindowAttribute(IntPtr h, int what, out Rect r, int size);
    [DllImport("user32.dll")] static extern bool ShowWindow(IntPtr h, int how);
    [DllImport("user32.dll")] static extern bool MoveWindow(IntPtr h, int x, int y, int w, int t, bool paint);
    [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
    [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();

    // Every visible window with a title, as "handle|process id|title".
    public static string[] All() {
        var found = new List<string>();
        EnumWindows((h, l) => {
            var s = new StringBuilder(512);
            if (IsWindowVisible(h) && GetWindowText(h, s, 512) > 0) {
                uint pid; GetWindowThreadProcessId(h, out pid);
                found.Add(h.ToInt64() + "|" + pid + "|" + s);
            }
            return true;
        }, IntPtr.Zero);
        return found.ToArray();
    }

    // Puts the edges that can be seen where they are asked for. Windows draws an
    // unseen border round a window, so its own size is a few pixels larger.
    public static void Place(long handle, int x, int y, int w, int t) {
        var h = new IntPtr(handle);
        ShowWindow(h, 9);                                           // out of maximised or minimised
        Rect all, seen;
        GetWindowRect(h, out all);
        if (DwmGetWindowAttribute(h, 9, out seen, 16) != 0) seen = all;
        MoveWindow(h, x - (seen.Left - all.Left), y - (seen.Top - all.Top),
            w + (seen.Left - all.Left) + (all.Right - seen.Right), t + (seen.Top - all.Top) + (all.Bottom - seen.Bottom), true);
    }
}
"@

# The two places, from the main monitor's area above the taskbar. melonDS gets
# the width its two stacked screens need at full height, 896 of Ian's 1392.
function Get-Places($left, $top, $width, $height) {
    $game = [int][Math]::Round(896 * $height / 1392)
    @{
        Live  = @($left, $top, ($width - $game), $height)
        Melon = @(($left + $width - $game), $top, $game, $height)
    }
}

function Get-WorkArea {
    Add-Type -AssemblyName System.Windows.Forms
    $a = [System.Windows.Forms.Screen]::PrimaryScreen.WorkingArea
    @($a.X, $a.Y, $a.Width, $a.Height)
}

# The first window of this program whose title matches, or nothing.
function Find-Window($program, $title) {
    foreach ($line in [OxideWindows]::All()) {
        $handle, $id, $name = $line.Split("|", 3)
        if ($name -match $title -and (Get-Process -Id $id -ErrorAction SilentlyContinue).ProcessName -eq $program) { return [long]$handle }
    }
}

function Wait-Until($seconds, [scriptblock]$ready) {
    $end = (Get-Date).AddSeconds($seconds)
    do {
        $got = & $ready
        if ($got) { return $got }
        Start-Sleep -Milliseconds 300
    } while ((Get-Date) -lt $end)
}

# Asked at 127.0.0.1: "localhost" is tried at its IPv6 address first, which never
# answers under WSL's mirrored networking, and PowerShell waits on it until it
# gives up. Chrome moves on by itself, and Ian's settings are kept under localhost.
function Test-Site {
    $address = $Site.Replace("//localhost", "//127.0.0.1")
    try { (Invoke-WebRequest "$address/live.html" -UseBasicParsing -TimeoutSec 2).StatusCode -eq 200 } catch { $false }
}

# Whether the OxiDex and the recorder both run already, from WSL itself.
function Test-Services {
    & wsl.exe -d $Distro -- bash $Services --check | Out-Null
    $LASTEXITCODE -eq 0
}

function Start-Services {
    # Its window stays, minimised: WSL may shut down once nothing holds it open.
    Start-Process wsl.exe -ArgumentList "-d", $Distro, "--", "bash", $Services -WindowStyle Minimized
}

# A path in WSL as Windows programs open it, in the form melonDS's own list has.
function Get-WindowsPath($path) {
    if ($path -match "^/mnt/([a-z])/(.*)$") { return "$($Matches[1].ToUpper()):/$($Matches[2])" }
    "//wsl`$/$Distro$path"
}

# The ROM to play, and anything he should know about it. A landing leaves the save
# of the ROM to play in the OxiDex's settings, and a save is named after its ROM,
# so a new ROM needs no change here. Both files must be there: without its save,
# melonDS would start a new game.
function Get-Rom {
    $save = $null
    try { $save = ((& wsl.exe -d $Distro -- cat $Settings) -join "`n" | ConvertFrom-Json).save_path } catch { }
    if (-not $save) { return @{ Problem = "The OxiDex watches no save, so melonDS was opened without a game." } }
    $file = Get-WindowsPath $save
    $rom = $file -replace "\.sav$", ".nds"
    $name = Split-Path $rom -Leaf
    if (-not (Test-Path -LiteralPath $file) -or -not (Test-Path -LiteralPath $rom)) {
        return @{ Problem = "$name or its save is missing, so melonDS was opened without a game." }
    }
    # A later save under another ROM means he last played that one.
    $last = Get-ChildItem -LiteralPath (Split-Path $file) -Filter "pokeplatinum-oxide-*.sav" |
        Where-Object { $_.Name -notmatch "testkit" } | Sort-Object LastWriteTime | Select-Object -Last 1
    $found = @{ Path = $rom }
    if ($last -and $last.LastWriteTime -gt (Get-Item -LiteralPath $file).LastWriteTime.AddMinutes(1)) {
        $found.Problem = "$name is open, but you saved later in $($last.BaseName). If your run is on that one, don't save here: ask Claude to move the save over."
    }
    $found
}

function Start-Melon($rom) {
    $start = @{ FilePath = $Melon; WorkingDirectory = (Split-Path $Melon) }
    if ($rom) { $start.ArgumentList = "`"$rom`"" }
    Start-Process @start
}

function Show-Problem($text) {
    # 48 is the warning sign, 4096 keeps it in front of the game.
    (New-Object -ComObject WScript.Shell).Popup($text, 0, "Play Platinum Oxide", 48 + 4096) | Out-Null
}

# A page's window of its own is titled by the page alone. A tab in an ordinary
# Chrome window ends in "- Google Chrome", so it is never moved.
$LiveTitle = "OxiDex Live$"

function Start-Play {
    $area = Get-WorkArea
    $places = Get-Places $area[0] $area[1] $area[2] $area[3]
    $problems = @()

    $running = Test-Services
    $melonUp = [bool](Get-Process melonDS -ErrorAction SilentlyContinue)
    $liveUp = [bool](Find-Window "chrome" $LiveTitle)
    $rom = if ($melonUp) { @{} } else { Get-Rom }
    if ($Plan) {
        "OxiDex and recorder: $(if ($running) { 'both running, left alone' } else { 'would start what is missing' })"
        "melonDS: $(if ($melonUp) { 'running, left alone' } else { "would start $Melon with $(if ($rom.Path) { $rom.Path } else { 'no game' })" })"
        if ($rom.Problem) { "Message: $($rom.Problem)" }
        "OxiDex Live: $(if ($liveUp) { 'open' } else { 'would open in its own Chrome window' })"
        "OxiDex Live goes to x, y, width, height: $($places.Live -join ', ')"
        "melonDS goes to x, y, width, height: $($places.Melon -join ', ')"
        return
    }

    if (-not $running) { Start-Services }
    if (-not $melonUp) {
        if (Test-Path $Melon) {
            Start-Melon $rom.Path
            if ($rom.Problem) { $problems += $rom.Problem }
        }
        else { $problems += "melonDS is not at $Melon." }
    }

    # The page is opened only once it answers, so it never opens on an error.
    if (Wait-Until 60 { Test-Site }) {
        if (-not $liveUp) { Start-Process $Chrome -ArgumentList "--app=$Site/live.html" }
        $live = Wait-Until 20 { Find-Window "chrome" $LiveTitle }
        if ($live) { [OxideWindows]::Place($live, $places.Live[0], $places.Live[1], $places.Live[2], $places.Live[3]) }
        else { $problems += "OxiDex Live did not open." }
    }
    else { $problems += "The OxiDex did not start, so OxiDex Live was not opened. Its window on the taskbar says why." }

    if (-not $running -and -not (Wait-Until 10 { Test-Services })) {
        $problems += "The battle recorder is not running. Its window on the taskbar says why."
    }

    $game = Wait-Until 20 { Find-Window "melonDS" "melonDS" }
    if ($game) {
        [OxideWindows]::Place($game, $places.Melon[0], $places.Melon[1], $places.Melon[2], $places.Melon[3])
        [OxideWindows]::SetForegroundWindow([IntPtr]$game) | Out-Null
    }
    if ($problems) { Show-Problem ($problems -join "`n`n") }
}

function Install-Shortcut {
    # Never under AppData: Claude's app on Windows keeps a private copy of what is
    # written there, so a script it put there exists for it and not for the icon.
    $folder = Join-Path $env:USERPROFILE "PlatinumOxide"
    New-Item -ItemType Directory -Force $folder | Out-Null
    $copy = Join-Path $folder "play.ps1"
    Copy-Item -LiteralPath $PSCommandPath $copy -Force
    $link = (New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path ([Environment]::GetFolderPath("Desktop")) "Play Platinum Oxide.lnk"))
    $link.TargetPath = "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe"
    # The icon itself holds the last catch, so a script that is missing or broken
    # shows a message too. With -File, PowerShell only wrote that to a hidden window.
    $link.Arguments = "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -Command `"try { & '$copy' } catch { (New-Object -ComObject WScript.Shell).Popup('The shortcut could not run: ' + `$_, 0, 'Play Platinum Oxide', 4144) }`""
    $link.WorkingDirectory = $folder
    $link.WindowStyle = 7
    $link.IconLocation = "$Melon,0"
    $link.Save()
    "Installed: $($link.FullName)"
}

if ($Install) { Install-Shortcut }
elseif ($MyInvocation.InvocationName -ne ".") {
    try {
        [OxideWindows]::SetProcessDPIAware() | Out-Null
        Start-Play
    }
    catch { Show-Problem "Something went wrong: $($_.Exception.Message)" }
}
