# scripts/start-tts.ps1
param(
  [string]$Voice = "en_US-lessac-medium",
  [string]$Port = "8085"
)
# If using Piper HTTP server from piper-tts package
python -m piper.http_server --voice $Voice --port $Port
