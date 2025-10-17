import httpx
from typing import AsyncIterator, Union
import asyncio
import time
import json
import os

class STTClient:
    def __init__(self, base_url: str, timeout: int = 30):
        self.base_url = base_url.rstrip('/')
        self.timeout = timeout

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
        """Transcribe a WAV file using the STT server."""
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                with open(audio_file_path, 'rb') as f:
                    audio_data = f.read()

                result = await self.transcribe_audio(audio_data, client)
                return result

        except Exception as e:
            print(f"STT file transcription error: {e}")
            return f"Error: {e}"

    async def transcribe_audio(self, audio_data: bytes, client: httpx.AsyncClient) -> str:
        """Send audio data to STT server and get transcription."""
        try:
            # Try to send to faster-whisper server
            files = {"audio": ("audio.wav", audio_data, "audio/wav")}
            response = await client.post(f"{self.base_url}/transcribe", files=files)

            if response.status_code == 200:
                result = response.json()
                # Handle different response formats
                if isinstance(result, dict):
                    return result.get('text', result.get('transcription', str(result)))
                else:
                    return str(result)
            else:
                print(f"STT server error: {response.status_code} - {response.text}")
                return f"STT server error: {response.status_code}"

        except httpx.ConnectError:
            print(f"Cannot connect to STT server at {self.base_url}")
            return "STT server not available"
        except Exception as e:
            print(f"STT transcription error: {e}")
            return f"STT error: {e}"

    async def health_check(self) -> bool:
        """Check if STT server is healthy."""
        try:
            async with httpx.AsyncClient(timeout=5) as client:
                response = await client.get(f"{self.base_url}/health")
                return response.status_code == 200
        except:
            return False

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
