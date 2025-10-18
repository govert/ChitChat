#!/usr/bin/env python3
"""
Continuous STT Processor - Long-form speech recognition with intelligent chunking
Handles continuous audio streams with context preservation and overlapping windows
"""

import asyncio
import time
import numpy as np
import threading
import queue
from pathlib import Path
from typing import Optional, Callable, Dict, Any, List
import yaml
from collections import deque

from orchestrator.audio import AudioSource
from orchestrator.vad import EnergyVAD
from orchestrator.streaming_stt_client import StreamingSTTClient

class ContinuousSTTProcessor:
    """Continuous STT processor with intelligent chunking and context preservation."""

    def __init__(self, config_file: str = "config.yaml",
                 result_callback: Optional[Callable[[Dict[str, Any]], None]] = None,
                 chunk_duration: float = 10.0,
                 overlap_duration: float = 2.0,
                 max_silence_gap: float = 3.0):

        # Load configuration
        with open(config_file, 'r') as f:
            self.config = yaml.safe_load(f)

        # Chunking parameters
        self.chunk_duration = chunk_duration      # Duration of each chunk in seconds
        self.overlap_duration = overlap_duration  # Overlap between chunks for context
        self.max_silence_gap = max_silence_gap   # Max silence before forcing chunk boundary

        # Initialize components
        self._init_components()

        # Processing state
        self.running = False
        self.audio_thread = None

        # Audio buffers and queues
        self.audio_buffer = deque()              # Rolling audio buffer
        self.chunk_queue = queue.Queue()         # Chunks ready for STT processing
        self.result_queue = queue.Queue()        # STT results

        # Context management
        self.previous_chunks = deque(maxlen=3)   # Keep last 3 chunks for context
        self.transcription_history = deque(maxlen=10)  # Keep recent transcriptions

        # Result callback
        self.result_callback = result_callback or self._default_result_callback

        # Performance tracking
        self.stats = {
            'start_time': None,
            'total_chunks': 0,
            'total_transcriptions': 0,
            'successful_transcriptions': 0,
            'total_processing_time': 0,
            'total_audio_duration': 0,
            'avg_chunk_size': 0,
            'context_matches': 0
        }

    def _init_components(self):
        """Initialize audio, VAD, and streaming STT components."""
        try:
            # Audio source optimized for continuous processing
            audio_config = self.config['audio_capture'].copy()
            audio_config.pop('format', None)
            audio_config.pop('record_timeout_s', None)

            # Smaller chunks for better responsiveness
            audio_config['chunk_ms'] = 100  # 100ms chunks for smoother buffering

            self.audio_source = AudioSource(**audio_config)

            # VAD with adjusted parameters for continuous mode
            self.vad = EnergyVAD(
                threshold=self.config['vad']['energy_threshold'],
                min_silence_ms=self.config['vad']['min_silence_ms'],
                min_speech_ms=self.config['vad']['min_speech_ms'],
                max_speech_ms=self.config['vad']['max_speech_ms'] * 2,  # Allow longer speech
                pre_speech_ms=self.config['vad']['pre_speech_ms'],
                post_speech_ms=self.config['vad']['post_speech_ms']
            )

            # Streaming STT client
            self.stt_client = StreamingSTTClient(
                base_url=self.config['stt']['url'],
                enable_console=True,
                enable_logging=True
            )

            # Calculate buffer sizes
            self.sample_rate = self.config['audio_capture']['target_sample_rate']
            self.chunk_samples = int(self.chunk_duration * self.sample_rate)
            self.overlap_samples = int(self.overlap_duration * self.sample_rate)
            self.max_buffer_samples = int((self.chunk_duration + self.overlap_duration) * 2 * self.sample_rate)

            print(f"[OK] Continuous STT processor initialized")
            print(f"     Chunk: {self.chunk_duration}s, Overlap: {self.overlap_duration}s")
            print(f"     Buffer size: {self.max_buffer_samples / self.sample_rate:.1f}s")

        except Exception as e:
            print(f"[ERROR] Component initialization failed: {e}")
            raise

    def _default_result_callback(self, result: Dict[str, Any]):
        """Default callback for STT results."""
        chunk_id = result.get('chunk_id', 0)
        text = result.get('text', '').strip()
        confidence = result.get('language_probability', 0)
        rtf = result.get('real_time_factor', 0)

        if text:
            print(f"[CHUNK {chunk_id}] \"{text}\" (conf: {confidence:.2f}, RTF: {rtf:.2f}x)")
        else:
            print(f"[CHUNK {chunk_id}] (silence) (RTF: {rtf:.2f}x)")

    def _detect_chunk_boundaries(self, audio_buffer: np.ndarray) -> List[int]:
        """Detect optimal chunk boundaries based on silence detection."""
        boundaries = []

        # Simple silence detection for chunk boundaries
        chunk_size = int(0.1 * self.sample_rate)  # 100ms windows
        silence_threshold = self.vad.threshold * 0.5  # Lower threshold for boundaries

        for i in range(0, len(audio_buffer) - chunk_size, chunk_size):
            chunk = audio_buffer[i:i + chunk_size]
            energy = np.sqrt(np.mean(chunk.astype(np.float32)**2))

            if energy < silence_threshold:
                boundaries.append(i)

        return boundaries

    def _find_optimal_boundary(self, audio_buffer: np.ndarray, target_position: int) -> int:
        """Find optimal chunk boundary near target position."""
        # Look for silence within ±1 second of target
        search_window = int(self.sample_rate)  # 1 second
        start_pos = max(0, target_position - search_window)
        end_pos = min(len(audio_buffer), target_position + search_window)

        boundaries = self._detect_chunk_boundaries(audio_buffer[start_pos:end_pos])

        if boundaries:
            # Find boundary closest to target
            target_relative = target_position - start_pos
            closest_boundary = min(boundaries, key=lambda x: abs(x - target_relative))
            return start_pos + closest_boundary

        return target_position

    def _create_overlapping_chunk(self, audio_buffer: np.ndarray, start_idx: int) -> Optional[np.ndarray]:
        """Create chunk with overlap from previous chunk."""
        if len(audio_buffer) < start_idx + self.chunk_samples:
            return None

        # Include overlap from previous chunk if available
        overlap_start = max(0, start_idx - self.overlap_samples)
        chunk_end = start_idx + self.chunk_samples

        if chunk_end > len(audio_buffer):
            chunk_end = len(audio_buffer)

        chunk = audio_buffer[overlap_start:chunk_end]

        # Add metadata about overlap
        overlap_used = start_idx - overlap_start

        return {
            'audio': chunk,
            'start_idx': overlap_start,
            'end_idx': chunk_end,
            'overlap_samples': overlap_used,
            'chunk_duration': len(chunk) / self.sample_rate
        }

    async def _audio_buffer_manager(self):
        """Manage continuous audio buffering with intelligent chunking."""
        print("[INFO] Starting continuous audio buffering...")

        audio_accumulator = []
        chunk_counter = 0
        last_chunk_time = time.time()

        try:
            async for audio_chunk in self.audio_source.stream():
                if not self.running:
                    break

                # Convert bytes to float32 array
                audio_array = np.frombuffer(audio_chunk, dtype=np.int16).astype(np.float32) / 32767.0
                audio_accumulator.extend(audio_array)

                # Check if we have enough audio for a chunk
                current_time = time.time()
                time_since_last_chunk = current_time - last_chunk_time

                should_create_chunk = (
                    len(audio_accumulator) >= self.chunk_samples or
                    time_since_last_chunk >= self.max_silence_gap
                )

                if should_create_chunk and len(audio_accumulator) > self.sample_rate:  # At least 1 second
                    # Convert to numpy array
                    buffer_array = np.array(audio_accumulator, dtype=np.float32)

                    # Find optimal chunk boundary
                    if len(buffer_array) >= self.chunk_samples:
                        chunk_end = self._find_optimal_boundary(buffer_array, self.chunk_samples)
                    else:
                        chunk_end = len(buffer_array)

                    # Create chunk with overlap
                    chunk_data = self._create_overlapping_chunk(buffer_array, 0)

                    if chunk_data:
                        chunk_data['chunk_id'] = chunk_counter
                        chunk_data['timestamp'] = current_time

                        # Add to processing queue
                        self.chunk_queue.put(chunk_data)

                        chunk_counter += 1
                        self.stats['total_chunks'] += 1

                        print(f"[BUFFER] Created chunk {chunk_counter} ({chunk_data['chunk_duration']:.1f}s, overlap: {chunk_data['overlap_samples']/self.sample_rate:.1f}s)")

                        # Keep overlap for next chunk
                        keep_samples = min(self.overlap_samples, len(buffer_array))
                        audio_accumulator = buffer_array[-keep_samples:].tolist()

                        last_chunk_time = current_time

                # Prevent buffer from growing too large
                if len(audio_accumulator) > self.max_buffer_samples:
                    # Force chunk creation
                    buffer_array = np.array(audio_accumulator, dtype=np.float32)
                    chunk_data = self._create_overlapping_chunk(buffer_array, 0)

                    if chunk_data:
                        chunk_data['chunk_id'] = chunk_counter
                        chunk_data['timestamp'] = time.time()
                        self.chunk_queue.put(chunk_data)

                        print(f"[BUFFER] Forced chunk {chunk_counter} (buffer full)")
                        chunk_counter += 1
                        self.stats['total_chunks'] += 1

                        # Reset buffer with overlap
                        keep_samples = self.overlap_samples
                        audio_accumulator = buffer_array[-keep_samples:].tolist()

        except Exception as e:
            print(f"[ERROR] Audio buffer management failed: {e}")

    async def _chunk_processor(self):
        """Process audio chunks with STT."""
        print("[INFO] Starting chunk processing...")

        while self.running:
            try:
                # Get chunk from queue
                try:
                    chunk_data = self.chunk_queue.get(timeout=0.1)
                except queue.Empty:
                    continue

                # Process with STT
                self.stats['total_transcriptions'] += 1
                self.stats['total_audio_duration'] += chunk_data['chunk_duration']

                result = await self.stt_client.transcribe_audio_stream(
                    chunk_data['audio'],
                    self.sample_rate
                )

                if result:
                    self.stats['successful_transcriptions'] += 1
                    self.stats['total_processing_time'] += result.get('processing_time', 0)

                    # Add chunk metadata
                    result['chunk_id'] = chunk_data['chunk_id']
                    result['chunk_timestamp'] = chunk_data['timestamp']
                    result['overlap_duration'] = chunk_data['overlap_samples'] / self.sample_rate
                    result['processing_timestamp'] = time.time()

                    # Store in history for context
                    self.transcription_history.append(result)

                    # Call result callback
                    self.result_callback(result)

                # Mark task as done
                self.chunk_queue.task_done()

            except Exception as e:
                print(f"[ERROR] Chunk processing failed: {e}")

    async def start_continuous_processing(self, duration: Optional[float] = None):
        """Start continuous STT processing with chunking."""
        if self.running:
            print("[WARN] Processor already running")
            return

        self.running = True
        self.stats['start_time'] = time.time()

        print("[INFO] Starting continuous STT processing with chunking...")
        print(f"[INFO] Chunk size: {self.chunk_duration}s, Overlap: {self.overlap_duration}s")
        print("[INFO] Speak continuously (Ctrl+C to stop)")

        try:
            # Start audio buffering and chunk processing concurrently
            tasks = [
                asyncio.create_task(self._audio_buffer_manager()),
                asyncio.create_task(self._chunk_processor())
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
            print("\n[INFO] Stopping continuous STT processing...")
            self.running = False

        finally:
            # Wait for queues to empty
            if not self.chunk_queue.empty():
                print("[INFO] Processing remaining chunks...")
                await asyncio.sleep(2.0)

            self._print_session_stats()

    def get_transcription_context(self, num_chunks: int = 3) -> str:
        """Get recent transcription context."""
        if not self.transcription_history:
            return ""

        recent_chunks = list(self.transcription_history)[-num_chunks:]
        context_text = " ".join([
            chunk.get('text', '').strip()
            for chunk in recent_chunks
            if chunk.get('text', '').strip()
        ])

        return context_text

    def _print_session_stats(self):
        """Print detailed session statistics."""
        if not self.stats['start_time']:
            return

        elapsed = time.time() - self.stats['start_time']

        print("\n=== Continuous STT Session Stats ===")
        print(f"Duration: {elapsed:.1f}s")
        print(f"Audio chunks: {self.stats['total_chunks']}")
        print(f"STT requests: {self.stats['total_transcriptions']}")
        print(f"Successful: {self.stats['successful_transcriptions']}")

        if self.stats['total_transcriptions'] > 0:
            success_rate = (self.stats['successful_transcriptions'] / self.stats['total_transcriptions']) * 100
            print(f"Success rate: {success_rate:.1f}%")

        if self.stats['total_audio_duration'] > 0:
            avg_rtf = self.stats['total_processing_time'] / self.stats['total_audio_duration']
            print(f"Average RTF: {avg_rtf:.2f}x")
            print(f"Audio processed: {self.stats['total_audio_duration']:.1f}s")

        if self.stats['total_chunks'] > 0:
            chunks_per_minute = (self.stats['total_chunks'] / elapsed) * 60
            avg_chunk_duration = self.stats['total_audio_duration'] / self.stats['total_chunks']
            print(f"Chunks/minute: {chunks_per_minute:.1f}")
            print(f"Avg chunk duration: {avg_chunk_duration:.1f}s")

        # Show recent transcription context
        context = self.get_transcription_context()
        if context:
            print(f"\nRecent context: \"{context}\"")

    def stop(self):
        """Stop processing."""
        self.running = False

async def main():
    """Example usage of continuous STT processor."""
    print("=== Continuous STT Processor Test ===")

    # Custom result callback with context awareness
    def result_handler(result):
        chunk_id = result.get('chunk_id', 0)
        text = result.get('text', '').strip()
        overlap = result.get('overlap_duration', 0)
        rtf = result.get('real_time_factor', 0)

        if text:
            print(f"[{time.strftime('%H:%M:%S')}] Chunk {chunk_id}: \"{text}\"")
            print(f"    Overlap: {overlap:.1f}s, RTF: {rtf:.2f}x")

    # Create processor with custom chunking
    processor = ContinuousSTTProcessor(
        result_callback=result_handler,
        chunk_duration=8.0,    # 8-second chunks
        overlap_duration=1.5,  # 1.5-second overlap
        max_silence_gap=5.0    # 5-second max silence
    )

    # Check STT server health
    if not await processor.stt_client.health_check():
        print("[ERROR] STT server not available!")
        print("Start with: scripts\\start-stt-from-config.ps1")
        return

    # Start processing
    try:
        await processor.start_continuous_processing(duration=60)  # 60 second test
    except KeyboardInterrupt:
        processor.stop()

if __name__ == "__main__":
    asyncio.run(main())