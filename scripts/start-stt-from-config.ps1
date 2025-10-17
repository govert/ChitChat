# scripts/start-stt-from-config.ps1 - Start STT server using config.yaml settings
param(
  [string]$ConfigFile = "config.yaml"
)

Write-Host "Starting STT server from config..." -ForegroundColor Green

# Read configuration from YAML (simple parsing)
if (Test-Path $ConfigFile) {
  $lines = Get-Content $ConfigFile

  # Find STT section and extract values
  $inSttSection = $false
  $model = "tiny"
  $device = "cuda"
  $computeType = "float16"
  $url = "http://127.0.0.1:8081"

  foreach ($line in $lines) {
    if ($line -match "^stt:") {
      $inSttSection = $true
      continue
    }

    if ($inSttSection) {
      # Exit STT section if we hit another top-level section
      if ($line -match "^[a-zA-Z_]+:" -and $line -notmatch "^\s") {
        break
      }

      # Parse STT configuration values
      if ($line -match '^\s*model:\s*"?([^"#]*)"?') {
        $model = $matches[1].Trim()
      }
      elseif ($line -match '^\s*device:\s*"?([^"#]*)"?') {
        $device = $matches[1].Trim()
      }
      elseif ($line -match '^\s*compute_type:\s*"?([^"#]*)"?') {
        $computeType = $matches[1].Trim()
      }
      elseif ($line -match '^\s*url:\s*"?([^"#]*)"?') {
        $url = $matches[1].Trim()
      }
    }
  }

  # Extract port from URL
  if ($url -match ":(\d+)") {
    $port = $matches[1]
  } else {
    $port = "8081"
  }
} else {
  Write-Host "Config file not found: $ConfigFile" -ForegroundColor Red
  Write-Host "Using defaults: tiny model on CUDA" -ForegroundColor Yellow
  $model = "tiny"
  $device = "cuda"
  $computeType = "float16"
  $port = "8081"
}

Write-Host "Configuration:" -ForegroundColor Cyan
Write-Host "  Model: $model" -ForegroundColor White
Write-Host "  Device: $device" -ForegroundColor White
Write-Host "  Port: $port" -ForegroundColor White
Write-Host "  Compute Type: $computeType" -ForegroundColor White
Write-Host ""

# Model memory usage info
switch ($model) {
  "tiny" { Write-Host "Memory usage: ~40MB (fast, basic accuracy)" -ForegroundColor Green }
  "small" { Write-Host "Memory usage: ~250MB (good balance)" -ForegroundColor Yellow }
  "medium" { Write-Host "Memory usage: ~800MB (better accuracy)" -ForegroundColor Orange }
  "large-v3" { Write-Host "Memory usage: ~1.5GB (best accuracy)" -ForegroundColor Red }
  default { Write-Host "Memory usage: varies by model" -ForegroundColor Gray }
}
Write-Host ""

# Activate virtual environment and start server
& ".\.venv\Scripts\Activate.ps1"
python whisper_stt_server.py --model $model --port $port --device $device --compute-type $computeType