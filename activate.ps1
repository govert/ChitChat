# ChitChat Virtual Environment Activation Script
# Run with: .\activate.ps1

Write-Host "Activating ChitChat virtual environment..." -ForegroundColor Green

# Activate the virtual environment
& ".\.venv\Scripts\Activate.ps1"

Write-Host "Virtual environment activated!" -ForegroundColor Green
Write-Host ""
Write-Host "Quick test commands:" -ForegroundColor Yellow
Write-Host "  python test_audio_stt.py --test capture --duration 5" -ForegroundColor Gray
Write-Host "  python test_audio_stt.py --show-config" -ForegroundColor Gray
Write-Host ""
Write-Host "To deactivate, run: deactivate" -ForegroundColor Yellow