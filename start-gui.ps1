# Opens the Jarvis browser interface. Keep this window open while using it;
# press Ctrl+C here to shut Jarvis down.
param([switch] $NoBrowser)

$Host.UI.RawUI.WindowTitle = 'Jarvis'
$url = 'http://127.0.0.1:5173'
$jarvis = "$PSScriptRoot\OpenJarvis\.venv\Scripts\jarvis.exe"

# Already running? Just open the page.
try {
    $null = Invoke-WebRequest $url -UseBasicParsing -TimeoutSec 3
    if (-not $NoBrowser) { Start-Process $url }
    exit 0
} catch { }

$env:PYTHONUTF8 = '1'
$env:Path = "$PSScriptRoot\.tools\node;$env:Path"
$env:npm_config_cache = "$PSScriptRoot\.tools\npm-cache"
$env:ELEVENLABS_API_KEY = [Environment]::GetEnvironmentVariable('ELEVENLABS_API_KEY', 'User')

Write-Host 'Starting Jarvis... the page opens by itself when it is ready.'
# The simple agent (no tools) answers faster and better with a small local model.
& $jarvis start --port 8000 --agent simple

# "jarvis gui" reuses this server once it answers.
$ready = $false
for ($i = 0; $i -lt 60 -and -not $ready; $i++) {
    try { $null = Invoke-WebRequest 'http://127.0.0.1:8000/health' -UseBasicParsing -TimeoutSec 3; $ready = $true }
    catch { Start-Sleep -Seconds 1 }
}
if (-not $ready) {
    Write-Host "The Jarvis server did not start. See $env:USERPROFILE\.openjarvis\server.log" -ForegroundColor Red
    & $jarvis stop
    Read-Host 'Press Enter to close'
    exit 1
}

try {
    if ($NoBrowser) { & $jarvis gui --no-browser } else { & $jarvis gui }
    if ($LASTEXITCODE -ne 0) { Read-Host 'Jarvis stopped with an error. Press Enter to close' }
} finally {
    & $jarvis stop
}
