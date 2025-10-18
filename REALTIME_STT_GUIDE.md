# Real-time STT Guide

## Overview

ChitChat now includes a complete real-time speech-to-text system with:
- **Memory-based processing** (no temp files)
- **4 recognition modes** optimized for different use cases
- **Intelligent chunking** for continuous speech
- **VAD optimization** for reliable speech detection
- **End-to-end latency** under 500ms

## Quick Start

### 1. Start STT Server
```powershell
scripts\start-stt-from-config.ps1
```

### 2. Test VAD (if having issues)
```powershell
python simple_vad_test.py
```
- Should detect speech when you speak
- If no speech detected, threshold may need adjustment

### 3. Run Real-time STT
```powershell
# Basic real-time (30 seconds)
python realtime_stt_processor.py

# Continuous chunking (60 seconds)
python continuous_stt_processor.py
```

## Recognition Modes

| Mode | RTF Target | Use Case | Quality |
|------|-----------|----------|---------|
| **realtime** | <0.1x | Interactive apps | Good |
| **fast** | <0.2x | Quick transcription | Better |
| **balanced** | <0.4x | General purpose | Very Good |
| **accurate** | <0.8x | Critical accuracy | Best |

### Change Recognition Mode
```powershell
# Start optimized server with specific mode
python optimized_stt_server.py --mode realtime

# Or test different modes
curl -X POST "http://127.0.0.1:8081/transcribe?mode=fast" -F "audio=@test.wav"
```

## Processing Types

### Real-time Processor
- **Use case**: Interactive applications, voice commands
- **Method**: VAD detects speech segments → immediate STT processing
- **Latency**: ~200-500ms end-to-end
- **Memory**: Minimal buffering

```powershell
python realtime_stt_processor.py
```

### Continuous Processor
- **Use case**: Long conversations, meetings, dictation
- **Method**: Overlapping chunks with context preservation
- **Chunk size**: 8s with 1.5s overlap (configurable)
- **Memory**: Rolling buffer management

```powershell
python continuous_stt_processor.py
```

## Configuration

### VAD Settings (`config.yaml`)
```yaml
vad:
  energy_threshold: 0.004      # Lowered for better detection
  min_silence_ms: 300          # End-of-speech detection
  min_speech_ms: 100           # Minimum valid speech
  max_speech_ms: 5000          # Maximum segment length
```

### STT Settings
```yaml
stt:
  model: "tiny"                # tiny (40MB), small (250MB), medium (800MB)
  recognition_mode: "realtime" # realtime, fast, balanced, accurate
  device: "cuda"               # GPU acceleration
  compute_type: "float16"      # Precision/speed balance
```

### Real-time Settings
```yaml
realtime:
  chunk_duration: 10.0         # Continuous mode chunk size
  overlap_duration: 2.0        # Overlap for context
  max_silence_gap: 3.0         # Force boundary after silence
  latency_target_ms: 500       # Target end-to-end latency
```

## Performance Tuning

### Memory Optimization
- **Tiny model**: ~40MB (leaves 5.5GB for LLM)
- **No temp files**: Direct memory processing
- **Streaming buffers**: Minimal memory footprint

### Latency Optimization
- **20ms audio chunks**: Better responsiveness
- **VAD tuning**: Quick speech detection
- **Recognition modes**: Speed vs accuracy trade-offs

### GPU Utilization
```powershell
# Check GPU usage
curl http://127.0.0.1:8081/stats
```

## Troubleshooting

### No Speech Detected
1. **Test VAD**:
   ```powershell
   python simple_vad_test.py
   ```

2. **Check energy levels**:
   - Should see speech detections when speaking
   - Energy should be above threshold (0.004)

3. **Adjust threshold if needed**:
   ```powershell
   # Test with lower threshold
   python debug_vad.py --threshold 0.002
   ```

### Poor Recognition Quality
1. **Try higher quality mode**:
   - Change `recognition_mode` to "balanced" or "accurate"
   - Use larger model ("small" or "medium")

2. **Check microphone**:
   ```powershell
   python stt_quick_test.py mic
   ```

### High Latency
1. **Use realtime mode**: Fastest recognition
2. **Reduce chunk size**: Smaller audio segments
3. **Check GPU**: Ensure CUDA acceleration

## Performance Metrics

### Expected Performance (Tiny Model + RTX GPU)
- **Real-time Factor**: <0.1x (very fast)
- **End-to-end Latency**: 200-500ms
- **Memory Usage**: ~40MB STT + minimal buffers
- **Accuracy**: Good for conversation, excellent for commands

### Monitoring
```powershell
# Real-time stats during processing
python realtime_stt_processor.py
# Shows: latency, RTF, success rate, segments/minute

python continuous_stt_processor.py
# Shows: chunk stats, context preservation, processing efficiency
```

## Integration Examples

### Custom Result Handler
```python
def my_result_handler(result):
    text = result.get('text', '').strip()
    latency = result.get('end_to_end_latency', 0) * 1000
    confidence = result.get('language_probability', 0)

    if text:
        print(f"[{time.strftime('%H:%M:%S')}] \"{text}\"")
        print(f"    Latency: {latency:.0f}ms, Confidence: {confidence:.2f}")

processor = RealtimeSTTProcessor(result_callback=my_result_handler)
```

### Configuration Override
```python
processor = ContinuousSTTProcessor(
    chunk_duration=12.0,     # Longer chunks
    overlap_duration=3.0,    # More overlap
    max_silence_gap=2.0      # Shorter silence tolerance
)
```

## Next Steps

✅ **Real-time STT**: Complete and optimized
🔄 **Next**: LLM integration for speech-to-speech pipeline
📋 **Future**: TTS integration and full orchestration

The real-time STT system is production-ready and optimized for the ChitChat speech-to-speech pipeline!