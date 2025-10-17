from typing import Iterable, List, Tuple, Optional
import numpy as np
import time

class EnergyVAD:
    """Energy-based Voice Activity Detection with configurable parameters."""

    def __init__(self, threshold: float = 0.01, min_silence_ms: int = 300,
                 min_speech_ms: int = 100, max_speech_ms: int = 5000,
                 pre_speech_ms: int = 250, post_speech_ms: int = 250):
        self.threshold = threshold
        self.min_silence_ms = min_silence_ms
        self.min_speech_ms = min_speech_ms
        self.max_speech_ms = max_speech_ms
        self.pre_speech_ms = pre_speech_ms
        self.post_speech_ms = post_speech_ms

        # Internal state for real-time processing
        self.reset_state()

    def reset_state(self):
        """Reset internal state for new processing session."""
        self.is_speaking = False
        self.speech_start_time = None
        self.last_speech_time = None
        self.silence_start_time = None

    def calculate_energy(self, audio_chunk: bytes) -> float:
        """Calculate RMS energy of audio chunk."""
        if len(audio_chunk) == 0:
            return 0.0

        # Convert bytes to numpy array (assuming 16-bit PCM)
        audio_data = np.frombuffer(audio_chunk, dtype=np.int16)

        # Calculate RMS energy
        if len(audio_data) > 0:
            rms = np.sqrt(np.mean(audio_data.astype(np.float32) ** 2))
            # Normalize to 0-1 range (assuming 16-bit max value)
            return rms / 32768.0
        return 0.0

    def process_chunk(self, audio_chunk: bytes, timestamp_ms: int) -> Optional[Tuple[str, int, int]]:
        """
        Process a single audio chunk and return speech events.
        Returns: None or ('speech_start', start_ms, end_ms) or ('speech_end', start_ms, end_ms)
        """
        energy = self.calculate_energy(audio_chunk)

        if energy > self.threshold:
            # Speech detected
            if not self.is_speaking:
                # Speech started
                self.is_speaking = True
                self.speech_start_time = max(0, timestamp_ms - self.pre_speech_ms)
                self.silence_start_time = None
                return ('speech_start', self.speech_start_time, timestamp_ms)

            # Continue speech
            self.last_speech_time = timestamp_ms
            self.silence_start_time = None

            # Check for max speech duration
            if (timestamp_ms - self.speech_start_time) > self.max_speech_ms:
                # Force end speech due to max duration
                speech_end = timestamp_ms + self.post_speech_ms
                self.reset_state()
                return ('speech_end', self.speech_start_time, speech_end)

        else:
            # Silence detected
            if self.is_speaking:
                if self.silence_start_time is None:
                    self.silence_start_time = timestamp_ms

                # Check if silence duration exceeds threshold
                silence_duration = timestamp_ms - self.silence_start_time
                if silence_duration >= self.min_silence_ms:
                    # Speech ended
                    last_time = self.last_speech_time or timestamp_ms
                    speech_duration = last_time - self.speech_start_time
                    speech_end = last_time + self.post_speech_ms

                    # Only return speech if it meets minimum duration
                    if speech_duration >= self.min_speech_ms:
                        result = ('speech_end', self.speech_start_time, speech_end)
                        self.reset_state()
                        return result
                    else:
                        # Speech too short, discard
                        self.reset_state()

        return None

    def segment(self, pcm_frames: Iterable[bytes], ms_per_frame: int) -> List[Tuple[int, int]]:
        """Process multiple frames and return list of (start_ms, end_ms) speech segments."""
        segments = []
        self.reset_state()

        for i, frame in enumerate(pcm_frames):
            timestamp_ms = i * ms_per_frame
            event = self.process_chunk(frame, timestamp_ms)

            if event and event[0] == 'speech_end':
                segments.append((event[1], event[2]))

        # Handle case where speech is ongoing at end
        if self.is_speaking and self.speech_start_time is not None:
            final_time = timestamp_ms + ms_per_frame + self.post_speech_ms
            speech_duration = timestamp_ms - self.speech_start_time
            if speech_duration >= self.min_speech_ms:
                segments.append((self.speech_start_time, final_time))

        return segments

class StreamingVAD:
    """Wrapper for real-time VAD processing with configurable parameters."""

    def __init__(self, sample_rate: int = 16000, chunk_ms: int = 30, **vad_params):
        self.sample_rate = sample_rate
        self.chunk_ms = chunk_ms
        self.vad = EnergyVAD(**vad_params)
        self.start_time = time.time()

    async def process_stream(self, audio_stream):
        """Process audio stream and yield speech segments with timestamps."""
        chunk_count = 0

        async for chunk in audio_stream:
            timestamp_ms = chunk_count * self.chunk_ms
            event = self.vad.process_chunk(chunk, timestamp_ms)

            if event:
                yield {
                    'type': event[0],
                    'start_ms': event[1],
                    'end_ms': event[2],
                    'timestamp': time.time() - self.start_time
                }

            chunk_count += 1
