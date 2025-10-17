# ChitChat — Local Speech-to-Speech Pipeline

## Prerequisites (Windows)
- **Python 3.11+** (tested with 3.12)
- **Git**
- **FFmpeg** (for audio processing)
- **NVIDIA drivers** (CUDA runtime for GPU acceleration)
- **Ollama for Windows** (local LLM)
- (Optional) **Node.js** if you later add a UI

## Quick Setup

### 1. Environment Setup
```powershell
# Clone and navigate to project
cd C:\work\ChitChat

# Create virtual environment
python -m venv .venv

# Activate virtual environment (PowerShell)
.\.venv\Scripts\Activate.ps1

# OR activate in Command Prompt
.\.venv\Scripts\activate.bat

# Install dependencies
pip install -r requirements.txt
```

### 2. Audio Device Setup

The configuration is set to use **LifeCam Cinema** microphone (device 15). To verify or change:

```powershell
# List available audio devices and auto-select LifeCam
python list_audio_devices.py

# Show current configuration
python test_audio_stt.py --show-config
```

### 3. Test Audio Capture + STT
```powershell
# Test basic audio capture (5 seconds)
python test_audio_stt.py --test capture --duration 5

# Test Voice Activity Detection
python test_audio_stt.py --test vad --duration 10

# Test STT with captured audio
python test_audio_stt.py --test stt --duration 5

# Test full pipeline
python test_audio_stt.py --test full --duration 15
```

## Configuration

All parameters are configurable in `config.yaml`:

### Audio Capture Parameters
- `sample_rate`: Audio sampling rate (16000 Hz)
- `chunk_ms`: Audio chunk duration (30ms)
- `channels`: Audio channels (1 = mono)
- `device_index`: Microphone device (null = default)
- `record_timeout_s`: Maximum recording duration
- `output_dir`: Directory for saved audio files

### Voice Activity Detection (VAD)
- `energy_threshold`: Energy level threshold (0.0-1.0)
- `min_silence_ms`: Minimum silence to detect end of speech
- `min_speech_ms`: Minimum speech duration to consider valid
- `max_speech_ms`: Maximum speech segment length
- `pre_speech_ms`: Buffer before speech starts
- `post_speech_ms`: Buffer after speech ends

### Parameter Experimentation
```powershell
# Edit config.yaml, then test changes:
python test_audio_stt.py --show-config
python test_audio_stt.py --test vad --duration 10

# Common adjustments:
# - Lower energy_threshold (0.005) for quieter environments
# - Increase min_silence_ms (500) for longer pauses
# - Adjust max_speech_ms (8000) for longer utterances
```

## Full Pipeline Services

When ready for the complete pipeline:

- **STT:** faster-whisper HTTP server (`scripts/start-stt.ps1`)
- **Local LLM:** Ollama `qwen2.5:7b-instruct` (`scripts/start-llm.ps1`)
- **TTS:** Piper HTTP server (`scripts/start-tts.ps1`)
- **Orchestrator:** `python orchestrator/main.py --config config.yaml`

## Directory Structure
```
ChitChat/
├── .venv/                  # Virtual environment
├── recordings/             # Captured audio files
├── stt_logs/              # STT transcription logs
├── orchestrator/          # Main pipeline code
├── scripts/               # Service startup scripts
├── config.yaml           # Configuration file
├── test_audio_stt.py     # Audio/STT testing script
└── requirements.txt      # Python dependencies
```
