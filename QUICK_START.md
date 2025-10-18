# Quick Start Guide - ChitChat STT Testing

## Current Status
- ✅ STT Server is running and healthy (tiny model, CUDA, GTX 1660 Ti)
- ✅ Audio capture working (48kHz → 16kHz)
- ✅ VAD configured (threshold: 0.004)

## Quick Commands

### 1. Test Basic Audio Capture (5 seconds)
```powershell
.venv\Scripts\python.exe test_audio_stt.py --test capture --duration 5
```
This records audio and saves to `recordings/` folder.

### 2. Test Full Audio → STT Workflow (5 seconds)
```powershell
.venv\Scripts\python.exe test_audio_stt.py --test audio-stt --duration 5
```
This captures audio and transcribes it in one go.

### 3. Use the Interactive STT Console (Recommended)
```powershell
.venv\Scripts\python.exe stt_interactive.py
```
Interactive menu with options:
1. Test microphone levels (with real-time energy visualization & threshold adjustment)
2. Test VAD detection (with timestamp display & threshold adjustment)
3. Start continuous STT (unlimited real-time transcription)
4. Start timed STT test (30 seconds)
5. Adjust VAD threshold manually (interactive guide)
6. Check STT server status (health & GPU stats)
7. Show configuration
8. Exit

**Features:**
- 📊 Real-time energy statistics (min/avg/max)
- 🎚️ Interactive threshold adjustment after tests
- ⏱️ Proper timestamp formatting (no "Nonems" issues)
- 🔧 Environment-specific threshold suggestions
- ✅ Auto-detect optimal threshold (2x average)
- 💾 Sliding audio buffer (prevents memory growth)
- ⏸️ **Robust Ctrl+C support** - works at any time, even during transcription
- 🔄 Designed for voice chat agents
- 🛡️ Graceful error handling (no crashes)

### 4. Run Automated Tests
```powershell
.venv\Scripts\python.exe test_working_console.py
```
Runs all tests automatically (mic → VAD → STT).

### 5. Simple Console (Wrapper)
```powershell
.venv\Scripts\python.exe simple_stt_console.py
```
Simple menu-driven interface.

## What Each Test Does

### Microphone Test
- Shows real-time audio energy levels
- Visual bar graph with VAD threshold marker
- Checks if your audio levels are good for speech detection

### VAD Test
- Detects when you start and stop speaking
- Shows speech segment timestamps
- Useful for tuning VAD threshold

### Continuous STT
- Real-time speech-to-text
- Automatically detects speech segments
- Transcribes each segment
- Shows processing time and statistics

## Troubleshooting

### "STT server not available"
Start the STT server:
```powershell
.\scripts\start-stt-from-config.ps1
```

### Audio levels too low
Edit `config.yaml` and lower the VAD threshold:
```yaml
vad:
  energy_threshold: 0.002  # Lower = more sensitive
```

### Audio device not found
List available devices:
```powershell
.venv\Scripts\python.exe list_audio_devices.py
```
Then update `device_index` in `config.yaml`.

## Current Configuration

**Audio:**
- Device: LifeCam Cinema (index 15)
- Sample rates: 48000Hz → 16000Hz
- Chunk size: 30ms

**VAD:**
- Threshold: 0.004 (energy level)
- Min silence: 300ms
- Min speech: 100ms
- Max speech: 5000ms

**STT:**
- Model: tiny (~40MB, fast)
- Device: CUDA (GTX 1660 Ti)
- Server: http://127.0.0.1:8081

## Next Steps

1. **Test basic capture**: Verify audio input works
2. **Test VAD**: Tune speech detection sensitivity
3. **Test STT**: Verify transcription accuracy
4. **Adjust settings**: Fine-tune for your environment
5. **Run continuous**: Use for real-time testing

## Files Generated

- `recordings/` - Audio files from tests
- `stt_logs/` - Transcription logs (JSONL format)

## Status Check

Check if everything is running:
```powershell
# Check STT server
curl http://127.0.0.1:8081/health

# Check GPU stats
curl http://127.0.0.1:8081/stats
```

## Working Files

- ✅ `test_audio_stt.py` - Main testing tool
- ✅ `stt_interactive.py` - Interactive console (RECOMMENDED)
- ✅ `simple_stt_console.py` - Simple wrapper
- ❌ `stt_console.py` - Old version (deprecated)
- ❌ `live_stt_console.py` - Old version (deprecated)
