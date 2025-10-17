from typing import AsyncIterator, Optional
import asyncio
import sounddevice as sd
import numpy as np
import threading
import queue
import time
import wave
import os
from pathlib import Path
from scipy import signal

class AudioSource:
    """Real-time microphone capture using sounddevice.
    Handles sample rate conversion from device native rate to target rate.
    """
    def __init__(self, device_sample_rate: int = 48000, target_sample_rate: int = 16000,
                 chunk_ms: int = 30, channels: int = 1, device_index: Optional[int] = None,
                 buffer_frames: int = 1024, output_dir: str = "recordings"):
        self.device_sample_rate = device_sample_rate
        self.target_sample_rate = target_sample_rate
        self.chunk_ms = chunk_ms
        self.channels = channels
        self.device_index = device_index
        self.buffer_frames = buffer_frames
        self.output_dir = Path(output_dir)

        # Calculate frames per chunk for device sample rate
        self.device_chunk_frames = int(device_sample_rate * chunk_ms / 1000)
        self.target_chunk_frames = int(target_sample_rate * chunk_ms / 1000)

        # Resampling ratio
        self.resample_ratio = target_sample_rate / device_sample_rate

        # Internal state
        self._audio_queue = queue.Queue()
        self._recording = False
        self._stream = None

        # Ensure output directory exists
        self.output_dir.mkdir(exist_ok=True)

        print(f"Audio setup: {device_sample_rate}Hz -> {target_sample_rate}Hz (ratio: {self.resample_ratio:.3f})")

    def _audio_callback(self, indata, frames, time, status):
        """Callback for sounddevice stream."""
        if status:
            print(f"Audio callback status: {status}")

        # Extract mono channel (if multi-channel)
        if indata.ndim > 1:
            audio_data = indata[:, 0]
        else:
            audio_data = indata

        # Resample from device rate to target rate
        if self.device_sample_rate != self.target_sample_rate:
            # Use scipy.signal.resample for high-quality resampling
            target_length = int(len(audio_data) * self.resample_ratio)
            resampled = signal.resample(audio_data, target_length)
        else:
            resampled = audio_data

        # Convert float32 to int16 and put in queue
        audio_int16 = (resampled * 32767).astype(np.int16)
        self._audio_queue.put(audio_int16.tobytes())

    async def stream(self) -> AsyncIterator[bytes]:
        """Stream audio chunks from microphone."""
        self._recording = True

        try:
            # Start audio stream using device sample rate
            self._stream = sd.InputStream(
                samplerate=self.device_sample_rate,
                channels=self.channels,
                device=self.device_index,
                blocksize=self.device_chunk_frames,
                callback=self._audio_callback,
                dtype=np.float32
            )

            self._stream.start()
            print(f"Started audio capture: {self.device_sample_rate}Hz -> {self.target_sample_rate}Hz, {self.chunk_ms}ms chunks")

            while self._recording:
                try:
                    # Get audio data with timeout
                    audio_chunk = self._audio_queue.get(timeout=0.1)
                    yield audio_chunk
                except queue.Empty:
                    # Allow other coroutines to run
                    await asyncio.sleep(0.001)
                    continue

        finally:
            self._recording = False
            if self._stream:
                self._stream.stop()
                self._stream.close()
                self._stream = None

    def stop_recording(self):
        """Stop the audio recording."""
        self._recording = False

    async def record_to_file(self, filename: str, duration_s: float) -> str:
        """Record audio to a WAV file for the specified duration."""
        filepath = self.output_dir / filename

        frames = []
        start_time = time.time()

        async for chunk in self.stream():
            frames.append(chunk)

            # Check if we've recorded long enough
            if time.time() - start_time >= duration_s:
                break

        # Save to WAV file using target sample rate
        with wave.open(str(filepath), 'wb') as wav_file:
            wav_file.setnchannels(self.channels)
            wav_file.setsampwidth(2)  # 16-bit = 2 bytes
            wav_file.setframerate(self.target_sample_rate)
            wav_file.writeframes(b''.join(frames))

        print(f"Saved {duration_s}s audio to {filepath}")
        return str(filepath)

class AudioBuffer:
    """Buffer to collect audio chunks and manage speech segments."""
    def __init__(self, sample_rate: int = 16000):
        self.sample_rate = sample_rate
        self.buffer = bytearray()
        self.timestamps = []

    def add_chunk(self, chunk: bytes, timestamp: float):
        """Add an audio chunk with its timestamp."""
        self.buffer.extend(chunk)
        self.timestamps.append(timestamp)

    def get_segment(self, start_ms: int, end_ms: int) -> bytes:
        """Extract a segment from the buffer based on millisecond timestamps."""
        start_bytes = int(start_ms * self.sample_rate * 2 / 1000)  # 2 bytes per sample
        end_bytes = int(end_ms * self.sample_rate * 2 / 1000)

        return bytes(self.buffer[start_bytes:end_bytes])

    def clear(self):
        """Clear the buffer."""
        self.buffer.clear()
        self.timestamps.clear()

    def save_to_file(self, filepath: str, channels: int = 1):
        """Save current buffer to WAV file."""
        with wave.open(filepath, 'wb') as wav_file:
            wav_file.setnchannels(channels)
            wav_file.setsampwidth(2)  # 16-bit
            wav_file.setframerate(self.sample_rate)
            wav_file.writeframes(self.buffer)
