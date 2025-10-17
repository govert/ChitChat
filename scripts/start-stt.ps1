# scripts/start-stt.ps1
param(
  [string]$Model = "medium",
  [string]$Port = "8081"
)
# Example: run your own minimal STT HTTP server wrapping faster-whisper.
# Agent: implement a proper server; this is a placeholder call.
Write-Host "Start your faster-whisper server on port $Port with model $Model"
