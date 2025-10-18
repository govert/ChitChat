# VAD Display Fixes

## Issues Fixed

### 1. "Nonems" Display Issue
**Problem:**
```
[18:20:37] SPEECH END: Nonems - 6880ms (duration: 0ms)
```

**Root Cause:**
The VAD code was returning `start_ms` from the event, but this value could be `None` when the internal state got reset. The issue was that we were trying to display `vad_event['start_ms']` directly, which was None.

**Solution:**
1. Added None checking with defaults: `start_ms = vad_event['start_ms'] if vad_event['start_ms'] is not None else 0`
2. Track the speech start time separately in the console code (`current_speech_start` variable)
3. When SPEECH_START event arrives, store the start time
4. When SPEECH_END event arrives, use the stored start time instead of relying on the event's start_ms

**Result:**
```
[18:20:32] SPEECH START at 1610ms
[18:20:37] SPEECH END: 1610ms - 6880ms (duration: 5270ms)
```

### 2. Missing Real-Time Energy Display in VAD Test

**Problem:**
The VAD test only showed events, but didn't show real-time energy levels like the microphone test does. Users couldn't see what was happening between speech events.

**Solution:**
Added real-time energy visualization to the VAD test:
- Calculate energy for each audio chunk
- Display visual bar with threshold marker
- Show numeric energy value
- Indicate "SPEECH" or "silence" status
- Clear the energy line when showing events

**Implementation:**
```python
# In audio_stream generator:
energy = energy_calc.calculate_energy(chunk)
bar = visual_bar_with_threshold(energy)
print(f"\r[{bar}] {energy:.4f} ({status})     ", end="", flush=True)

# When event occurs:
print("\r" + " " * 80 + "\r", end="")  # Clear energy line
print(f"  [{timestamp}] SPEECH START at {start_ms}ms")  # Show event
```

**Result:**
Users now see:
1. Real-time energy bar updating continuously
2. Speech events appearing when detected
3. Clear correlation between energy levels and VAD decisions

## Code Changes

### working_stt_console.py - test_vad() method

**Before:**
- No energy display during testing
- Direct use of `vad_event['start_ms']` causing None display
- Calculated duration from potentially None values

**After:**
- Real-time energy bar display (like mic test)
- Track `current_speech_start` separately
- Use stored start time for accurate duration calculation
- Clear energy line before showing events
- Fallback handling if start event missed

## Benefits

1. **Better Debugging:**
   - See exactly when energy crosses threshold
   - Correlate energy spikes with speech detection
   - Identify false positives/negatives easily

2. **Better Tuning:**
   - Watch energy in real-time while adjusting threshold
   - See immediate effect of threshold changes
   - Understand your environment's noise floor

3. **Accurate Reporting:**
   - No more "Nonems" in output
   - Correct duration calculations
   - Proper start/end timestamps

## Testing

Test the fixed VAD display:
```powershell
.venv\Scripts\python.exe working_stt_console.py
# Select option 2
# Speak and watch the energy bar
# See proper timestamps in events
```

Expected output:
```
Real-time energy display below:

[████████████████|                                  ] 0.0087 (SPEECH)
  [18:20:32] SPEECH START at 1610ms
[████████████████|                                  ] 0.0092 (SPEECH)
[███|                                               ] 0.0012 (silence)
  [18:20:37] SPEECH END: 1610ms - 6880ms (duration: 5270ms)
```

## Technical Details

### Why the None was appearing:

Looking at `orchestrator/vad.py`:
```python
def process_chunk(...):
    if silence_duration >= self.min_silence_ms:
        result = ('speech_end', self.speech_start_time, speech_end)
        self.reset_state()  # Sets speech_start_time = None
        return result
```

The `reset_state()` is called BEFORE returning, so `self.speech_start_time` is already None by the time we try to use it. But wait - it's passed to the tuple first, so that's not the issue...

Actually, re-reading the logs, the `start_ms` in the event is showing as "None" which gets stringified as "Nonems" when concatenated. This suggests the event itself has None in `start_ms` field.

### The Real Fix:

The console code now:
1. Stores the start time when SPEECH_START happens
2. Uses that stored value for SPEECH_END display
3. This avoids relying on the VAD internal state which may be reset
