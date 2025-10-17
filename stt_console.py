#!/usr/bin/env python3
"""
STT Console - Interactive real-time speech-to-text testing interface
Features: Visual feedback, parameter adjustment, continuous operation
"""

import asyncio
import time
import threading
import queue
import os
import sys
from pathlib import Path
from typing import Optional, Dict, Any
import json
import numpy as np
import soundfile as sf
import yaml

from orchestrator.audio import AudioSource
from orchestrator.vad import EnergyVAD
from orchestrator.stt_client import STTClient

class STTConsole:
    def __init__(self, config_file: str = "config.yaml"):
        # Load configuration
        with open(config_file, 'r') as f:
            self.config = yaml.safe_load(f)

        # Runtime state
        self.running = False
        self.audio_thread = None
        self.stats = {
            'sessions': 0,
            'total_transcriptions': 0,
            'total_processing_time': 0,
            'successful_transcriptions': 0,
            'empty_transcriptions': 0,
            'start_time': None
        }

        # Audio processing queues
        self.audio_queue = queue.Queue()
        self.result_queue = queue.Queue()

        # Initialize components
        self._init_components()

    def _init_components(self):
        """Initialize audio, VAD, and STT components."""
        try:
            # Remove invalid parameters for AudioSource
            audio_config = self.config['audio_capture'].copy()
            audio_config.pop('format', None)  # Remove format parameter
            audio_config.pop('record_timeout_s', None)  # Remove timeout parameter

            self.audio_source = AudioSource(**audio_config)

            # Map config parameters to EnergyVAD constructor
            self.vad = EnergyVAD(
                threshold=self.config['vad']['energy_threshold'],
                min_silence_ms=self.config['vad']['min_silence_ms'],
                min_speech_ms=self.config['vad']['min_speech_ms'],
                max_speech_ms=self.config['vad']['max_speech_ms'],
                pre_speech_ms=self.config['vad']['pre_speech_ms'],
                post_speech_ms=self.config['vad']['post_speech_ms']
            )
            self.stt = STTClient(
                base_url=self.config['stt']['url'],
                enable_console=False,  # We'll handle console output
                enable_logging=True
            )
            print("[OK] All components initialized successfully")
        except Exception as e:
            print(f"[ERROR] Component initialization failed: {e}")
            sys.exit(1)

    def clear_screen(self):
        """Clear console screen."""
        os.system('cls' if os.name == 'nt' else 'clear')

    def display_header(self):
        """Display console header with current configuration."""
        print("=" * 80)
        print("                        STT CONSOLE - REAL-TIME TESTING")
        print("=" * 80)
        print(f"Audio: {self.config['audio_capture']['device_sample_rate']}Hz -> {self.config['audio_capture']['target_sample_rate']}Hz")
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

    def display_audio_levels(self, energy: float, is_speech: bool):
        """Display real-time audio levels with visual bar."""
        bar_length = min(50, int(energy * 5000))  # Scale for display
        threshold_pos = int(self.config['vad']['energy_threshold'] * 5000)

        # Create visual bar
        bar = ""
        for i in range(50):
            if i < bar_length:
                bar += "█" if is_speech else "░"
            elif i == threshold_pos:
                bar += "|"
            else:
                bar += " "

        status = "SPEECH" if is_speech else "silence"
        print(f"\r[{bar}] {energy:.4f} ({status})     ", end="", flush=True)

    def test_microphone(self, duration: float = 5.0):
        """Test microphone with visual feedback."""
        print(f"\nTesting microphone for {duration}s...")
        print("Speak into microphone to see audio levels:")
        print()

        max_energy = 0
        frames = []

        def audio_callback(data):
            nonlocal max_energy
            frames.append(data)
            energy = self.vad.calculate_energy(data.tobytes())
            max_energy = max(max_energy, energy)
            is_speech = energy > self.config['vad']['energy_threshold']
            self.display_audio_levels(energy, is_speech)

        self.audio_source.capture_to_callback(duration, audio_callback)
        print()  # New line after progress bar

        print(f"Max Energy: {max_energy:.4f} | Threshold: {self.config['vad']['energy_threshold']:.4f}")

        if max_energy > self.config['vad']['energy_threshold']:
            print("[OK] Audio levels good for VAD detection")
        else:
            suggested = max_energy * 0.7
            print(f"[WARNING] Consider lowering VAD threshold to: {suggested:.4f}")

    def test_vad(self, duration: float = 10.0):
        """Test VAD with speech detection feedback."""
        print(f"\nTesting VAD for {duration}s...")
        print("Speak to test voice activity detection:")
        print()

        speech_segments = []

        def speech_detected(audio_data):
            segment_duration = len(audio_data) / 16000
            speech_segments.append({
                'timestamp': time.strftime('%H:%M:%S'),
                'duration': segment_duration
            })
            print(f"SPEECH [{speech_segments[-1]['timestamp']}] Duration: {segment_duration:.1f}s")

        print("Listening...")
        self.vad.start_processing(self.audio_source, duration, speech_detected)

        print(f"\nDetected {len(speech_segments)} speech segments")
        for seg in speech_segments:
            print(f"  {seg['timestamp']}: {seg['duration']:.1f}s")

    def continuous_stt(self):
        """Run continuous STT with real-time feedback."""
        self.running = True
        self.stats['start_time'] = time.time()
        self.stats['sessions'] += 1

        print("\nStarting Continuous STT Mode")
        print("Speak into microphone... (Press Ctrl+C to stop)")
        print("=" * 80)

        def process_speech(audio_data):
            if not self.running:
                return

            # Add to processing queue
            timestamp = time.time()
            self.audio_queue.put((timestamp, audio_data))

        def stt_worker():
            """Background thread for STT processing."""
            while self.running:
                try:
                    timestamp, audio_data = self.audio_queue.get(timeout=0.1)

                    # Save audio temporarily
                    audio_file = f"recordings/live_stt_{int(timestamp)}.wav"
                    sf.write(audio_file, audio_data, 16000)

                    # Transcribe
                    start_time = time.time()
                    try:
                        result = self.stt.transcribe_file(audio_file)
                        processing_time = time.time() - start_time

                        self.result_queue.put({
                            'timestamp': timestamp,
                            'text': result.get('text', '').strip() if result else '',
                            'processing_time': processing_time,
                            'success': True,
                            'error': None
                        })

                    except Exception as e:
                        self.result_queue.put({
                            'timestamp': timestamp,
                            'text': '',
                            'processing_time': time.time() - start_time,
                            'success': False,
                            'error': str(e)
                        })

                    # Clean up temp file
                    Path(audio_file).unlink(missing_ok=True)

                except queue.Empty:
                    continue
                except Exception as e:
                    print(f"STT worker error: {e}")

        # Start background STT processor
        stt_thread = threading.Thread(target=stt_worker, daemon=True)
        stt_thread.start()

        # Start VAD processing
        vad_thread = threading.Thread(
            target=self.vad.start_processing,
            args=(self.audio_source, float('inf'), process_speech),
            daemon=True
        )
        vad_thread.start()

        # Main display loop
        try:
            last_display_update = 0
            while self.running:
                current_time = time.time()

                # Process STT results
                while not self.result_queue.empty():
                    try:
                        result = self.result_queue.get_nowait()
                        self._process_stt_result(result)
                    except queue.Empty:
                        break

                # Update display every 100ms
                if current_time - last_display_update > 0.1:
                    self._update_continuous_display()
                    last_display_update = current_time

                time.sleep(0.01)  # Small sleep to prevent CPU spinning

        except KeyboardInterrupt:
            print("\n\nStopping continuous STT...")
            self.running = False

        print("\n" + "=" * 80)
        self._display_session_summary()

    def _process_stt_result(self, result):
        """Process and display STT result."""
        self.stats['total_transcriptions'] += 1
        self.stats['total_processing_time'] += result['processing_time']

        timestamp_str = time.strftime('%H:%M:%S', time.localtime(result['timestamp']))

        if result['success'] and result['text']:
            self.stats['successful_transcriptions'] += 1
            print(f"\nSPEECH [{timestamp_str}] \"{result['text']}\" ({result['processing_time']:.2f}s)")
        elif result['success']:
            self.stats['empty_transcriptions'] += 1
            print(f"\nSILENT [{timestamp_str}] (no speech detected) ({result['processing_time']:.2f}s)")
        else:
            print(f"\nERROR [{timestamp_str}] Error: {result['error']} ({result['processing_time']:.2f}s)")

    def _update_continuous_display(self):
        """Update the continuous mode display."""
        # This could show real-time audio levels, queue status, etc.
        pass

    def _display_session_summary(self):
        """Display session statistics summary."""
        elapsed = time.time() - self.stats['start_time']
        print("SESSION SUMMARY:")
        print(f"Duration: {elapsed:.0f}s")
        print(f"Total Transcriptions: {self.stats['total_transcriptions']}")
        print(f"Successful: {self.stats['successful_transcriptions']}")
        print(f"Empty: {self.stats['empty_transcriptions']}")
        print(f"Errors: {self.stats['total_transcriptions'] - self.stats['successful_transcriptions'] - self.stats['empty_transcriptions']}")
        if self.stats['total_transcriptions'] > 0:
            print(f"Average Processing Time: {self.stats['total_processing_time'] / self.stats['total_transcriptions']:.2f}s")
            print(f"Success Rate: {(self.stats['successful_transcriptions'] / self.stats['total_transcriptions']) * 100:.1f}%")

    def adjust_vad_threshold(self):
        """Interactive VAD threshold adjustment."""
        print(f"\nCurrent VAD threshold: {self.config['vad']['energy_threshold']:.4f}")
        print("Suggested values:")
        print("  Quiet environment: 0.005")
        print("  Normal environment: 0.01")
        print("  Noisy environment: 0.02")

        try:
            new_threshold = input("Enter new threshold (or press Enter to keep current): ").strip()
            if new_threshold:
                threshold = float(new_threshold)
                if 0.001 <= threshold <= 0.1:
                    self.config['vad']['energy_threshold'] = threshold
                    self.vad = EnergyVAD(**self.config['vad'])  # Reinitialize VAD
                    print(f"[OK] VAD threshold updated to: {threshold:.4f}")
                else:
                    print("[WARNING] Threshold should be between 0.001 and 0.1")
        except ValueError:
            print("[WARNING] Invalid threshold value")

    def check_stt_server(self):
        """Check STT server status."""
        print("\nChecking STT server status...")
        try:
            # Check health endpoint
            import requests
            response = requests.get(f"{self.config['stt']['url']}/health", timeout=5)
            if response.status_code == 200:
                health = response.json()
                print(f"[OK] STT server is healthy")
                print(f"  Model: {health.get('model_size', 'unknown')}")
                print(f"  Device: {health.get('device', 'unknown')}")

                # Check stats if available
                stats_response = requests.get(f"{self.config['stt']['url']}/stats", timeout=5)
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

    def show_menu(self):
        """Display main menu."""
        self.clear_screen()
        self.display_header()
        self.display_stats()

        print("OPTIONS:")
        print("1. Test microphone levels")
        print("2. Test VAD detection")
        print("3. Start continuous STT")
        print("4. Adjust VAD threshold")
        print("5. Check STT server status")
        print("6. Show configuration")
        print("7. Exit")
        print()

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

    def run(self):
        """Run the interactive console."""
        print("Initializing STT Console...")
        self.check_stt_server()

        while True:
            self.show_menu()

            try:
                choice = input("Select option (1-7): ").strip()

                if choice == '1':
                    duration = input("Test duration (default 5s): ").strip()
                    duration = float(duration) if duration else 5.0
                    self.test_microphone(duration)
                    input("\nPress Enter to continue...")

                elif choice == '2':
                    duration = input("Test duration (default 10s): ").strip()
                    duration = float(duration) if duration else 10.0
                    self.test_vad(duration)
                    input("\nPress Enter to continue...")

                elif choice == '3':
                    self.continuous_stt()
                    input("\nPress Enter to continue...")

                elif choice == '4':
                    self.adjust_vad_threshold()
                    input("\nPress Enter to continue...")

                elif choice == '5':
                    self.check_stt_server()
                    input("\nPress Enter to continue...")

                elif choice == '6':
                    self.show_config()
                    input("\nPress Enter to continue...")

                elif choice == '7':
                    print("Goodbye!")
                    break

                else:
                    print("Invalid choice. Please select 1-7.")
                    time.sleep(1)

            except KeyboardInterrupt:
                print("\nGoodbye!")
                break
            except Exception as e:
                print(f"Error: {e}")
                input("\nPress Enter to continue...")

if __name__ == "__main__":
    console = STTConsole()
    console.run()