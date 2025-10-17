# AGENTS.md — Local-first speech→LLM→speech pipeline (Windows)

## 🎯 Project Goal
Build a **local-first speech-to-speech AI pipeline** optimized for Windows with GPU acceleration. The system processes voice input through local STT, uses a small local LLM for prompt polishing, then streams to a remote LLM for responses, with local TTS output.

**Current Pipeline Flow**
```
LifeCam Mic → VAD → STT (faster-whisper/CUDA) → Local LLM (Ollama) → Remote LLM → TTS (Piper)
    48kHz   →16kHz→     16kHz audio chunks    →    Text polish    →  Streaming  → Audio out
```

## 🚀 Implementation Status

### ✅ **Phase 1: Audio Capture & STT Foundation** (COMPLETED)
- **Real-time microphone capture** with LifeCam Cinema integration
- **Sample rate conversion** (48kHz device → 16kHz processing)
- **Voice Activity Detection (VAD)** with configurable energy thresholds
- **Audio file recording** and management
- **STT client framework** with HTTP server integration
- **Comprehensive testing suite** with parameter experimentation tools

### 🔄 **Phase 2: Service Integration** (NEXT)
- STT server deployment (faster-whisper)
- Local LLM integration (Ollama + Qwen2.5)
- TTS server setup (Piper)
- Full pipeline orchestration

### 📋 **Phase 3: Production Features** (PLANNED)
- Streaming optimizations
- Barge-in capability
- Health monitoring
- Auto-restart mechanisms

## 💻 Technical Architecture

### **Audio Processing**
- **Device:** Microsoft LifeCam Cinema (48kHz native)
- **Processing:** Real-time conversion to 16kHz mono
- **VAD:** Energy-based detection with configurable thresholds
- **Format:** PCM16 for STT compatibility

### **Services Stack**
- **STT:** faster-whisper (medium model, CUDA, float16)
- **Local LLM:** Qwen2.5-7B-Instruct Q4 via Ollama
- **Remote LLM:** OpenAI GPT-4.1 (configurable)
- **TTS:** Piper (en_US-lessac-medium voice)

### **Resource Allocation (6GB GPU Target)**
- **Primary GPU:** STT processing (faster-whisper)
- **Secondary GPU:** Limited local LLM layers (if memory allows)
- **CPU:** TTS processing, orchestration logic

## 🛠️ Current Implementation

### **Completed Components** (`orchestrator/` package)
- **`audio.py`** - Real-time microphone capture with sample rate conversion
- **`vad.py`** - Energy-based voice activity detection with streaming support
- **`stt_client.py`** - HTTP client for faster-whisper server integration
- **`polisher.py`** - Local LLM client for prompt refinement
- **`remote_client.py`** - Remote LLM streaming client (OpenAI/Anthropic)
- **`tts_client.py`** - TTS HTTP client framework
- **`main.py`** - Pipeline orchestration entry point

### **Testing & Development Tools**
- **`test_audio_stt.py`** - Comprehensive testing suite with multiple modes
- **`list_audio_devices.py`** - Audio device selection and configuration
- **`activate.ps1`** - Virtual environment activation helper

### **Configuration Management**
- **`config.yaml`** - Centralized parameter configuration
- **`requirements.txt`** - Python dependencies with audio processing
- **`.env.example`** - Environment variable template

## 🎯 Performance Targets

### **Latency Goals**
- **End-of-speech → first TTS byte:** ≤ 1.5s (with hot models)
- **VAD detection:** ≤ 300ms silence threshold
- **STT processing:** Real-time factor < 0.3x

### **Quality Targets**
- **Prompt polishing:** ≤ 150 tokens output
- **Audio quality:** 16kHz/16-bit for STT compatibility
- **Voice activity:** Minimum 100ms speech segments

## 🚀 Quick Start

### **Development Setup**
```powershell
# Clone and setup
git clone <repo-url>
cd ChitChat
.\activate.ps1

# Test audio capture
python test_audio_stt.py --test capture --duration 5

# Test VAD
python test_audio_stt.py --test vad --duration 10

# Show configuration
python test_audio_stt.py --show-config
```

### **Service Deployment** (Next Phase)
```powershell
# Start services (when implemented)
scripts\start-stt.ps1      # faster-whisper server
scripts\start-llm.ps1      # Ollama + Qwen2.5
scripts\start-tts.ps1      # Piper TTS server
scripts\start-orchestrator.ps1  # Main pipeline
```

## 📊 Current Status Summary

**✅ Foundation Complete:** Audio capture, VAD, STT framework, configuration system
**🔄 Next Phase:** Service integration and full pipeline testing
**📈 Future:** Production optimization and deployment automation
