# STT Model Selection Guide

## Available Models

| Model | Size | Memory | RTF | Quality | Use Case |
|-------|------|--------|-----|---------|----------|
| **tiny** | 39MB | ~40MB | <0.1x | Basic | Development, low memory |
| **small** | 244MB | ~250MB | ~0.2x | Good | Balanced performance |
| **medium** | 769MB | ~800MB | ~0.3x | Better | Quality-focused |
| **large-v3** | 1550MB | ~1.5GB | ~0.5x | Best | Maximum accuracy |

## Memory Allocation on 6GB GPU

### Option 1: Memory-Optimized (Recommended)
```
STT (tiny):      40MB
LLM (7B):      4500MB
TTS:            100MB
System:         500MB
Buffers:        400MB
Total:         5540MB ✅
```

### Option 2: Quality-Balanced
```
STT (small):    250MB
LLM (7B):      4500MB
TTS:            100MB
System:         500MB
Buffers:        400MB
Total:         5750MB ✅ (tight)
```

### Option 3: STT-Focused
```
STT (medium):   800MB
LLM (3B):      3000MB
TTS:            100MB
System:         500MB
Buffers:        400MB
Total:         4800MB ✅
```

## Configuration

### Default Setup (config.yaml)
```yaml
stt:
  model: "tiny"          # Start with tiny for optimal memory
  device: "cuda"
  compute_type: "float16"
```

### Startup Scripts

#### Use config defaults:
```powershell
scripts\start-stt-from-config.ps1
```

#### Override specific model:
```powershell
scripts\start-stt.ps1 -Model "small"
scripts\start-stt.ps1 -Model "medium"
```

## Performance Trade-offs

### Speed vs Quality
- **tiny**: Very fast (RTF <0.1x), basic transcription
- **small**: Fast (RTF ~0.2x), good accuracy for most speech
- **medium**: Moderate (RTF ~0.3x), handles accents/noise better
- **large-v3**: Slower (RTF ~0.5x), best for challenging audio

### Memory vs Capability
- **tiny + 7B LLM**: Best conversation intelligence
- **medium + 3B LLM**: Better transcription, simpler responses
- **small + 7B LLM**: Balanced approach (if memory allows)

## Recommendations

### Development/Testing
- Start with **tiny** for fast iteration
- Upgrade to **small** once workflow is stable

### Production Use
- **tiny**: If LLM quality is more important than perfect transcription
- **small**: Best balance for most use cases
- **medium**: If transcription accuracy is critical

### Upgrading Strategy
1. Develop with tiny model
2. Test with small model
3. Evaluate medium model if memory permits
4. Consider larger models only for specialized accuracy needs

## Real-time Performance Targets

| Model | Target RTF | Typical Latency | Memory Headroom |
|-------|------------|----------------|----------------|
| tiny | <0.1x | <300ms | High |
| small | <0.2x | <500ms | Good |
| medium | <0.3x | <700ms | Limited |
| large-v3 | <0.5x | <1000ms | Very Limited |

Choose based on your latency requirements and available GPU memory.