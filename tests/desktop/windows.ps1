# Uses the window like somebody in Windows would: start menu, a look at every page, close it. Pictures go to the folder screenshots.
$ErrorActionPreference = 'Stop'
$folder = Join-Path ([IO.Path]::GetTempPath()) "nightfathom $([guid]::NewGuid())"
New-Item -ItemType Directory $folder, screenshots -Force | Out-Null
$env:NIGHTFATHOM_INI = "$folder\nightfathom.ini"
Add-Type -AssemblyName System.Windows.Forms, System.Drawing

function Run { & nightfathom @args; if ($LASTEXITCODE) { throw "FAILED: nightfathom $args" } }
function Wait-For([string]$What, [scriptblock]$Condition) {
    foreach ($attempt in 1..120) { $found = & $Condition; if ($found) { return $found }; Start-Sleep -Milliseconds 500 }
    throw "MISSING after a minute: $What"
}
function Save-Screen([string]$Name) {
    $area = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
    $picture = New-Object System.Drawing.Bitmap $area.Width, $area.Height
    [System.Drawing.Graphics]::FromImage($picture).CopyFromScreen($area.Location, [System.Drawing.Point]::Empty, $area.Size)
    $picture.Save((Join-Path $PWD "screenshots\$Name.png"))
}

Run --no-open demo --nights 1 --folder "$folder\nights"
Run setup --folder "$folder\nights" --language en
Run menu
$programs = [Environment]::GetFolderPath('Programs')
$link = (New-Object -ComObject WScript.Shell).CreateShortcut("$programs\Nightfathom.lnk")
$link | Format-List TargetPath, Arguments, IconLocation, Description, WorkingDirectory
if ($link.TargetPath -notlike '*\pythonw.exe' -or $link.Arguments -ne '-m nightfathom.ui') { throw 'The shortcut starts something else.' }
if (-not (Test-Path ($link.IconLocation -replace ',0$'))) { throw 'The shortcut has no icon.' }
$id = (New-Object -ComObject Shell.Application).NameSpace($programs).ParseName('Nightfathom.lnk').ExtendedProperty('System.AppUserModel.ID')
if ($id -ne 'Huskynarr.Nightfathom') { throw "The taskbar would not recognize the window: '$id'" }

foreach ($theme in 'light', 'dark', 'contrast-dark') {
    Run setup --theme $theme
    Start-Process "$programs\Nightfathom.lnk"
    $window = Wait-For 'the window' { Get-Process pythonw -ErrorAction SilentlyContinue | Where-Object MainWindowTitle -eq 'Nightfathom' }
    Start-Sleep 3                              # until everything is drawn
    Save-Screen "windows-$theme"
    python tests/desktop/brightness.py "screenshots/windows-$theme.png" $theme
    if ($LASTEXITCODE) { throw 'The colors do not reach the screen.' }
    $keyboard, $before = (New-Object -ComObject WScript.Shell), "windows-$theme"
    if (-not $keyboard.AppActivate($window.Id)) { throw 'The window does not come to the front.' }
    foreach ($page in 'nights', 'camera', 'settings', 'about') {
        $keyboard.SendKeys('{DOWN}')           # the list on the left has the focus
        Start-Sleep 1
        Save-Screen "windows-$theme-$page"
        if ((Get-FileHash "screenshots\$before.png").Hash -eq (Get-FileHash "screenshots\windows-$theme-$page.png").Hash) {
            throw "The key Down does not open the page $page."
        }
        $before = "windows-$theme-$page"
    }
    if (-not $window.CloseMainWindow() -or -not $window.WaitForExit(20000)) { throw 'The window does not close.' }
}
Run menu --off
if (Test-Path "$programs\Nightfathom.lnk") { throw 'The entry is still there.' }
Remove-Item -Recurse -Force $folder
'ALL GOOD'
