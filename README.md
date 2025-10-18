# ChitChat 🎙️🤖

> **Local-first speech-to-speech AI pipeline for Windows**

A high-performance, local-first speech-to-speech AI system optimized for Windows with GPU acceleration. ChitChat processes voice input through local STT, uses a small local LLM for prompt polishing, then streams to remote LLMs for responses with local TTS output.

![Pipeline Flow](https://img.shields.io/badge/Pipeline-Mic%20→%20VAD%20→%20STT%20→%20LLM%20→%20TTS-blue)
![Status](https://img.shields.io/badge/Status-Phase%201%20Complete-green)
![Platform](https://img.shields.io/badge/Platform-Windows-lightblue)

## 🚀 Quick Start

### Prerequisites
- **Python 3.11+** (tested with 3.12)
- **NVIDIA GPU** with CUDA drivers (6GB+ recommended)
- **Microsoft LifeCam** or compatible microphone
- **Git** for repository management

### Setup & Installation

```powershell
# Clone the repository
git clone https://github.com/govert/ChitChat.git
cd ChitChat

# Setup virtual environment
python -m venv .venv
.\activate.ps1

# Install dependencies
pip install -r requirements.txt

# Test your setup
python test_audio_stt.py --show-config
```

### Audio Capture & STT Testing

```powershell
# Test microphone capture (5 seconds)
python test_audio_stt.py --test capture --duration 5

# Test voice activity detection
python test_audio_stt.py --test vad --duration 10

# Test complete Audio → STT workflow (with mock server)
python mock_stt_server.py  # In separate terminal
python test_audio_stt.py --test audio-stt --duration 5

# Test STT with existing audio file
python test_audio_stt.py --test stt --audio-file recordings/your_file.wav

# List available audio devices
python list_audio_devices.py
```

## 🏗️ Architecture

### Current Pipeline Flow
```
LifeCam Mic → VAD → STT Server → Local LLM → Remote LLM → TTS → Audio Out
   48kHz    →16kHz→   (CUDA)   →  (Ollama)  → (OpenAI)  →(Piper)→ Speakers
```

### Key Features
- **🎤 Real-time audio capture** with automatic sample rate conversion
- **🔊 Voice Activity Detection** with configurable energy thresholds
- **🧠 Dual LLM approach** - local for prompt polishing, remote for responses
- **⚡ GPU acceleration** for STT processing
- **🔧 Highly configurable** via YAML configuration
- **🧪 Comprehensive testing** suite for experimentation

## 📁 Project Structure

```
ChitChat/
├── 📁 orchestrator/          # Core pipeline components
│   ├── audio.py             # Real-time microphone capture
│   ├── vad.py               # Voice activity detection
│   ├── stt_client.py        # STT server integration
│   ├── polisher.py          # Local LLM prompt refinement
│   ├── remote_client.py     # Remote LLM streaming
│   ├── tts_client.py        # Text-to-speech client
│   └── main.py              # Pipeline orchestration
├── 📁 scripts/              # Service startup scripts
├── 📁 recordings/           # Audio recordings (gitignored)
├── 📁 stt_logs/            # STT transcription logs
├── ⚙️ config.yaml           # Configuration parameters
├── 🧪 test_audio_stt.py     # Testing suite
├── 🎧 list_audio_devices.py # Device selection tool
└── 📚 README_local.md       # Local setup guide
```

## ⚙️ Configuration

All settings are managed through `config.yaml`:

### Audio Capture
```yaml
audio_capture:
  device_sample_rate: 48000    # LifeCam native rate
  target_sample_rate: 16000    # STT processing rate
  device_index: 15             # LifeCam Cinema device
  chunk_ms: 30                 # Audio chunk duration
```

### Voice Activity Detection
```yaml
vad:
  energy_threshold: 0.01       # Speech detection sensitivity
  min_silence_ms: 300          # End-of-speech detection
  min_speech_ms: 100           # Minimum valid speech
  max_speech_ms: 5000          # Maximum segment length
```

### Service Endpoints
```yaml
stt:
  url: "http://127.0.0.1:8081"
  model: "medium"
  device: "cuda"

llm_local:
  url: "http://127.0.0.1:11434/api/generate"
  model: "qwen2.5:7b-instruct"
  max_output_tokens: 150

remote:
  provider: "openai"
  model: "gpt-4.1"
```

## 🧪 Testing & Development

### Interactive STT Console (Recommended)

The interactive STT console provides a full-featured interface for testing and tuning:

```powershell
python stt_interactive.py
```

**Features:**
- 🎤 Test microphone with real-time energy visualization
- 🎚️ Interactive VAD threshold adjustment
- 📊 Energy statistics (min/avg/max) for optimal tuning
- 🎙️ Voice activity detection testing with live energy display
- 🗣️ Real-time continuous STT transcription
- 💾 Sliding audio buffer (prevents unbounded memory growth)
- ⏸️ **Robust Ctrl+C support** - interrupt at any time, even during HTTP requests
- 🛡️ Graceful error handling with asyncio.CancelledError support
- ✅ STT server health checks
- 📝 Automatic transcription logging

**Menu Options:**
1. Test microphone levels (with threshold adjustment)
2. Test VAD detection (with threshold adjustment)
3. Start continuous STT (unlimited)
4. Start timed STT test (30 seconds)
5. Adjust VAD threshold manually
6. Check STT server status
7. Show configuration
8. Exit

### Command-Line Test Modes

```powershell
# Audio capture test
python test_audio_stt.py --test capture --duration 5

# Voice activity detection test
python test_audio_stt.py --test vad --duration 10

# STT transcription test
python test_audio_stt.py --test stt --duration 5

# Full pipeline test (when services are running)
python test_audio_stt.py --test full --duration 15

# Show current configuration
python test_audio_stt.py --show-config
```

### VAD Threshold Tuning Guide

The interactive console (option 1) provides real-time energy statistics to help you find the optimal threshold for your environment:

**Environment-Based Thresholds:**
```yaml
# Very quiet environment (home office, night)
vad:
  energy_threshold: 0.001 - 0.002

# Quiet environment (normal home)
vad:
  energy_threshold: 0.002 - 0.004

# Normal environment (office, daytime)
vad:
  energy_threshold: 0.004 - 0.010

# Noisy environment (cafe, open office)
vad:
  energy_threshold: 0.010 - 0.020
```

**Quick Tuning Workflow:**
1. Run `python stt_interactive.py`
2. Select option 1 (Test microphone levels)
3. Speak for 5 seconds
4. Review energy statistics (min/avg/max)
5. Use suggested optimal threshold (2x average)
6. Test with option 2 (VAD detection)
7. Adjust if needed
8. Start continuous STT (option 3) for real-time testing

**Other VAD Parameters:**
```yaml
# For longer pauses between words
vad:
  min_silence_ms: 500          # Wait longer before ending speech

# For longer utterances
vad:
  max_speech_ms: 8000          # Allow longer speech segments
```

## 🚀 Implementation Status

### ✅ Phase 1: Audio Foundation (COMPLETED)
- [x] Real-time microphone capture with LifeCam integration
- [x] Sample rate conversion (48kHz → 16kHz)
- [x] Voice Activity Detection with configurable thresholds
- [x] Audio file recording and management
- [x] STT client framework
- [x] Comprehensive testing suite
- [x] Parameter experimentation tools

### ✅ Phase 2: STT Integration (COMPLETED)
- [x] STT server deployment (faster-whisper with CUDA)
- [x] Real-time speech-to-text transcription
- [x] Interactive testing console with threshold tuning
- [x] Energy-based VAD with visual feedback
- [x] Continuous STT mode with automatic logging
- [x] Health monitoring and statistics
- [x] End-to-end audio → STT testing

### 🔄 Phase 3: LLM & TTS Integration (IN PROGRESS)
- [ ] Local LLM integration (Ollama + Qwen2.5)
- [ ] TTS server setup (Piper)
- [ ] Full pipeline orchestration
- [ ] End-to-end speech-to-speech testing

### 📋 Phase 4: Production Features (PLANNED)
- [ ] Streaming optimizations
- [ ] Barge-in capability
- [ ] Health monitoring & auto-restart
- [ ] Performance profiling
- [ ] Docker deployment

## 🔧 Hardware Requirements

### Minimum Configuration
- **CPU:** Modern x64 processor
- **RAM:** 8GB (16GB recommended)
- **GPU:** NVIDIA GPU with 4GB+ VRAM
- **Storage:** 10GB available space
- **Audio:** USB microphone or webcam with mic

### Recommended Configuration
- **CPU:** Intel i5/AMD Ryzen 5 or better
- **RAM:** 16GB+
- **GPU:** NVIDIA RTX series with 6GB+ VRAM
- **Storage:** 20GB SSD space
- **Audio:** Microsoft LifeCam Cinema or equivalent

## 🛠️ Services Setup (Next Phase)

When ready for full pipeline deployment:

```powershell
# Start STT server
scripts\start-stt.ps1

# Start local LLM (Ollama)
scripts\start-llm.ps1

# Start TTS server
scripts\start-tts.ps1

# Start orchestrator
scripts\start-orchestrator.ps1
```

## 📊 Performance Targets

- **End-of-speech → TTS audio:** ≤ 1.5 seconds
- **VAD detection latency:** ≤ 300ms
- **STT real-time factor:** < 0.3x
- **Prompt polishing:** ≤ 150 tokens

## 🤝 Contributing

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/amazing-feature`)
3. Make your changes and test thoroughly
4. Commit your changes (`git commit -m 'Add amazing feature'`)
5. Push to the branch (`git push origin feature/amazing-feature`)
6. Open a Pull Request

## 📄 License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

## 🙏 Acknowledgments

- **faster-whisper** for high-performance STT
- **Ollama** for local LLM deployment
- **Piper** for neural text-to-speech
- **sounddevice** for Python audio capture

## 📚 Documentation

- [AGENTS.md](AGENTS.md) - Detailed technical architecture
- [README_local.md](README_local.md) - Local development setup
- [config.yaml](config.yaml) - Configuration reference

---

**Built with ❤️ for local-first AI workflows**