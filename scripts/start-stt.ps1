# scripts/start-stt.ps1 - Start faster-whisper STT server
param(
  [string]$Model = "tiny",           # Default to tiny for optimal memory usage
  [string]$Port = "8081",
  [string]$Device = "cuda",
  [string]$ComputeType = "float16"
)

Write-Host "Starting faster-whisper STT server..." -ForegroundColor Green
Write-Host "Model: $Model" -ForegroundColor Cyan
Write-Host "Device: $Device" -ForegroundColor Cyan
Write-Host "Port: $Port" -ForegroundColor Cyan
Write-Host "Compute Type: $ComputeType" -ForegroundColor Cyan
Write-Host ""

# Activate virtual environment and start server
& ".\.venv\Scripts\Activate.ps1"
python whisper_stt_server.py --model $Model --port $Port --device $Device --compute-type $ComputeType
