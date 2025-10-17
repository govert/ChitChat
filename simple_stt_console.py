#!/usr/bin/env python3
"""
Simple STT Console - Easy-to-use interface for STT testing
Uses the same patterns as test_audio_stt.py for reliability
"""

import asyncio
import time
import os
import sys
from pathlib import Path
import yaml

def clear_screen():
    os.system('cls' if os.name == 'nt' else 'clear')

def show_menu():
    clear_screen()
    print("=" * 70)
    print("                    STT TESTING CONSOLE")
    print("=" * 70)
    print()
    print("QUICK TESTS:")
    print("1. Test microphone (3 seconds)")
    print("2. Test STT with speech (5 seconds)")
    print("3. Test VAD detection (10 seconds)")
    print("4. Check STT server status")
    print("5. Show configuration")
    print("6. Exit")
    print()

async def test_microphone():
    """Test microphone capture."""
    print("\nTesting microphone for 3 seconds...")
    print("Speak into microphone to test audio capture")
    print("-" * 50)

    os.system('.venv\\Scripts\\python.exe test_audio_stt.py --test capture --duration 3')

async def test_stt():
    """Test STT with speech."""
    print("\nTesting STT for 5 seconds...")
    print("Speak clearly into microphone during recording")
    print("-" * 50)

    os.system('.venv\\Scripts\\python.exe test_audio_stt.py --test audio-stt --duration 5')

async def test_vad():
    """Test VAD detection."""
    print("\nTesting VAD for 10 seconds...")
    print("Speak to test voice activity detection")
    print("-" * 50)

    os.system('.venv\\Scripts\\python.exe test_audio_stt.py --test vad --duration 10')

async def check_server():
    """Check STT server status."""
    print("\nChecking STT server status...")
    print("-" * 50)

    try:
        import requests
        response = requests.get("http://127.0.0.1:8081/health", timeout=5)
        if response.status_code == 200:
            health = response.json()
            print(f"[OK] STT server is healthy")
            print(f"Model: {health.get('model_size', 'unknown')}")
            print(f"Device: {health.get('device', 'unknown')}")

            # Check stats
            stats_response = requests.get("http://127.0.0.1:8081/stats", timeout=5)
            if stats_response.status_code == 200:
                stats = stats_response.json()
                if 'gpu_stats' in stats:
                    gpu = stats['gpu_stats']
                    print(f"GPU: {gpu.get('device_name', 'unknown')}")
                    print(f"Memory: {gpu.get('memory_allocated', 0):.1f}GB allocated")
        else:
            print(f"[WARNING] STT server returned status {response.status_code}")
    except Exception as e:
        print(f"[ERROR] STT server check failed: {e}")
        print("Make sure STT server is running:")
        print("  scripts\\start-stt-from-config.ps1")

def show_config():
    """Show current configuration."""
    print("\nCurrent Configuration:")
    print("-" * 50)

    try:
        with open("config.yaml", 'r') as f:
            config = yaml.safe_load(f)

        print("Audio Capture:")
        audio_config = config.get('audio_capture', {})
        print(f"  Sample Rate: {audio_config.get('device_sample_rate')}Hz -> {audio_config.get('target_sample_rate')}Hz")
        print(f"  Device Index: {audio_config.get('device_index')}")

        print("\nVAD:")
        vad_config = config.get('vad', {})
        print(f"  Energy Threshold: {vad_config.get('energy_threshold')}")
        print(f"  Min Speech: {vad_config.get('min_speech_ms')}ms")
        print(f"  Max Speech: {vad_config.get('max_speech_ms')}ms")

        print("\nSTT:")
        stt_config = config.get('stt', {})
        print(f"  Model: {stt_config.get('model')}")
        print(f"  Device: {stt_config.get('device')}")
        print(f"  URL: {stt_config.get('url')}")

    except Exception as e:
        print(f"Error reading config: {e}")

async def main():
    """Main console loop."""
    while True:
        show_menu()

        try:
            choice = input("Select option (1-6): ").strip()

            if choice == '1':
                await test_microphone()
                input("\nPress Enter to continue...")

            elif choice == '2':
                await test_stt()
                input("\nPress Enter to continue...")

            elif choice == '3':
                await test_vad()
                input("\nPress Enter to continue...")

            elif choice == '4':
                await check_server()
                input("\nPress Enter to continue...")

            elif choice == '5':
                show_config()
                input("\nPress Enter to continue...")

            elif choice == '6':
                print("Goodbye!")
                break

            else:
                print("Invalid choice. Please select 1-6.")
                time.sleep(1)

        except KeyboardInterrupt:
            print("\nGoodbye!")
            break
        except Exception as e:
            print(f"Error: {e}")
            input("\nPress Enter to continue...")

if __name__ == "__main__":
    asyncio.run(main())