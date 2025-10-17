#!/usr/bin/env python3
"""
STT Quick Test - Simple command-line interface for STT testing
No complex console, just direct function calls
"""

import subprocess
import sys
import time
import requests
import yaml
from pathlib import Path

def run_test(test_type, duration=5):
    """Run a specific test using the test_audio_stt.py script."""
    try:
        cmd = [sys.executable, "test_audio_stt.py", "--test", test_type, "--duration", str(duration)]
        print(f"Running: {' '.join(cmd)}")
        print("-" * 50)

        result = subprocess.run(cmd, capture_output=False, text=True)
        return result.returncode == 0
    except Exception as e:
        print(f"Error running test: {e}")
        return False

def check_stt_server():
    """Check STT server status."""
    print("Checking STT server status...")
    print("-" * 50)

    try:
        response = requests.get("http://127.0.0.1:8081/health", timeout=5)
        if response.status_code == 200:
            health = response.json()
            print(f"[OK] STT server is healthy")
            print(f"  Model: {health.get('model_size', 'unknown')}")
            print(f"  Device: {health.get('device', 'unknown')}")

            # Check stats
            try:
                stats_response = requests.get("http://127.0.0.1:8081/stats", timeout=5)
                if stats_response.status_code == 200:
                    stats = stats_response.json()
                    if 'gpu_stats' in stats:
                        gpu = stats['gpu_stats']
                        print(f"  GPU: {gpu.get('device_name', 'unknown')}")
                        print(f"  Memory: {gpu.get('memory_allocated', 0):.1f}GB allocated")
            except:
                pass

            return True
        else:
            print(f"[WARNING] STT server returned status {response.status_code}")
            return False
    except Exception as e:
        print(f"[ERROR] STT server check failed: {e}")
        print("\nTo start STT server:")
        print("  scripts\\start-stt-from-config.ps1")
        return False

def show_config():
    """Show current configuration."""
    print("Current Configuration:")
    print("-" * 50)

    try:
        with open("config.yaml", 'r') as f:
            config = yaml.safe_load(f)

        print("Audio:")
        audio = config.get('audio_capture', {})
        print(f"  Sample Rate: {audio.get('device_sample_rate')}Hz -> {audio.get('target_sample_rate')}Hz")
        print(f"  Device: {audio.get('device_index')}")

        print("\nVAD:")
        vad = config.get('vad', {})
        print(f"  Threshold: {vad.get('energy_threshold')}")
        print(f"  Min Speech: {vad.get('min_speech_ms')}ms")

        print("\nSTT:")
        stt = config.get('stt', {})
        print(f"  Model: {stt.get('model')}")
        print(f"  Device: {stt.get('device')}")
        print(f"  URL: {stt.get('url')}")

    except Exception as e:
        print(f"Error reading config: {e}")

def main():
    """Main function with simple menu."""
    print("=" * 60)
    print("                STT QUICK TEST")
    print("=" * 60)
    print()

    if len(sys.argv) > 1:
        # Command line mode
        command = sys.argv[1].lower()

        if command == "mic":
            print("Testing microphone (3 seconds)...")
            run_test("capture", 3)

        elif command == "stt":
            duration = int(sys.argv[2]) if len(sys.argv) > 2 else 5
            print(f"Testing STT ({duration} seconds)...")
            print("SPEAK INTO MICROPHONE WHEN RECORDING STARTS!")
            run_test("audio-stt", duration)

        elif command == "vad":
            duration = int(sys.argv[2]) if len(sys.argv) > 2 else 10
            print(f"Testing VAD ({duration} seconds)...")
            run_test("vad", duration)

        elif command == "server":
            check_stt_server()

        elif command == "config":
            show_config()

        else:
            print(f"Unknown command: {command}")
            print("Usage: python stt_quick_test.py [mic|stt|vad|server|config] [duration]")

    else:
        # Interactive mode
        print("Available tests:")
        print("1. mic     - Test microphone (3s)")
        print("2. stt     - Test STT with speech (5s)")
        print("3. vad     - Test VAD detection (10s)")
        print("4. server  - Check STT server status")
        print("5. config  - Show configuration")
        print()
        print("Usage examples:")
        print("  python stt_quick_test.py stt 5     # Test STT for 5 seconds")
        print("  python stt_quick_test.py mic       # Test microphone")
        print("  python stt_quick_test.py server    # Check server")

if __name__ == "__main__":
    main()