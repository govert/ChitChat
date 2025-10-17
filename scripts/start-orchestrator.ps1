# scripts/start-orchestrator.ps1
param(
  [string]$Config = "config.yaml"
)
python orchestrator/main.py --config $Config
