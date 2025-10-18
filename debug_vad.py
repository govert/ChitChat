#!/usr/bin/env python3
"""
VAD Debug Tool - Diagnose voice activity detection issues
Shows real-time audio levels and VAD decisions
"""

import asyncio
import numpy as np
import time
import yaml
from orchestrator.audio import AudioSource
from orchestrator.vad import EnergyVAD

class VADDebugger:
    def __init__(self, config_file: str = "config.yaml"):
        with open(config_file, 'r') as f:
            self.config = yaml.safe_load(f)

        # Initialize components
        audio_config = self.config['audio_capture'].copy()
        audio_config.pop('format', None)
        audio_config.pop('record_timeout_s', None)

        self.audio_source = AudioSource(**audio_config)
        self.vad = EnergyVAD(
            threshold=self.config['vad']['energy_threshold'],
            min_silence_ms=self.config['vad']['min_silence_ms'],
            min_speech_ms=self.config['vad']['min_speech_ms'],
            max_speech_ms=self.config['vad']['max_speech_ms'],
            pre_speech_ms=self.config['vad']['pre_speech_ms'],
            post_speech_ms=self.config['vad']['post_speech_ms']
        )

        self.running = False
        self.max_energy = 0
        self.min_energy = float('inf')

    def display_levels(self, energy: float, is_speech: bool):
        """Display audio levels with visual bar."""
        # Update min/max
        self.max_energy = max(self.max_energy, energy)
        self.min_energy = min(self.min_energy, energy)

        # Create visual bar (scale energy for display)
        bar_length = min(50, int(energy * 2000))  # Scale for visibility
        threshold_pos = int(self.config['vad']['energy_threshold'] * 2000)

        # Create bar
        bar = ""
        for i in range(50):
            if i < bar_length:
                bar += "█" if is_speech else "░"
            elif i == threshold_pos:
                bar += "|"
            else:
                bar += " "

        status = "SPEECH" if is_speech else "silence"
        print(f"\r[{bar}] {energy:.5f} ({status}) | Min: {self.min_energy:.5f} Max: {self.max_energy:.5f} Thresh: {self.config['vad']['energy_threshold']:.5f}     ", end="", flush=True)

    async def debug_vad(self, duration: float = 30.0):
        """Debug VAD with real-time feedback."""
        print(f"=== VAD Debug Tool ===")
        print(f"Duration: {duration}s")
        print(f"Current threshold: {self.config['vad']['energy_threshold']:.5f}")
        print(f"Speak into microphone to see audio levels...")
        print(f"[████████████████████████████████████████████████] = Audio Level")
        print(f"                                                |  = VAD Threshold")
        print()

        self.running = True

        try:
            async for audio_chunk in self.audio_source.stream():
                if not self.running:
                    break

                # Calculate energy
                energy = self.vad.calculate_energy(audio_chunk)
                is_speech = energy > self.vad.threshold

                # Display levels
                self.display_levels(energy, is_speech)

                # Check if we should stop
                if hasattr(self, 'start_time'):
                    if time.time() - self.start_time > duration:
                        break
                else:
                    self.start_time = time.time()

        except KeyboardInterrupt:
            pass
        finally:
            self.running = False
            print(f"\n\n=== Debug Summary ===")
            print(f"Energy range: {self.min_energy:.5f} - {self.max_energy:.5f}")
            print(f"Current threshold: {self.config['vad']['energy_threshold']:.5f}")

            if self.max_energy > 0:
                if self.max_energy < self.config['vad']['energy_threshold']:
                    suggested = self.max_energy * 0.7
                    print(f"❌ Threshold too high! Suggested: {suggested:.5f}")
                    print(f"   Try: python debug_vad.py --threshold {suggested:.5f}")
                elif self.max_energy > self.config['vad']['energy_threshold'] * 2:
                    print(f"✓ Threshold should work, but you may want to speak louder")
                else:
                    print(f"✓ Threshold looks good")

async def main():
    import argparse

    parser = argparse.ArgumentParser(description="Debug VAD settings")
    parser.add_argument("--duration", type=float, default=30.0, help="Debug duration in seconds")
    parser.add_argument("--threshold", type=float, help="Override VAD threshold for testing")

    args = parser.parse_args()

    debugger = VADDebugger()

    # Override threshold if specified
    if args.threshold:
        debugger.config['vad']['energy_threshold'] = args.threshold
        debugger.vad.threshold = args.threshold
        print(f"Using threshold override: {args.threshold:.5f}")

    await debugger.debug_vad(args.duration)

if __name__ == "__main__":
    asyncio.run(main())