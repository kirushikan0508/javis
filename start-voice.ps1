# Starts a Jarvis voice chat. Reads the ElevenLabs key from the Windows user
# variables, so it also works in terminals opened before the key was saved.
$env:ELEVENLABS_API_KEY = [Environment]::GetEnvironmentVariable('ELEVENLABS_API_KEY', 'User')
if (-not $env:ELEVENLABS_API_KEY) { Write-Host 'ELEVENLABS_API_KEY is not set in your user variables.' -ForegroundColor Yellow }
& "$PSScriptRoot\jarvis.cmd" chat --voice --skip-runtime-panel
