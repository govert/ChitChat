# scripts/start-llm.ps1
# Start Ollama daemon and warm Qwen2.5 7B instruct
Start-Process -NoNewWindow -FilePath "ollama" -ArgumentList "serve"
Start-Sleep -Seconds 2
& ollama run qwen2.5:7b-instruct
