#!/usr/bin/env python3
"""
Real-time STT Processor - Continuous speech recognition without temp files
Combines audio streaming, VAD, and direct STT processing for optimal performance
"""

import asyncio
import time
import numpy as np
import threading
import queue
from pathlib import Path
from typing import Optional, Callable, Dict, Any
import yaml

from orchestrator.audio import AudioSource
from orchestrator.vad import EnergyVAD
from orchestrator.streaming_stt_client import StreamingSTTClient

class RealtimeSTTProcessor:
    """Real-time STT processor with VAD and streaming capabilities."""

    def __init__(self, config_file: str = "config.yaml",
                 result_callback: Optional[Callable[[Dict[str, Any]], None]] = None):
        # Load configuration
        with open(config_file, 'r') as f:
            self.config = yaml.safe_load(f)

        # Initialize components with streaming optimizations
        self._init_components()

        # Processing state
        self.running = False
        self.audio_thread = None
        self.processing_thread = None

        # Audio processing queues
        self.audio_buffer = []
        self.vad_queue = queue.Queue()
        self.stt_queue = queue.Queue()

        # Result callback
        self.result_callback = result_callback or self._default_result_callback

        # Performance tracking
        self.stats = {
            'start_time': None,
            'total_segments': 0,
            'total_transcriptions': 0,
            'successful_transcriptions': 0,
            'total_processing_time': 0,
            'total_audio_duration': 0
        }

    def _init_components(self):
        """Initialize audio, VAD, and streaming STT components."""
        try:
            # Audio source with optimized chunk size for real-time
            audio_config = self.config['audio_capture'].copy()
            audio_config.pop('format', None)
            audio_config.pop('record_timeout_s', None)

            # Reduce chunk size for lower latency
            audio_config['chunk_ms'] = 20  # 20ms chunks for better real-time response

            self.audio_source = AudioSource(**audio_config)

            # VAD with optimized parameters for real-time
            self.vad = EnergyVAD(
                threshold=self.config['vad']['energy_threshold'],
                min_silence_ms=self.config['vad']['min_silence_ms'],
                min_speech_ms=self.config['vad']['min_speech_ms'],
                max_speech_ms=self.config['vad']['max_speech_ms'],
                pre_speech_ms=self.config['vad']['pre_speech_ms'],
                post_speech_ms=self.config['vad']['post_speech_ms']
            )

            # Streaming STT client
            self.stt_client = StreamingSTTClient(
                base_url=self.config['stt']['url'],
                enable_console=True,
                enable_logging=True
            )

            print("[OK] Real-time STT processor initialized")

        except Exception as e:
            print(f"[ERROR] Component initialization failed: {e}")
            raise

    def _default_result_callback(self, result: Dict[str, Any]):
        """Default callback for STT results."""
        text = result.get('text', '').strip()
        rtf = result.get('real_time_factor', 0)

        if text:
            print(f"[SPEECH] \"{text}\" (RTF: {rtf:.2f}x)")
        else:
            print(f"[SILENCE] No speech detected (RTF: {rtf:.2f}x)")

    async def _audio_stream_processor(self):
        """Process audio stream with VAD in real-time."""
        print("[INFO] Starting audio stream processing...")

        # Buffer for accumulating audio
        speech_buffer = []
        silence_counter = 0
        in_speech = False

        sample_rate = self.config['audio_capture']['target_sample_rate']
        chunk_duration_ms = self.config['audio_capture']['chunk_ms']
        silence_threshold_chunks = self.config['vad']['min_silence_ms'] // chunk_duration_ms

        try:
            async for audio_chunk in self.audio_source.stream():
                if not self.running:
                    break

                # Convert bytes to numpy array
                audio_array = np.frombuffer(audio_chunk, dtype=np.int16).astype(np.float32) / 32767.0

                # Calculate energy for VAD
                energy = self.vad.calculate_energy(audio_chunk)
                is_speech = energy > self.vad.threshold

                if is_speech:
                    # Speech detected
                    if not in_speech:
                        # Start of speech
                        in_speech = True
                        speech_buffer = []
                        print(f"[VAD] Speech start (energy: {energy:.4f})")

                    speech_buffer.append(audio_array)
                    silence_counter = 0

                else:
                    # Silence detected
                    if in_speech:
                        silence_counter += 1
                        speech_buffer.append(audio_array)  # Include some silence

                        # Check if we have enough silence to end speech
                        if silence_counter >= silence_threshold_chunks:
                            # End of speech - process accumulated audio
                            if len(speech_buffer) > 0:
                                speech_audio = np.concatenate(speech_buffer)

                                # Check minimum speech duration
                                duration_ms = len(speech_audio) * 1000 / sample_rate
                                if duration_ms >= self.vad.min_speech_ms:
                                    # Queue for STT processing
                                    self.stt_queue.put({
                                        'audio': speech_audio,
                                        'sample_rate': sample_rate,
                                        'timestamp': time.time()
                                    })

                                    print(f"[VAD] Speech end ({duration_ms:.0f}ms) -> STT queue")
                                    self.stats['total_segments'] += 1

                            in_speech = False
                            speech_buffer = []
                            silence_counter = 0

                # Prevent buffers from growing too large
                if in_speech and len(speech_buffer) > (self.vad.max_speech_ms * sample_rate // 1000):
                    # Force end speech if too long
                    speech_audio = np.concatenate(speech_buffer)
                    self.stt_queue.put({
                        'audio': speech_audio,
                        'sample_rate': sample_rate,
                        'timestamp': time.time()
                    })

                    print(f"[VAD] Force speech end (max duration) -> STT queue")
                    self.stats['total_segments'] += 1

                    in_speech = False
                    speech_buffer = []
                    silence_counter = 0

        except Exception as e:
            print(f"[ERROR] Audio stream processing failed: {e}")

    async def _stt_processor(self):
        """Process STT queue with streaming client."""
        print("[INFO] Starting STT processing...")

        while self.running:
            try:
                # Get audio from queue (non-blocking with timeout)
                try:
                    audio_item = self.stt_queue.get(timeout=0.1)
                except queue.Empty:
                    continue

                # Process with streaming STT
                self.stats['total_transcriptions'] += 1

                result = await self.stt_client.transcribe_audio_stream(
                    audio_item['audio'],
                    audio_item['sample_rate']
                )

                if result:
                    self.stats['successful_transcriptions'] += 1
                    self.stats['total_processing_time'] += result.get('processing_time', 0)
                    self.stats['total_audio_duration'] += result.get('audio_duration', 0)

                    # Add timestamp from when audio was captured
                    result['capture_timestamp'] = audio_item['timestamp']
                    result['processing_timestamp'] = time.time()
                    result['end_to_end_latency'] = result['processing_timestamp'] - result['capture_timestamp']

                    # Call result callback
                    self.result_callback(result)

                # Mark task as done
                self.stt_queue.task_done()

            except Exception as e:
                print(f"[ERROR] STT processing failed: {e}")

    async def start_continuous_processing(self, duration: Optional[float] = None):
        """Start continuous real-time STT processing."""
        if self.running:
            print("[WARN] Processor already running")
            return

        self.running = True
        self.stats['start_time'] = time.time()

        print("[INFO] Starting continuous real-time STT processing...")
        print("[INFO] Speak into microphone (Ctrl+C to stop)")

        try:
            # Start audio processing and STT processing concurrently
            tasks = [
                asyncio.create_task(self._audio_stream_processor()),
                asyncio.create_task(self._stt_processor())
            ]

            if duration:
                # Run for specified duration
                await asyncio.sleep(duration)
                self.running = False
                print(f"[INFO] Stopping after {duration}s")
            else:
                # Run until interrupted
                await asyncio.gather(*tasks)

        except KeyboardInterrupt:
            print("\n[INFO] Stopping real-time STT processing...")
            self.running = False

        finally:
            # Wait for queues to empty
            if not self.stt_queue.empty():
                print("[INFO] Processing remaining audio...")
                await asyncio.sleep(1.0)

            self._print_session_stats()

    def _print_session_stats(self):
        """Print session statistics."""
        if not self.stats['start_time']:
            return

        elapsed = time.time() - self.stats['start_time']

        print("\n=== Real-time STT Session Stats ===")
        print(f"Duration: {elapsed:.1f}s")
        print(f"Audio segments: {self.stats['total_segments']}")
        print(f"STT requests: {self.stats['total_transcriptions']}")
        print(f"Successful: {self.stats['successful_transcriptions']}")

        if self.stats['total_transcriptions'] > 0:
            success_rate = (self.stats['successful_transcriptions'] / self.stats['total_transcriptions']) * 100
            print(f"Success rate: {success_rate:.1f}%")

        if self.stats['total_audio_duration'] > 0:
            avg_rtf = self.stats['total_processing_time'] / self.stats['total_audio_duration']
            print(f"Average RTF: {avg_rtf:.2f}x")

        if self.stats['total_segments'] > 0:
            segments_per_minute = (self.stats['total_segments'] / elapsed) * 60
            print(f"Segments/minute: {segments_per_minute:.1f}")

    def stop(self):
        """Stop processing."""
        self.running = False

async def main():
    """Example usage of real-time STT processor."""
    print("=== Real-time STT Processor Test ===")

    # Custom result callback
    def result_handler(result):
        text = result.get('text', '').strip()
        latency = result.get('end_to_end_latency', 0) * 1000  # Convert to ms
        rtf = result.get('real_time_factor', 0)

        if text:
            print(f"[{time.strftime('%H:%M:%S')}] \"{text}\" (latency: {latency:.0f}ms, RTF: {rtf:.2f}x)")

    # Create processor
    processor = RealtimeSTTProcessor(result_callback=result_handler)

    # Check STT server health
    if not await processor.stt_client.health_check():
        print("[ERROR] STT server not available!")
        print("Start with: scripts\\start-stt-from-config.ps1")
        return

    # Start processing
    try:
        await processor.start_continuous_processing(duration=30)  # 30 second test
    except KeyboardInterrupt:
        processor.stop()

if __name__ == "__main__":
    asyncio.run(main())