#!/usr/bin/env python3
"""
STT Interactive Console - Real-time speech-to-text testing and tuning
Interactive interface for testing, tuning, and validating STT pipeline
"""

import asyncio
import time
import os
import sys
from pathlib import Path
from typing import Optional
from collections import deque
import yaml
import numpy as np
import soundfile as sf

from orchestrator.audio import AudioSource
from orchestrator.vad import StreamingVAD
from orchestrator.stt_client import STTClient

class SlidingAudioBuffer:
    """Sliding window audio buffer for voice chat agents.

    Keeps only recent audio to prevent unbounded memory growth.
    Suitable for real-time conversational AI where we don't need
    to keep the entire conversation history in memory.
    """
    def __init__(self, sample_rate: int = 16000, max_duration_s: float = 30.0):
        self.sample_rate = sample_rate
        self.max_duration_s = max_duration_s
        self.max_bytes = int(sample_rate * 2 * max_duration_s)  # 2 bytes per sample
        self.buffer = bytearray()
        self.buffer_start_ms = 0  # Timestamp of buffer start

    def add_chunk(self, chunk: bytes, timestamp_ms: int):
        """Add chunk and maintain sliding window."""
        self.buffer.extend(chunk)

        # Trim old data if exceeds max
        if len(self.buffer) > self.max_bytes:
            bytes_to_remove = len(self.buffer) - self.max_bytes
            del self.buffer[:bytes_to_remove]
            # Update buffer start timestamp
            ms_removed = (bytes_to_remove / (self.sample_rate * 2)) * 1000
            self.buffer_start_ms += int(ms_removed)

    def get_segment(self, start_ms: int, end_ms: int) -> bytes:
        """Extract segment relative to buffer start."""
        # Adjust timestamps relative to buffer start
        rel_start_ms = max(0, start_ms - self.buffer_start_ms)
        rel_end_ms = end_ms - self.buffer_start_ms

        start_bytes = int(rel_start_ms * self.sample_rate * 2 / 1000)
        end_bytes = int(rel_end_ms * self.sample_rate * 2 / 1000)

        # Clamp to buffer bounds
        start_bytes = max(0, min(start_bytes, len(self.buffer)))
        end_bytes = max(0, min(end_bytes, len(self.buffer)))

        return bytes(self.buffer[start_bytes:end_bytes])

    def get_last_n_seconds(self, duration_s: float) -> bytes:
        """
        Get the last N seconds of audio from the buffer.

        Args:
            duration_s: Duration in seconds

        Returns:
            Raw PCM audio bytes (last N seconds, or all available if less)
        """
        bytes_requested = int(duration_s * self.sample_rate * 2)
        bytes_available = len(self.buffer)

        if bytes_available == 0:
            return b''

        if bytes_requested >= bytes_available:
            # Return entire buffer
            return bytes(self.buffer)
        else:
            # Return last N seconds
            start_pos = bytes_available - bytes_requested
            return bytes(self.buffer[start_pos:])

    def clear(self):
        """Clear the buffer."""
        self.buffer.clear()
        self.buffer_start_ms = 0

class STTInteractive:
    def __init__(self, config_file: str = "config.yaml"):
        # Load configuration
        with open(config_file, 'r') as f:
            self.config = yaml.safe_load(f)

        # Runtime state
        self.stats = {
            'sessions': 0,
            'total_transcriptions': 0,
            'total_processing_time': 0,
            'successful_transcriptions': 0,
            'empty_transcriptions': 0,
            'start_time': None
        }

    def clear_screen(self):
        """Clear console screen."""
        os.system('cls' if os.name == 'nt' else 'clear')

    def display_header(self):
        """Display console header with current configuration."""
        print("=" * 80)
        print("                    STT INTERACTIVE CONSOLE")
        print("=" * 80)
        print(f"Audio: {self.config['audio_capture']['device_sample_rate']}Hz → {self.config['audio_capture']['target_sample_rate']}Hz")
        print(f"VAD Threshold: {self.config['vad']['energy_threshold']:.4f}")
        print(f"STT Server: {self.config['stt']['url']} ({self.config['stt']['model']})")
        print("-" * 80)

    def display_stats(self):
        """Display current session statistics."""
        if self.stats['start_time']:
            elapsed = time.time() - self.stats['start_time']
            rate = self.stats['total_transcriptions'] / (elapsed / 60) if elapsed > 0 else 0
            avg_time = self.stats['total_processing_time'] / max(1, self.stats['total_transcriptions'])
            success_rate = (self.stats['successful_transcriptions'] / max(1, self.stats['total_transcriptions'])) * 100

            print(f"Runtime: {elapsed:.0f}s | Transcriptions: {self.stats['total_transcriptions']} | "
                  f"Rate: {rate:.1f}/min | Avg: {avg_time:.2f}s | Success: {success_rate:.0f}%")
        print("-" * 80)

    async def test_microphone(self, duration: float = 5.0, allow_adjust: bool = True):
        """Test microphone with visual feedback and threshold adjustment."""
        print(f"\nTesting microphone for {duration}s...")
        print(f"Current VAD Threshold: {self.config['vad']['energy_threshold']:.4f}")
        print("Speak into microphone to see audio levels (Press Ctrl+C to stop early):")
        print()

        audio_config = self.config['audio_capture']
        audio_source = AudioSource(**{k: v for k, v in audio_config.items()
                                      if k not in ['format', 'record_timeout_s']})

        max_energy = 0
        min_energy = 1.0
        avg_energy = 0
        chunk_count = 0
        start_time = time.time()

        # Use EnergyVAD for energy calculation
        from orchestrator.vad import EnergyVAD
        vad = EnergyVAD(threshold=self.config['vad']['energy_threshold'])

        try:
            async for chunk in audio_source.stream():
                # Calculate energy
                energy = vad.calculate_energy(chunk)
                max_energy = max(max_energy, energy)
                min_energy = min(min_energy, energy)
                avg_energy += energy
                chunk_count += 1

                # Visual bar
                bar_length = min(50, int(energy * 5000))
                threshold_pos = int(self.config['vad']['energy_threshold'] * 5000)

                bar = ""
                for i in range(50):
                    if i < bar_length:
                        bar += "█"
                    elif i == threshold_pos:
                        bar += "|"
                    else:
                        bar += " "

                is_speech = energy > self.config['vad']['energy_threshold']
                status = "SPEECH" if is_speech else "silence"
                print(f"\r[{bar}] {energy:.4f} ({status})     ", end="", flush=True)

                if time.time() - start_time >= duration:
                    break

        except KeyboardInterrupt:
            print("\n\n[Test stopped by user]")
        finally:
            audio_source.stop_recording()
            print()  # New line after progress bar

        avg_energy = avg_energy / chunk_count if chunk_count > 0 else 0

        print(f"\nEnergy Statistics:")
        print(f"  Min: {min_energy:.4f} | Avg: {avg_energy:.4f} | Max: {max_energy:.4f}")
        print(f"  Current Threshold: {self.config['vad']['energy_threshold']:.4f}")

        if max_energy > self.config['vad']['energy_threshold']:
            print("[OK] Audio levels good for VAD detection")
        else:
            suggested = max_energy * 0.7
            print(f"[WARNING] Max energy below threshold!")
            print(f"          Suggested threshold: {suggested:.4f}")

        # Suggest optimal threshold
        if avg_energy > 0:
            optimal = avg_energy * 2.0  # 2x average for good speech detection
            print(f"  Optimal Threshold (2x avg): {optimal:.4f}")

        # Offer to adjust threshold
        if allow_adjust:
            print()
            adjust = input("Adjust VAD threshold? (y/n or enter new value): ").strip()
            if adjust.lower() == 'y':
                self._adjust_vad_threshold()
            elif adjust and adjust.lower() != 'n':
                try:
                    new_threshold = float(adjust)
                    if 0.0001 <= new_threshold <= 0.1:
                        self.config['vad']['energy_threshold'] = new_threshold
                        print(f"[OK] Threshold updated to: {new_threshold:.4f}")
                    else:
                        print("[WARNING] Threshold should be between 0.0001 and 0.1")
                except ValueError:
                    print("[WARNING] Invalid threshold value")

    async def test_vad(self, duration: float = 10.0, allow_adjust: bool = True):
        """Test VAD with speech detection feedback and real-time energy display."""
        print(f"\nTesting VAD for {duration}s...")
        print(f"Current VAD Threshold: {self.config['vad']['energy_threshold']:.4f}")
        print("Speak to test voice activity detection (Press Ctrl+C to stop early):")
        print()

        audio_config = self.config['audio_capture']
        vad_config = self.config['vad']

        audio_source = AudioSource(**{k: v for k, v in audio_config.items()
                                      if k not in ['format', 'record_timeout_s']})

        vad = StreamingVAD(
            sample_rate=audio_config['target_sample_rate'],
            chunk_ms=audio_config['chunk_ms'],
            threshold=vad_config['energy_threshold'],
            min_silence_ms=vad_config['min_silence_ms'],
            min_speech_ms=vad_config['min_speech_ms'],
            max_speech_ms=vad_config['max_speech_ms'],
            pre_speech_ms=vad_config['pre_speech_ms'],
            post_speech_ms=vad_config['post_speech_ms']
        )

        # Use EnergyVAD for energy calculation
        from orchestrator.vad import EnergyVAD
        energy_calc = EnergyVAD(threshold=self.config['vad']['energy_threshold'])

        print("Listening for speech events... (speak to test VAD)")
        print("Real-time energy display below:")
        print()

        start_time = time.time()
        speech_count = 0
        speech_start_events = 0
        current_speech_start = None  # Track the current speech segment start

        try:
            async def audio_stream():
                async for chunk in audio_source.stream():
                    # Calculate and display energy in real-time
                    energy = energy_calc.calculate_energy(chunk)

                    # Visual bar
                    bar_length = min(50, int(energy * 5000))
                    threshold_pos = int(self.config['vad']['energy_threshold'] * 5000)

                    bar = ""
                    for i in range(50):
                        if i < bar_length:
                            bar += "█"
                        elif i == threshold_pos:
                            bar += "|"
                        else:
                            bar += " "

                    is_speech = energy > self.config['vad']['energy_threshold']
                    status = "SPEECH" if is_speech else "silence"
                    print(f"\r[{bar}] {energy:.4f} ({status})     ", end="", flush=True)

                    yield chunk
                    if time.time() - start_time > duration:
                        break

            async for vad_event in vad.process_stream(audio_stream()):
                # Clear the energy display line and show the event
                print("\r" + " " * 80 + "\r", end="")  # Clear line

                # Format the event nicely and fix None display
                event_type = vad_event['type']
                start_ms = vad_event['start_ms'] if vad_event['start_ms'] is not None else 0
                end_ms = vad_event['end_ms'] if vad_event['end_ms'] is not None else 0

                if event_type == 'speech_start':
                    speech_start_events += 1
                    current_speech_start = start_ms  # Store the start time
                    print(f"  [{time.strftime('%H:%M:%S')}] SPEECH START at {start_ms}ms")
                elif event_type == 'speech_end':
                    speech_count += 1
                    # Use stored start time if available
                    if current_speech_start is not None:
                        duration_ms = end_ms - current_speech_start
                        print(f"  [{time.strftime('%H:%M:%S')}] SPEECH END: {current_speech_start}ms - {end_ms}ms (duration: {duration_ms}ms)")
                        current_speech_start = None
                    else:
                        # Fallback if we missed the start event
                        print(f"  [{time.strftime('%H:%M:%S')}] SPEECH END: {start_ms}ms - {end_ms}ms")

        except KeyboardInterrupt:
            print("\n\n[Test stopped by user]")
        finally:
            audio_source.stop_recording()
            print()  # New line after energy display

        print(f"\nSummary:")
        print(f"  Speech segments detected: {speech_count}")
        print(f"  Speech start events: {speech_start_events}")

        # Offer to adjust threshold
        if allow_adjust and speech_count == 0:
            print("\n[WARNING] No speech segments detected!")
            print("          Consider lowering the VAD threshold.")
            adjust = input("\nAdjust VAD threshold? (y/n or enter new value): ").strip()
            if adjust.lower() == 'y':
                self._adjust_vad_threshold()
            elif adjust and adjust.lower() != 'n':
                try:
                    new_threshold = float(adjust)
                    if 0.0001 <= new_threshold <= 0.1:
                        self.config['vad']['energy_threshold'] = new_threshold
                        print(f"[OK] Threshold updated to: {new_threshold:.4f}")
                    else:
                        print("[WARNING] Threshold should be between 0.0001 and 0.1")
                except ValueError:
                    print("[WARNING] Invalid threshold value")

    async def continuous_stt(self, duration: Optional[float] = None):
        """Run continuous STT with real-time feedback."""
        self.stats['start_time'] = time.time()
        self.stats['sessions'] += 1

        print("\nStarting Continuous STT Mode")
        if duration:
            print(f"Running for {duration} seconds... (Press Ctrl+C to stop early)")
        else:
            print("Speak into microphone... (Press Ctrl+C to stop)")
        print("=" * 80)

        audio_config = self.config['audio_capture']
        vad_config = self.config['vad']
        stt_config = self.config['stt']

        # Initialize components
        audio_source = AudioSource(**{k: v for k, v in audio_config.items()
                                      if k not in ['format', 'record_timeout_s']})

        vad = StreamingVAD(
            sample_rate=audio_config['target_sample_rate'],
            chunk_ms=audio_config['chunk_ms'],
            threshold=vad_config['energy_threshold'],
            min_silence_ms=vad_config['min_silence_ms'],
            min_speech_ms=vad_config['min_speech_ms'],
            max_speech_ms=vad_config['max_speech_ms'],
            pre_speech_ms=vad_config['pre_speech_ms'],
            post_speech_ms=vad_config['post_speech_ms']
        )

        stt_client = STTClient(
            base_url=stt_config['url'],
            enable_console=False,  # We'll handle console output
            enable_logging=True
        )

        # Use sliding buffer (keeps last 30 seconds) instead of unbounded buffer
        audio_buffer = SlidingAudioBuffer(
            sample_rate=audio_config['target_sample_rate'],
            max_duration_s=30.0  # Keep only last 30 seconds
        )

        start_time = time.time()
        speech_segments = []
        current_timestamp_ms = 0

        try:
            async def audio_stream():
                nonlocal current_timestamp_ms
                chunk_count = 0
                async for chunk in audio_source.stream():
                    current_timestamp_ms = chunk_count * audio_config['chunk_ms']
                    audio_buffer.add_chunk(chunk, current_timestamp_ms)
                    yield chunk
                    chunk_count += 1
                    if duration and time.time() - start_time > duration:
                        break

            async for vad_event in vad.process_stream(audio_stream()):
                timestamp_str = time.strftime('%H:%M:%S')

                if vad_event['type'] == 'speech_start':
                    print(f"[{timestamp_str}] Speech started...")

                elif vad_event['type'] == 'speech_end':
                    print(f"[{timestamp_str}] Speech ended, transcribing...")

                    # Save the speech segment
                    timestamp = int(time.time())
                    segment_file = f"speech_{timestamp}.wav"
                    segment_path = Path(audio_config['output_dir']) / segment_file

                    # Extract and save audio segment - handle None values
                    start_ms = vad_event['start_ms'] if vad_event['start_ms'] is not None else 0
                    end_ms = vad_event['end_ms'] if vad_event['end_ms'] is not None else 0

                    segment_data = audio_buffer.get_segment(start_ms, end_ms)

                    if len(segment_data) > 0:
                        # Convert bytes to numpy array and save
                        audio_array = np.frombuffer(segment_data, dtype=np.int16)
                        sf.write(str(segment_path), audio_array, audio_config['target_sample_rate'])

                        # Transcribe the segment with error handling
                        try:
                            transcribe_start = time.time()
                            transcription = await stt_client.transcribe_file(str(segment_path))
                            processing_time = time.time() - transcribe_start

                            # Update stats
                            self.stats['total_transcriptions'] += 1
                            self.stats['total_processing_time'] += processing_time

                            if transcription and not transcription.startswith("Error"):
                                self.stats['successful_transcriptions'] += 1
                                print(f"[{timestamp_str}] \"{transcription}\" ({processing_time:.2f}s)")
                            else:
                                self.stats['empty_transcriptions'] += 1
                                print(f"[{timestamp_str}] (no speech detected) ({processing_time:.2f}s)")

                            speech_segments.append({
                                'file': str(segment_path),
                                'transcription': transcription,
                                'start_ms': vad_event['start_ms'],
                                'end_ms': vad_event['end_ms'],
                                'processing_time': processing_time
                            })
                        except asyncio.CancelledError:
                            # Ctrl+C during transcription
                            print(f"\n[{timestamp_str}] Transcription cancelled")
                            raise  # Re-raise to exit the loop
                        except Exception as e:
                            # Other transcription errors
                            print(f"[{timestamp_str}] Transcription error: {e}")

        except (KeyboardInterrupt, asyncio.CancelledError):
            print("\n\n[Continuous STT stopped by user]")
        finally:
            audio_source.stop_recording()

        print("\n" + "=" * 80)
        self._display_session_summary(speech_segments)

    async def test_realtime_streaming(self, duration: Optional[float] = None):
        """
        Real-time streaming STT with live display updates.

        Transcribes audio in chunks as you speak, displaying results immediately
        without waiting for speech_end events. Provides near-real-time feedback.
        """
        from orchestrator.streaming_stt_client import StreamingSTTClient

        print("\n" + "=" * 80)
        print("REAL-TIME STREAMING STT")
        print("=" * 80)
        print("Speak naturally - transcription will appear as you talk!")
        print("Press Ctrl+C to stop")
        print()

        # Get streaming config (with defaults)
        streaming_config = self.config.get('streaming_stt', {})
        chunk_duration_s = streaming_config.get('chunk_duration_s', 1.0)
        overlap_s = streaming_config.get('overlap_s', 0.3)
        update_interval_s = streaming_config.get('update_interval_s', 0.7)

        print(f"Chunk size: {chunk_duration_s}s | Overlap: {overlap_s}s | Updates every: {update_interval_s}s")
        print("-" * 80)
        print()

        audio_config = self.config['audio_capture']
        stt_config = self.config['stt']

        # Create streaming STT client
        streaming_client = StreamingSTTClient(
            base_url=stt_config['url'],
            chunk_duration_s=chunk_duration_s,
            overlap_s=overlap_s,
            sample_rate=audio_config['target_sample_rate'],
            enable_console=False,  # We'll handle display ourselves
            timeout=10,
            max_concurrent=2  # Limit to 2 concurrent to avoid overwhelming GPU
        )

        # Create audio source and buffer
        audio_source = AudioSource(**{k: v for k, v in audio_config.items()
                                      if k not in ['format', 'record_timeout_s']})

        audio_buffer = SlidingAudioBuffer(
            sample_rate=audio_config['target_sample_rate'],
            max_duration_s=chunk_duration_s + overlap_s + 5  # Keep a bit extra
        )

        start_time = time.time()
        chunk_id = 0
        last_text = ""
        context = ""

        try:
            # Start audio capture task
            async def audio_capture_task():
                nonlocal chunk_id
                chunk_count = 0
                async for chunk in audio_source.stream():
                    timestamp_ms = chunk_count * audio_config['chunk_ms']
                    audio_buffer.add_chunk(chunk, timestamp_ms)
                    chunk_count += 1
                    if duration and time.time() - start_time > duration:
                        break

            # Start transcription task
            async def transcription_task():
                nonlocal chunk_id, last_text, context

                # Wait for initial audio to accumulate
                await asyncio.sleep(chunk_duration_s)

                while duration is None or time.time() - start_time < duration:
                    try:
                        # Get the most recent chunk
                        audio_chunk = audio_buffer.get_last_n_seconds(chunk_duration_s + overlap_s)

                        if len(audio_chunk) < audio_config['target_sample_rate'] * 2 * 0.5:  # At least 0.5s
                            await asyncio.sleep(0.1)
                            continue

                        # Transcribe chunk
                        result = await streaming_client.transcribe_chunk(
                            audio_chunk,
                            chunk_id,
                            context=context
                        )

                        if result and result.text:
                            # Calculate elapsed time
                            elapsed = time.time() - start_time

                            # Color codes
                            GRAY = "\033[90m"
                            GREEN = "\033[92m"
                            CYAN = "\033[96m"
                            RESET = "\033[0m"

                            # Display with live update (overwrite previous line)
                            latency_color = GREEN if result.latency_ms < 800 else CYAN
                            confidence_str = f"{result.confidence:.2f}" if result.confidence else "N/A"

                            # Build display line
                            display_line = f"{GRAY}[{elapsed:.0f}s]{RESET} {result.text} "
                            display_line += f"{GRAY}({latency_color}{result.latency_ms:.0f}ms{RESET}"
                            if result.confidence:
                                display_line += f" conf:{confidence_str}"
                            display_line += f"{GRAY}){RESET}"

                            # Overwrite current line
                            print(f"\r{display_line}", end="", flush=True)

                            # Update context for next chunk
                            context = result.text
                            last_text = result.text

                        chunk_id += 1

                        # Wait before next update
                        await asyncio.sleep(update_interval_s)

                    except asyncio.CancelledError:
                        break
                    except Exception as e:
                        print(f"\n[ERROR] Transcription error: {e}")
                        await asyncio.sleep(0.5)

            # Run both tasks concurrently
            capture_task = asyncio.create_task(audio_capture_task())
            transcribe_task = asyncio.create_task(transcription_task())

            # Wait for both to complete or be cancelled
            try:
                await asyncio.gather(capture_task, transcribe_task)
            except asyncio.CancelledError:
                # User pressed Ctrl+C
                pass

        except KeyboardInterrupt:
            print("\n\n[Stopped by user]")
        finally:
            audio_source.stop_recording()
            print()  # New line after live updates

        # Display final statistics
        print("\n" + "=" * 80)
        print("STREAMING SESSION SUMMARY")
        print("=" * 80)
        elapsed = time.time() - start_time
        stats = streaming_client.get_streaming_stats()

        print(f"Session Duration: {elapsed:.1f}s")
        print(f"Chunks Processed: {stats['total_chunks']}")
        print(f"Average Latency: {stats['average_latency_ms']:.0f}ms")
        print(f"Real-time Factor: {stats['real_time_factor']:.2f}x")
        print(f"Chunks/Second: {stats['chunks_per_second']:.1f}")

        if last_text:
            print(f"\nFinal Text: \"{last_text}\"")

    def _display_session_summary(self, speech_segments):
        """Display session statistics summary."""
        elapsed = time.time() - self.stats['start_time']
        print("SESSION SUMMARY:")
        print(f"Duration: {elapsed:.0f}s")
        print(f"Total Transcriptions: {self.stats['total_transcriptions']}")
        print(f"Successful: {self.stats['successful_transcriptions']}")
        print(f"Empty: {self.stats['empty_transcriptions']}")
        if self.stats['total_transcriptions'] > 0:
            print(f"Average Processing Time: {self.stats['total_processing_time'] / self.stats['total_transcriptions']:.2f}s")
            print(f"Success Rate: {(self.stats['successful_transcriptions'] / self.stats['total_transcriptions']) * 100:.1f}%")

        if speech_segments:
            print(f"\nProcessed {len(speech_segments)} speech segments:")
            for i, segment in enumerate(speech_segments, 1):
                # Handle None values gracefully
                start_ms = segment.get('start_ms') or 0
                end_ms = segment.get('end_ms') or 0
                duration = (end_ms - start_ms) / 1000 if end_ms and start_ms is not None else 0
                proc_time = segment.get('processing_time', 0)
                transcription = segment.get('transcription', '')
                print(f"  {i}. \"{transcription}\" ({duration:.1f}s audio, {proc_time:.2f}s processing)")

    async def check_stt_server(self):
        """Check STT server status."""
        print("\nChecking STT server status...")
        try:
            import httpx
            async with httpx.AsyncClient() as client:
                response = await client.get(f"{self.config['stt']['url']}/health", timeout=5)
                if response.status_code == 200:
                    health = response.json()
                    print(f"[OK] STT server is healthy")
                    print(f"  Model: {health.get('model_size', 'unknown')}")
                    print(f"  Device: {health.get('device', 'unknown')}")

                    # Check stats if available
                    stats_response = await client.get(f"{self.config['stt']['url']}/stats", timeout=5)
                    if stats_response.status_code == 200:
                        stats = stats_response.json()
                        if 'gpu_stats' in stats:
                            gpu = stats['gpu_stats']
                            print(f"  GPU: {gpu.get('device_name', 'unknown')}")
                            print(f"  Memory: {gpu.get('memory_allocated', 0):.1f}GB allocated")
                else:
                    print(f"[WARNING] STT server returned status {response.status_code}")
        except Exception as e:
            print(f"[ERROR] STT server check failed: {e}")
            print("\nTo start the STT server, run:")
            print("  .\\scripts\\start-stt-from-config.ps1")

    def _adjust_vad_threshold(self):
        """Interactive VAD threshold adjustment."""
        print(f"\nCurrent VAD threshold: {self.config['vad']['energy_threshold']:.4f}")
        print("Suggested values:")
        print("  Very quiet environment: 0.001 - 0.002")
        print("  Quiet environment:      0.002 - 0.004")
        print("  Normal environment:     0.004 - 0.010")
        print("  Noisy environment:      0.010 - 0.020")

        try:
            new_threshold = input("\nEnter new threshold (or press Enter to cancel): ").strip()
            if new_threshold:
                threshold = float(new_threshold)
                if 0.0001 <= threshold <= 0.1:
                    self.config['vad']['energy_threshold'] = threshold
                    print(f"[OK] VAD threshold updated to: {threshold:.4f}")
                else:
                    print("[WARNING] Threshold should be between 0.0001 and 0.1")
        except ValueError:
            print("[WARNING] Invalid threshold value")

    def show_config(self):
        """Display current configuration."""
        print("\nCURRENT CONFIGURATION:")
        print("-" * 40)
        print("Audio Capture:")
        for key, value in self.config['audio_capture'].items():
            print(f"  {key}: {value}")
        print("\nVAD:")
        for key, value in self.config['vad'].items():
            print(f"  {key}: {value}")
        print("\nSTT:")
        for key, value in self.config['stt'].items():
            print(f"  {key}: {value}")

    def show_menu(self):
        """Display main menu."""
        self.clear_screen()
        self.display_header()
        self.display_stats()

        print("OPTIONS:")
        print("1. Test microphone levels (with threshold adjustment)")
        print("2. Test VAD detection (with threshold adjustment)")
        print("3. Start continuous STT (unlimited)")
        print("4. Start timed STT test (30 seconds)")
        print("5. Adjust VAD threshold manually")
        print("6. Check STT server status")
        print("7. Show configuration")
        print("8. Real-time streaming STT (low latency)")
        print("9. Exit")
        print()

    async def run(self):
        """Run the interactive console."""
        print("Initializing STT Interactive Console...")
        await self.check_stt_server()

        while True:
            self.show_menu()

            try:
                choice = input("Select option (1-9): ").strip()

                if choice == '1':
                    duration = input("Test duration (default 5s): ").strip()
                    duration = float(duration) if duration else 5.0
                    await self.test_microphone(duration)
                    input("\nPress Enter to continue...")

                elif choice == '2':
                    duration = input("Test duration (default 10s): ").strip()
                    duration = float(duration) if duration else 10.0
                    await self.test_vad(duration)
                    input("\nPress Enter to continue...")

                elif choice == '3':
                    await self.continuous_stt()
                    input("\nPress Enter to continue...")

                elif choice == '4':
                    await self.continuous_stt(duration=30)
                    input("\nPress Enter to continue...")

                elif choice == '5':
                    self._adjust_vad_threshold()
                    input("\nPress Enter to continue...")

                elif choice == '6':
                    await self.check_stt_server()
                    input("\nPress Enter to continue...")

                elif choice == '7':
                    self.show_config()
                    input("\nPress Enter to continue...")

                elif choice == '8':
                    print("\nStarting real-time streaming mode...")
                    await self.test_realtime_streaming()
                    input("\nPress Enter to continue...")

                elif choice == '9':
                    print("Goodbye!")
                    break

                else:
                    print("Invalid choice. Please select 1-9.")
                    time.sleep(1)

            except KeyboardInterrupt:
                print("\nGoodbye!")
                break
            except Exception as e:
                print(f"Error: {e}")
                import traceback
                traceback.print_exc()
                input("\nPress Enter to continue...")

async def main():
    console = STTInteractive()
    await console.run()

if __name__ == "__main__":
    # Ensure event loop policy is set for Windows
    if sys.platform == 'win32':
        asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

    asyncio.run(main())
