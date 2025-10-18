"""
Streaming STT Client - Real-time speech-to-text without intermediate files
Handles audio streams directly to faster-whisper server with chunked processing
for minimal latency.
"""

import httpx
import asyncio
import numpy as np
import time
import json
import io
import wave
from typing import AsyncIterator, Optional, Dict, Any
from datetime import datetime
from pathlib import Path
from dataclasses import dataclass


@dataclass
class StreamingResult:
    """Result from real-time streaming transcription."""
    text: str
    confidence: Optional[float]
    is_partial: bool
    latency_ms: float
    chunk_duration_ms: float
    timestamp: float

class StreamingSTTClient:
    """Real-time STT client that processes audio streams without temp files."""

    def __init__(
        self,
        base_url: str,
        timeout: int = 30,
        enable_console: bool = True,
        enable_logging: bool = True,
        log_dir: str = "stt_logs",
        # Chunked streaming parameters
        chunk_duration_s: float = 1.0,
        overlap_s: float = 0.3,
        min_confidence: float = 0.0,
        max_concurrent: int = 3,
        sample_rate: int = 16000
    ):
        self.base_url = base_url.rstrip('/')
        self.timeout = timeout
        self.enable_console = enable_console
        self.enable_logging = enable_logging
        self.log_dir = Path(log_dir)

        # Chunked streaming parameters
        self.chunk_duration_s = chunk_duration_s
        self.overlap_s = overlap_s
        self.min_confidence = min_confidence
        self.max_concurrent = max_concurrent
        self.sample_rate = sample_rate

        # Calculate chunk sizes in samples
        self.chunk_samples = int(chunk_duration_s * sample_rate)
        self.overlap_samples = int(overlap_s * sample_rate)
        self.stride_samples = self.chunk_samples - self.overlap_samples

        # Semaphore for controlling concurrent requests
        self.semaphore = asyncio.Semaphore(max_concurrent)

        # Performance tracking
        self.transcription_count = 0
        self.total_processing_time = 0.0
        self.session_start = time.time()
        self.total_chunks = 0
        self.total_latency_ms = 0.0

        # Ensure log directory exists
        if self.enable_logging:
            self.log_dir.mkdir(exist_ok=True)

    def _print_console(self, message: str, level: str = "INFO"):
        """Print timestamped message to console if enabled."""
        if self.enable_console:
            timestamp = datetime.now().strftime("%H:%M:%S.%f")[:-3]
            color_codes = {
                "INFO": "\033[96m",    # Cyan
                "SUCCESS": "\033[92m", # Green
                "ERROR": "\033[91m",   # Red
                "WARN": "\033[93m",    # Yellow
                "RESET": "\033[0m"
            }
            color = color_codes.get(level, color_codes["INFO"])
            reset = color_codes["RESET"]
            print(f"{color}[STREAM {timestamp}]{reset} {message}")

    def _create_wav_buffer(self, audio_data: np.ndarray, sample_rate: int = 16000) -> bytes:
        """Create WAV format bytes from audio data without writing to disk."""
        if audio_data.dtype != np.int16:
            # Convert float32 to int16 if needed
            audio_data = (audio_data * 32767).astype(np.int16)

        # Create WAV buffer in memory
        buffer = io.BytesIO()
        with wave.open(buffer, 'wb') as wav_file:
            wav_file.setnchannels(1)  # Mono
            wav_file.setsampwidth(2)  # 16-bit
            wav_file.setframerate(sample_rate)
            wav_file.writeframes(audio_data.tobytes())

        buffer.seek(0)
        return buffer.getvalue()

    async def transcribe_audio_stream(self, audio_data: np.ndarray,
                                    sample_rate: int = 16000,
                                    language: Optional[str] = None) -> Optional[Dict[str, Any]]:
        """Transcribe audio data directly without creating temp files."""
        start_time = time.time()

        try:
            # Create WAV buffer in memory
            wav_data = self._create_wav_buffer(audio_data, sample_rate)
            audio_duration = len(audio_data) / sample_rate

            self._print_console(f"Transcribing {audio_duration:.1f}s audio stream ({len(wav_data)} bytes)")

            # Prepare multipart form data
            files = {
                'audio': ('stream.wav', wav_data, 'audio/wav')
            }

            # Add language parameter if specified
            data = {}
            if language:
                data['language'] = language

            # Send to STT server
            transcribe_start = time.time()
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(
                    f"{self.base_url}/transcribe",
                    files=files,
                    data=data
                )

            if response.status_code == 200:
                result = response.json()
                processing_time = time.time() - transcribe_start
                total_time = time.time() - start_time

                # Update stats
                self.transcription_count += 1
                self.total_processing_time += processing_time

                # Add timing information
                result['processing_time'] = processing_time
                result['total_time'] = total_time
                result['audio_duration'] = audio_duration
                result['real_time_factor'] = processing_time / audio_duration if audio_duration > 0 else 0

                # Console output
                text = result.get('text', '').strip()
                rtf = result['real_time_factor']

                if text:
                    self._print_console(f"Result: \"{text}\" (RTF: {rtf:.2f}x)", "SUCCESS")
                else:
                    self._print_console(f"No speech detected (RTF: {rtf:.2f}x)", "WARN")

                # Log to file
                if self.enable_logging:
                    self._log_transcription(result, audio_duration)

                return result

            else:
                self._print_console(f"STT server error: {response.status_code}", "ERROR")
                return None

        except Exception as e:
            processing_time = time.time() - start_time
            self._print_console(f"Transcription failed: {str(e)} ({processing_time:.2f}s)", "ERROR")
            return None

    def _log_transcription(self, result: Dict[str, Any], audio_duration: float):
        """Log transcription result to file."""
        timestamp = datetime.now()
        log_filename = f"streaming_stt_{timestamp.strftime('%Y%m%d_%H%M%S')}.jsonl"
        log_path = self.log_dir / log_filename

        log_entry = {
            'timestamp': timestamp.isoformat(),
            'text': result.get('text', ''),
            'language': result.get('language', 'unknown'),
            'confidence': result.get('language_probability', 0),
            'audio_duration': audio_duration,
            'processing_time': result.get('processing_time', 0),
            'real_time_factor': result.get('real_time_factor', 0),
            'model_info': result.get('model_info', {})
        }

        try:
            with open(log_path, 'a', encoding='utf-8') as f:
                f.write(json.dumps(log_entry, ensure_ascii=False) + '\n')
        except Exception as e:
            self._print_console(f"Logging failed: {e}", "ERROR")

    async def health_check(self) -> bool:
        """Check if STT server is healthy."""
        try:
            async with httpx.AsyncClient(timeout=5) as client:
                response = await client.get(f"{self.base_url}/health")
                return response.status_code == 200
        except:
            return False

    def get_session_stats(self) -> Dict[str, Any]:
        """Get session statistics."""
        elapsed = time.time() - self.session_start
        avg_processing = (self.total_processing_time / max(1, self.transcription_count))
        rate_per_minute = (self.transcription_count / max(0.016, elapsed / 60))  # Avoid div by zero

        return {
            'session_duration': elapsed,
            'transcription_count': self.transcription_count,
            'total_processing_time': self.total_processing_time,
            'average_processing_time': avg_processing,
            'transcriptions_per_minute': rate_per_minute
        }

    async def transcribe_chunk(
        self,
        audio_chunk_bytes: bytes,
        chunk_id: int,
        context: Optional[str] = None
    ) -> Optional[StreamingResult]:
        """
        Transcribe a single audio chunk with minimal latency.

        Args:
            audio_chunk_bytes: Raw PCM audio bytes (int16)
            chunk_id: Chunk identifier for tracking
            context: Previous transcription text for continuity

        Returns:
            StreamingResult or None if transcription failed
        """
        async with self.semaphore:  # Limit concurrent requests
            start_time = time.time()

            try:
                # Convert raw PCM bytes to WAV format
                # Assume int16 PCM format
                audio_array = np.frombuffer(audio_chunk_bytes, dtype=np.int16)
                wav_bytes = self._create_wav_buffer(audio_array, self.sample_rate)

                # Calculate chunk duration
                chunk_duration_ms = (len(audio_array) / self.sample_rate) * 1000

                # Send to STT server
                async with httpx.AsyncClient(timeout=self.timeout) as client:
                    files = {
                        "audio": (f"chunk_{chunk_id}.wav", wav_bytes, "audio/wav")
                    }

                    # Add context if available (helps accuracy at chunk boundaries)
                    data = {}
                    if context:
                        data["initial_prompt"] = context[-200:]  # Last 200 chars

                    response = await client.post(
                        f"{self.base_url}/transcribe",
                        files=files,
                        data=data if data else None
                    )

                    if response.status_code == 200:
                        result = response.json()
                        text = result.get('text', '').strip()
                        confidence = result.get('language_probability')

                        # Calculate latency
                        latency_ms = (time.time() - start_time) * 1000

                        # Update stats
                        self.total_chunks += 1
                        self.total_latency_ms += latency_ms

                        # Filter by confidence if needed
                        if confidence is not None and confidence < self.min_confidence:
                            return None

                        return StreamingResult(
                            text=text,
                            confidence=confidence,
                            is_partial=True,
                            latency_ms=latency_ms,
                            chunk_duration_ms=chunk_duration_ms,
                            timestamp=time.time()
                        )
                    else:
                        return None

            except asyncio.TimeoutError:
                return None
            except Exception as e:
                if self.enable_console:
                    self._print_console(f"Chunk {chunk_id} error: {e}", "ERROR")
                return None

    def get_streaming_stats(self) -> Dict[str, Any]:
        """Get streaming-specific statistics."""
        elapsed = time.time() - self.session_start
        avg_latency = self.total_latency_ms / self.total_chunks if self.total_chunks > 0 else 0
        rtf = (avg_latency / 1000) / self.chunk_duration_s if self.chunk_duration_s > 0 else 0

        return {
            "total_chunks": self.total_chunks,
            "average_latency_ms": avg_latency,
            "chunks_per_second": self.total_chunks / elapsed if elapsed > 0 else 0,
            "session_duration_s": elapsed,
            "real_time_factor": rtf,
            "chunk_duration_s": self.chunk_duration_s,
            "overlap_s": self.overlap_s
        }

    def print_session_summary(self):
        """Print session statistics summary."""
        stats = self.get_session_stats()

        self._print_console("=== Session Summary ===")
        self._print_console(f"Duration: {stats['session_duration']:.0f}s")
        self._print_console(f"Transcriptions: {stats['transcription_count']}")
        self._print_console(f"Avg processing: {stats['average_processing_time']:.2f}s")
        self._print_console(f"Rate: {stats['transcriptions_per_minute']:.1f}/min")

        # Add streaming stats if available
        if self.total_chunks > 0:
            stream_stats = self.get_streaming_stats()
            self._print_console(f"Chunks processed: {stream_stats['total_chunks']}")
            self._print_console(f"Avg chunk latency: {stream_stats['average_latency_ms']:.0f}ms")
            self._print_console(f"Real-time factor: {stream_stats['real_time_factor']:.2f}x")