# Sliding Audio Buffer for Voice Chat Agents

## Problem with Unbounded Buffer

The original `AudioBuffer` class kept accumulating audio indefinitely:
```python
def add_chunk(self, chunk: bytes, timestamp: float):
    self.buffer.extend(chunk)  # Grows forever!
```

**Issues:**
- Memory grows without bound during long conversations
- After 10 minutes: ~20MB of audio data
- After 1 hour: ~120MB of audio data
- Eventually causes memory issues
- Not suitable for voice chat agents that run continuously

## Solution: Sliding Window Buffer

The new `SlidingAudioBuffer` maintains a fixed-size window:

```python
class SlidingAudioBuffer:
    def __init__(self, sample_rate: int = 16000, max_duration_s: float = 30.0):
        self.max_bytes = int(sample_rate * 2 * max_duration_s)
        # Keeps only last 30 seconds of audio
```

### How It Works

1. **Add chunks normally** until buffer is full
2. **When full**, trim old data from the front
3. **Track buffer start** timestamp to adjust segment extraction
4. **Bounded memory**: Always ≤ 30 seconds of audio (~960KB)

### Code Example

```python
buffer = SlidingAudioBuffer(sample_rate=16000, max_duration_s=30.0)

# Add audio chunks
for chunk in audio_stream:
    buffer.add_chunk(chunk, current_timestamp_ms)
    # Old data automatically removed if > 30 seconds

# Extract speech segment
segment = buffer.get_segment(start_ms, end_ms)
```

### Key Features

**Automatic Trimming:**
```python
if len(self.buffer) > self.max_bytes:
    bytes_to_remove = len(self.buffer) - self.max_bytes
    del self.buffer[:bytes_to_remove]  # Remove oldest data
    self.buffer_start_ms += ms_removed  # Adjust timestamp
```

**Relative Timestamps:**
```python
def get_segment(self, start_ms, end_ms):
    # Adjust for buffer start
    rel_start_ms = start_ms - self.buffer_start_ms
    rel_end_ms = end_ms - self.buffer_start_ms
    # Extract with bounds checking
```

## Voice Chat Agent Design

For a conversational AI agent that gives feedback:

### Buffer Strategy
- **Window size**: 30 seconds (configurable)
- **Why 30s**: Long enough for typical utterances + context
- **Memory usage**: Fixed at ~960KB (16kHz, mono)

### Conversation Flow

```
User speaks → VAD detects → Capture in buffer
   ↓
Speech ends → Extract segment → Transcribe
   ↓
Send to LLM → Get response → Synthesize TTS
   ↓
Play response → User speaks again
   ↓
Old audio slides out ← New audio slides in
```

### Advantages for Voice Chat

1. **Bounded Memory**: Never exceeds 30 seconds
2. **Recent Context**: Keeps enough for VAD overlap
3. **Turn-Taking**: Buffer persists during agent response
4. **Interrupt Handling**: Can extract partial segments
5. **Long Conversations**: Works for hours without memory issues

### Configuration

**For different use cases:**

```python
# Short interactions (quick Q&A)
buffer = SlidingAudioBuffer(max_duration_s=15.0)

# Normal conversations
buffer = SlidingAudioBuffer(max_duration_s=30.0)

# Long-form discussion
buffer = SlidingAudioBuffer(max_duration_s=60.0)
```

## Comparison

| Feature | AudioBuffer | SlidingAudioBuffer |
|---------|-------------|-------------------|
| Memory Growth | Unbounded | Fixed (30s) |
| 1 hour usage | ~120MB | ~960KB |
| Use Case | Batch processing | Real-time chat |
| Cleanup | Manual clear() | Automatic |
| Suitable for | Testing, recording | Voice agents |

## Implementation in stt_interactive.py

```python
# Old way (unbounded)
audio_buffer = AudioBuffer(sample_rate=16000)
# Grows forever during continuous STT

# New way (sliding window)
audio_buffer = SlidingAudioBuffer(
    sample_rate=16000,
    max_duration_s=30.0  # Keeps only last 30 seconds
)
# Perfect for voice chat agents
```

## Best Practices

### For Voice Chat Agents

1. **Use sliding buffer** for continuous operation
2. **Set window** to 2-3x max expected utterance length
3. **Monitor** buffer start timestamp for debugging
4. **Extract segments** immediately after speech_end
5. **Don't clear** between utterances (maintains context)

### For Batch Processing

1. **Use regular AudioBuffer** for offline transcription
2. **Clear buffer** between separate audio files
3. **Save segments** to disk for later analysis
4. **No memory concerns** for short clips

## Memory Usage

**16kHz mono, 16-bit PCM:**
- 1 second = 32KB
- 10 seconds = 320KB
- 30 seconds = 960KB
- 60 seconds = 1.92MB

**SlidingAudioBuffer(max_duration_s=30.0):**
- Maximum memory: 960KB
- Constant regardless of conversation length
- Suitable for 24/7 voice agents

## Future Enhancements

Possible improvements:
- **Circular buffer** for even more efficiency
- **Compression** for longer windows
- **Multi-channel** support for stereo
- **Disk backing** for very long windows
- **Segmentation** into multiple chunks

---

**TL;DR**: Use `SlidingAudioBuffer` for voice chat agents to prevent unbounded memory growth while maintaining enough context for speech detection and processing.
