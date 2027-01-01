# Uses the installed command in Windows PowerShell or PowerShell 7, with a simulated camera: tests/cli/smoke.ps1
$ErrorActionPreference = 'Stop'
$folder = Join-Path ([IO.Path]::GetTempPath()) "nightfathom $([guid]::NewGuid())"
New-Item -ItemType Directory $folder | Out-Null
$env:NIGHTFATHOM_INI = "$folder\nightfathom.ini"
$env:NIGHTFATHOM_CAMERA = 'simulated'
"PowerShell $($PSVersionTable.PSVersion)"

# The command succeeds and prints the text
function Expect([string]$Text, [scriptblock]$Command) {
    Write-Host "PS> $("$Command".Trim())"
    $ErrorActionPreference = 'Continue'        # Windows PowerShell takes messages on stderr for errors
    $output = (& $Command 2>&1 | Out-String)
    Write-Host $output
    if ($LASTEXITCODE) { throw "FAILED with exit code $LASTEXITCODE" }
    if (-not $output.Contains($Text)) { throw "MISSING: $Text" }
}
function Exists([string[]]$Files) {
    foreach ($file in $Files) { if (-not (Test-Path $file) -or -not (Get-Item $file).Length) { throw "MISSING FILE: $file" } }
}

Expect 'Nightfathom ' { nightfathom --version }
Expect 'start automatically every evening' { nightfathom --help }
Expect 'nightfathom.ini' { nightfathom setup --folder "$folder\My nights" --area 0 2 40 34 --language en }
Expect 'no night is running' { python -m nightfathom status }

Expect 'Recording finished' { nightfathom night }
$night = (Get-ChildItem "$folder\My nights" -Directory | Select-Object -First 1).FullName
Exists @('report.png', 'result.json', 'timeline.csv', 'presentation.pdf', 'presentation.pptx' | ForEach-Object { "$night\$_" })
Exists @('overview.html', 'nights.csv', 'nightfathom.log' | ForEach-Object { "$folder\My nights\$_" })
Expect '% calm' { nightfathom status }
Expect 'in bed' { nightfathom --no-open analyze }
Expect 'overview.html' { nightfathom --no-open overview }
Expect 'doctor.html' { nightfathom --no-open doctor }
Expect 'presentation-5.png' { nightfathom --no-open export --format png csv --to "$folder\out" }
Exists "$folder\out\nights.csv"

'--- a night in the background, ended from here'
$env:NIGHTFATHOM_CAMERA = 'live'
$running = Start-Process nightfathom -ArgumentList 'record' -PassThru -WindowStyle Hidden -RedirectStandardOutput "$folder\record.txt"
foreach ($i in 1..60) { if ((nightfathom status | Out-String).Contains('recording')) { break }; Start-Sleep -Milliseconds 500 }
Expect 'recording' { nightfathom status }
Expect 'already running' { nightfathom record }
Expect 'ends now' { nightfathom stop }
if (-not $running.WaitForExit(120000)) { throw 'The night does not end.' }
Get-Content "$folder\record.txt"
if (-not (Get-Content "$folder\record.txt" -Raw).Contains('Stopped by hand')) { throw 'MISSING: Stopped by hand' }
Expect 'no night is running' { nightfathom status }

'--- automatic start, also from a time when the program had another name'
Register-ScheduledTask -TaskName Tiefschlaf -Action (New-ScheduledTaskAction -Execute cmd.exe) | Out-Null
Expect '22:30' { nightfathom schedule 22:30 }
if (Get-ScheduledTask | Where-Object TaskName -eq Tiefschlaf) { throw 'The task with the old name is still there.' }
$task = Get-ScheduledTask -TaskName Nightfathom
$task.Actions | Format-List Execute, Arguments
if ("$($task.Triggers[0].StartBoundary)" -notlike '*T22:30*') { throw 'The start time is wrong.' }
Expect 'every day at 22:30' { nightfathom status }
Expect 'turned off' { nightfathom schedule --off }
if (Get-ScheduledTask | Where-Object TaskName -eq Nightfathom) { throw 'The task is still there.' }
Expect 'turned off' { nightfathom schedule --off }
Expect 'Automatic start:  off' { nightfathom status }
Remove-Item -Recurse -Force $folder
'ALL GOOD'
