#!/usr/bin/env python3
"""
Simple VAD Test - Check if microphone is working and what energy levels we're getting
"""

import asyncio
import numpy as np
import time
import yaml
from orchestrator.audio import AudioSource
from orchestrator.vad import EnergyVAD

async def test_vad_simple():
    # Load config
    with open("config.yaml", 'r') as f:
        config = yaml.safe_load(f)

    # Initialize audio
    audio_config = config['audio_capture'].copy()
    audio_config.pop('format', None)
    audio_config.pop('record_timeout_s', None)

    audio_source = AudioSource(**audio_config)
    vad = EnergyVAD(threshold=config['vad']['energy_threshold'])

    print("=== Simple VAD Test ===")
    print(f"VAD threshold: {config['vad']['energy_threshold']:.5f}")
    print("Testing for 10 seconds...")
    print("SPEAK INTO MICROPHONE NOW!")
    print()

    max_energy = 0
    min_energy = float('inf')
    speech_count = 0
    sample_count = 0

    try:
        start_time = time.time()
        async for audio_chunk in audio_source.stream():
            sample_count += 1

            # Calculate energy
            energy = vad.calculate_energy(audio_chunk)
            is_speech = energy > vad.threshold

            # Track min/max
            max_energy = max(max_energy, energy)
            min_energy = min(min_energy, energy)

            if is_speech:
                speech_count += 1
                print(f"[{sample_count:4d}] SPEECH detected! Energy: {energy:.6f}")
            else:
                # Only print every 10th silence sample to avoid spam
                if sample_count % 10 == 0:
                    print(f"[{sample_count:4d}] silence... Energy: {energy:.6f}")

            # Stop after 10 seconds
            if time.time() - start_time > 10:
                break

    except KeyboardInterrupt:
        pass

    print("\n=== Results ===")
    print(f"Samples processed: {sample_count}")
    print(f"Speech detections: {speech_count}")
    print(f"Energy range: {min_energy:.6f} to {max_energy:.6f}")
    print(f"Current threshold: {config['vad']['energy_threshold']:.6f}")

    if speech_count == 0:
        print("\n❌ NO SPEECH DETECTED!")
        if max_energy < config['vad']['energy_threshold']:
            suggested = max_energy * 0.5
            print(f"   Problem: Threshold too high")
            print(f"   Max energy seen: {max_energy:.6f}")
            print(f"   Suggested threshold: {suggested:.6f}")
            print(f"   Try speaking louder or closer to microphone")
        else:
            print(f"   Energy levels look OK, try speaking during the test")
    else:
        print(f"✓ Speech detected {speech_count} times")
        print("VAD is working!")

if __name__ == "__main__":
    asyncio.run(test_vad_simple())