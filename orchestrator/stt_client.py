import httpx
from typing import AsyncIterator, Union, Optional
import asyncio
import time
import json
import os
from datetime import datetime
from pathlib import Path

class STTClient:
    def __init__(self, base_url: str, timeout: int = 30, enable_console: bool = True,
                 enable_logging: bool = True, log_dir: str = "stt_logs"):
        self.base_url = base_url.rstrip('/')
        self.timeout = timeout
        self.enable_console = enable_console
        self.enable_logging = enable_logging
        self.log_dir = Path(log_dir)

        # Ensure log directory exists
        if self.enable_logging:
            self.log_dir.mkdir(exist_ok=True)

        # Stats tracking
        self.transcription_count = 0
        self.total_processing_time = 0.0
        self.session_start = time.time()

    def _print_console(self, message: str, level: str = "INFO"):
        """Print message to console with timestamp if enabled."""
        if self.enable_console:
            timestamp = datetime.now().strftime("%H:%M:%S.%f")[:-3]  # Include milliseconds
            color_codes = {
                "INFO": "\033[96m",    # Cyan
                "SUCCESS": "\033[92m", # Green
                "ERROR": "\033[91m",   # Red
                "WARN": "\033[93m",    # Yellow
                "RESET": "\033[0m"     # Reset
            }
            color = color_codes.get(level, color_codes["INFO"])
            reset = color_codes["RESET"]
            print(f"{color}[STT {timestamp}]{reset} {message}")

    def _log_to_file(self, audio_file: str, transcription: str, processing_time: float,
                     confidence: Optional[float] = None, metadata: Optional[dict] = None):
        """Log transcription result to timestamped file."""
        if not self.enable_logging:
            return None

        timestamp = datetime.now()
        log_filename = f"stt_session_{timestamp.strftime('%Y%m%d_%H%M%S')}.jsonl"
        log_path = self.log_dir / log_filename

        log_entry = {
            "timestamp": timestamp.isoformat(),
            "session_time": time.time() - self.session_start,
            "transcription_id": self.transcription_count,
            "audio_file": audio_file,
            "transcription": transcription,
            "processing_time_s": processing_time,
            "confidence": confidence,
            "metadata": metadata or {}
        }

        # Append to JSONL file (one JSON object per line)
        with open(log_path, 'a', encoding='utf-8') as f:
            f.write(json.dumps(log_entry) + '\n')

        return str(log_path)

    def _update_stats(self, processing_time: float):
        """Update session statistics."""
        self.transcription_count += 1
        self.total_processing_time += processing_time

    def get_session_stats(self) -> dict:
        """Get current session statistics."""
        session_duration = time.time() - self.session_start
        avg_processing_time = (self.total_processing_time / self.transcription_count
                              if self.transcription_count > 0 else 0)

        return {
            "session_duration_s": session_duration,
            "transcription_count": self.transcription_count,
            "total_processing_time_s": self.total_processing_time,
            "average_processing_time_s": avg_processing_time,
            "transcriptions_per_minute": (self.transcription_count / session_duration * 60
                                        if session_duration > 0 else 0)
        }

    async def transcribe_stream(self, pcm_iter: AsyncIterator[bytes]):
        """Stream audio chunks to STT server and yield partial/final results."""
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                # For now, collect chunks and send as batch
                # TODO: Implement true streaming when STT server supports it
                chunks = []
                async for chunk in pcm_iter:
                    chunks.append(chunk)

                if chunks:
                    audio_data = b''.join(chunks)
                    result = await self.transcribe_audio(audio_data, client)
                    yield {"type": "final", "text": result, "timestamp": time.time()}
                else:
                    yield {"type": "final", "text": "", "timestamp": time.time()}

        except Exception as e:
            print(f"STT streaming error: {e}")
            yield {"type": "error", "text": f"STT error: {e}", "timestamp": time.time()}

    async def transcribe_file(self, audio_file_path: str) -> str:
        """Transcribe a WAV file using the STT server with console output and logging."""
        start_time = time.time()
        audio_file_name = Path(audio_file_path).name

        self._print_console(f"* Transcribing: {audio_file_name}")

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                with open(audio_file_path, 'rb') as f:
                    audio_data = f.read()

                # Show file size info
                file_size_mb = len(audio_data) / (1024 * 1024)
                self._print_console(f"* File size: {file_size_mb:.2f} MB")

                result = await self.transcribe_audio(audio_data, client, audio_file_name)

                # Calculate processing time
                processing_time = time.time() - start_time
                self._update_stats(processing_time)

                # Console output with styling
                if result.startswith("Error"):
                    self._print_console(f"* Transcription failed: {result}", "ERROR")
                else:
                    self._print_console(f"* Transcription complete ({processing_time:.2f}s)", "SUCCESS")
                    self._print_console(f"* Result: \"{result}\"", "SUCCESS")

                # Log to file
                log_path = self._log_to_file(
                    audio_file=audio_file_name,
                    transcription=result,
                    processing_time=processing_time,
                    metadata={
                        "file_size_bytes": len(audio_data),
                        "file_path": audio_file_path
                    }
                )

                if log_path:
                    self._print_console(f"* Logged to: {Path(log_path).name}")

                return result

        except Exception as e:
            processing_time = time.time() - start_time
            error_msg = f"Error: {e}"
            self._print_console(f"* Transcription error: {e}", "ERROR")

            # Log error too
            self._log_to_file(
                audio_file=audio_file_name,
                transcription=error_msg,
                processing_time=processing_time,
                metadata={"error": str(e), "file_path": audio_file_path}
            )

            return error_msg

    async def transcribe_audio(self, audio_data: bytes, client: httpx.AsyncClient,
                             filename: str = "audio.wav") -> str:
        """Send audio data to STT server and get transcription."""
        try:
            # Try to send to faster-whisper server
            files = {"audio": (filename, audio_data, "audio/wav")}
            response = await client.post(f"{self.base_url}/transcribe", files=files)

            if response.status_code == 200:
                result = response.json()
                # Handle different response formats
                if isinstance(result, dict):
                    return result.get('text', result.get('transcription', str(result)))
                else:
                    return str(result)
            else:
                error_msg = f"STT server error: {response.status_code}"
                self._print_console(f"Server error: {response.status_code} - {response.text}", "ERROR")
                return error_msg

        except httpx.ConnectError:
            error_msg = "STT server not available"
            self._print_console(f"Cannot connect to STT server at {self.base_url}", "ERROR")
            return error_msg
        except Exception as e:
            error_msg = f"STT error: {e}"
            self._print_console(f"STT transcription error: {e}", "ERROR")
            return error_msg

    async def health_check(self) -> bool:
        """Check if STT server is healthy."""
        self._print_console(f"* Checking STT server health at {self.base_url}")
        try:
            async with httpx.AsyncClient(timeout=5) as client:
                response = await client.get(f"{self.base_url}/health")
                is_healthy = response.status_code == 200

                if is_healthy:
                    self._print_console("* STT server is healthy", "SUCCESS")
                else:
                    self._print_console(f"* STT server unhealthy: {response.status_code}", "ERROR")

                return is_healthy
        except Exception as e:
            self._print_console(f"* STT server unreachable: {e}", "ERROR")
            return False

    def print_session_stats(self):
        """Print current session statistics to console."""
        stats = self.get_session_stats()
        self._print_console("* Session Statistics:", "INFO")
        self._print_console(f"   Duration: {stats['session_duration_s']:.1f}s")
        self._print_console(f"   Transcriptions: {stats['transcription_count']}")
        self._print_console(f"   Avg processing: {stats['average_processing_time_s']:.2f}s")
        self._print_console(f"   Rate: {stats['transcriptions_per_minute']:.1f}/min")

class STTLogger:
    """Helper class to log STT results to files."""

    def __init__(self, output_dir: str = "stt_logs"):
        self.output_dir = output_dir
        os.makedirs(output_dir, exist_ok=True)

    def log_result(self, audio_file: str, transcription: str, timestamp: float = None):
        """Log STT result to a text file."""
        if timestamp is None:
            timestamp = time.time()

        log_filename = f"stt_log_{int(timestamp)}.txt"
        log_path = os.path.join(self.output_dir, log_filename)

        with open(log_path, 'w', encoding='utf-8') as f:
            f.write(f"Timestamp: {timestamp}\n")
            f.write(f"Audio file: {audio_file}\n")
            f.write(f"Transcription: {transcription}\n")

        print(f"STT result logged to {log_path}")
        return log_path
