#!/usr/bin/env python3
"""
Live STT Console - Real-time speech-to-text testing interface
Interactive console for testing microphone -> STT workflow
"""

import asyncio
import time
import threading
from pathlib import Path
from orchestrator.audio import AudioSource
from orchestrator.vad import VoiceActivityDetector
from orchestrator.stt_client import STTClient
import yaml

class LiveSTTConsole:
    def __init__(self, config_file: str = "config.yaml"):
        # Load configuration
        with open(config_file, 'r') as f:
            self.config = yaml.safe_load(f)

        # Initialize components
        self.audio_source = AudioSource(**self.config['audio_capture'])
        self.vad = VoiceActivityDetector(**self.config['vad'])
        self.stt = STTClient(
            base_url=self.config['stt']['url'],
            enable_console=True,
            enable_logging=True
        )

        self.running = False
        self.audio_thread = None

    def display_config(self):
        """Display current configuration."""
        print("=== Live STT Console Configuration ===")
        print(f"Audio Device: {self.config['audio_capture']['device_index']}")
        print(f"Sample Rate: {self.config['audio_capture']['device_sample_rate']} -> {self.config['audio_capture']['target_sample_rate']}Hz")
        print(f"VAD Energy Threshold: {self.config['vad']['energy_threshold']}")
        print(f"STT Server: {self.config['stt']['url']}")
        print(f"STT Model: {self.config['stt']['model']}")
        print("=====================================")
        print()

    def test_microphone(self, duration: float = 3.0):
        """Test microphone capture."""
        print(f"* Testing microphone for {duration}s...")
        print("  (Speak into microphone to test audio levels)")

        # Capture audio and check levels
        frames = []

        def audio_callback(data):
            frames.append(data)
            # Calculate RMS energy for real-time feedback
            import numpy as np
            rms = np.sqrt(np.mean(data.astype(np.float32)**2))
            bar_length = min(50, int(rms * 1000))  # Scale for display
            bar = "█" * bar_length + "░" * (50 - bar_length)
            print(f"\r  Audio Level: [{bar}] RMS: {rms:.4f}", end="", flush=True)

        self.audio_source.start_capture(duration, audio_callback)
        print()  # New line after progress bar

        if frames:
            import numpy as np
            all_audio = np.concatenate(frames)
            max_rms = np.sqrt(np.mean(all_audio.astype(np.float32)**2))
            print(f"  Max RMS Energy: {max_rms:.4f}")
            print(f"  VAD Threshold: {self.config['vad']['energy_threshold']}")

            if max_rms > self.config['vad']['energy_threshold']:
                print("  ✓ Audio levels look good for VAD detection")
            else:
                print("  ⚠ Audio levels may be too low for VAD detection")
                print(f"    Consider lowering VAD threshold to: {max_rms * 0.5:.4f}")

    def test_vad(self, duration: float = 10.0):
        """Test VAD with live feedback."""
        print(f"* Testing VAD for {duration}s...")
        print("  (Speak to test voice activity detection)")

        speech_count = 0

        def speech_detected(audio_data):
            nonlocal speech_count
            speech_count += 1
            print(f"  [{time.strftime('%H:%M:%S')}] Speech detected #{speech_count} ({len(audio_data)/16000:.1f}s)")

        self.vad.start_processing(self.audio_source, duration, speech_detected)

        print(f"  Total speech segments detected: {speech_count}")

    def start_live_stt(self):
        """Start live STT processing."""
        self.running = True
        print("=== Live STT Started ===")
        print("Speak into microphone... (Press Ctrl+C to stop)")
        print()

        def process_speech(audio_data):
            if not self.running:
                return

            # Save audio temporarily
            timestamp = int(time.time())
            audio_file = f"recordings/live_stt_{timestamp}.wav"

            # Save audio
            import soundfile as sf
            sf.write(audio_file, audio_data, 16000)

            # Transcribe
            try:
                result = self.stt.transcribe_file(audio_file)
                if result and result.get('text', '').strip():
                    text = result['text'].strip()
                    processing_time = result.get('processing_time', 0)
                    print(f"[{time.strftime('%H:%M:%S')}] \"{text}\" ({processing_time:.2f}s)")
                else:
                    print(f"[{time.strftime('%H:%M:%S')}] (no speech detected)")

                # Clean up temp file
                Path(audio_file).unlink(missing_ok=True)

            except Exception as e:
                print(f"[{time.strftime('%H:%M:%S')}] STT error: {e}")

        try:
            # Start VAD processing in a separate thread
            self.audio_thread = threading.Thread(
                target=self.vad.start_processing,
                args=(self.audio_source, float('inf'), process_speech),
                daemon=True
            )
            self.audio_thread.start()

            # Keep main thread alive
            while self.running:
                time.sleep(0.1)

        except KeyboardInterrupt:
            print("\n* Stopping live STT...")
            self.running = False

        print("=== Live STT Stopped ===")

    def run_interactive(self):
        """Run interactive console."""
        self.display_config()

        while True:
            print("\n=== Live STT Console ===")
            print("1. Test microphone levels")
            print("2. Test VAD detection")
            print("3. Start live STT")
            print("4. Show configuration")
            print("5. Exit")

            try:
                choice = input("\nSelect option (1-5): ").strip()

                if choice == '1':
                    duration = input("Test duration (default 3s): ").strip()
                    duration = float(duration) if duration else 3.0
                    self.test_microphone(duration)

                elif choice == '2':
                    duration = input("Test duration (default 10s): ").strip()
                    duration = float(duration) if duration else 10.0
                    self.test_vad(duration)

                elif choice == '3':
                    self.start_live_stt()

                elif choice == '4':
                    self.display_config()

                elif choice == '5':
                    print("Goodbye!")
                    break

                else:
                    print("Invalid choice. Please select 1-5.")

            except KeyboardInterrupt:
                print("\nGoodbye!")
                break
            except Exception as e:
                print(f"Error: {e}")

if __name__ == "__main__":
    console = LiveSTTConsole()
    console.run_interactive()