#!/usr/bin/env python3
"""
Script to list available audio input devices and help select the correct microphone.
"""

import sounddevice as sd
import sys

def list_audio_devices():
    """List all available audio input devices."""
    print("Available Audio Input Devices:")
    print("=" * 50)

    devices = sd.query_devices()
    input_devices = []

    for i, device in enumerate(devices):
        if device['max_input_channels'] > 0:  # Input device
            input_devices.append((i, device))
            status = " (DEFAULT)" if i == sd.default.device[0] else ""
            print(f"Device {i}: {device['name']}{status}")
            print(f"  Channels: {device['max_input_channels']} input")
            print(f"  Default Sample Rate: {device['default_samplerate']:.0f} Hz")
            print(f"  Host API: {sd.query_hostapis(device['hostapi'])['name']}")

            # Test supported sample rates
            supported_rates = []
            for rate in [8000, 16000, 22050, 44100, 48000]:
                try:
                    sd.check_input_settings(device=i, samplerate=rate)
                    supported_rates.append(rate)
                except:
                    pass
            print(f"  Supported rates: {supported_rates}")
            print()

    return input_devices

def find_lifecam_device(devices):
    """Find LifeCam device in the list."""
    lifecam_devices = []

    for device_id, device in devices:
        device_name = device['name'].lower()
        if 'lifecam' in device_name or 'life cam' in device_name:
            lifecam_devices.append((device_id, device))

    return lifecam_devices

def test_device(device_id, duration=2):
    """Test recording from a specific device."""
    try:
        print(f"Testing device {device_id} for {duration} seconds...")
        print("Speak into the microphone...")

        recording = sd.rec(
            int(duration * 16000),  # 16kHz sample rate
            samplerate=16000,
            channels=1,
            device=device_id,
            dtype='float32'
        )
        sd.wait()  # Wait for recording to complete

        # Calculate RMS to check if audio was captured
        import numpy as np
        rms = np.sqrt(np.mean(recording ** 2))

        print(f"Recording complete. RMS level: {rms:.6f}")
        if rms > 0.001:
            print("* Audio detected! This device appears to be working.")
        else:
            print("* Very low or no audio detected.")

        return True

    except Exception as e:
        print(f"* Error testing device: {e}")
        return False

def main():
    print("ChitChat - Audio Device Selection Tool")
    print("=" * 40)

    try:
        # List all devices
        input_devices = list_audio_devices()

        if not input_devices:
            print("No input devices found!")
            return

        # Look for LifeCam devices
        lifecam_devices = find_lifecam_device(input_devices)

        if lifecam_devices:
            print("LifeCam devices found:")
            print("-" * 25)
            for device_id, device in lifecam_devices:
                print(f"Device {device_id}: {device['name']}")
            print()

            # Auto-select first LifeCam device
            selected_device_id = lifecam_devices[0][0]
            selected_device = lifecam_devices[0][1]

            print(f"Auto-selecting LifeCam device {selected_device_id}: {selected_device['name']}")
            print()

            # Test the device
            if test_device(selected_device_id):
                print()
                print("Updating config.yaml with LifeCam device...")
                update_config(selected_device_id)
                print(f"* Configuration updated! Device {selected_device_id} is now selected.")

        else:
            print("No LifeCam devices found.")
            print("Available devices:")
            for device_id, device in input_devices:
                print(f"  {device_id}: {device['name']}")

            print()
            choice = input("Enter device ID to test (or 'q' to quit): ").strip()

            if choice.lower() != 'q':
                try:
                    device_id = int(choice)
                    if any(d[0] == device_id for d in input_devices):
                        if test_device(device_id):
                            update_choice = input(f"Use device {device_id}? (y/n): ").strip().lower()
                            if update_choice == 'y':
                                update_config(device_id)
                                print(f"* Configuration updated! Device {device_id} is now selected.")
                    else:
                        print("Invalid device ID.")
                except ValueError:
                    print("Invalid input.")

    except Exception as e:
        print(f"Error: {e}")
        import traceback
        traceback.print_exc()

def update_config(device_id):
    """Update config.yaml with the selected device."""
    import yaml

    try:
        # Read current config
        with open('config.yaml', 'r', encoding='utf-8') as f:
            config = yaml.safe_load(f)

        # Update device_index
        if 'audio_capture' not in config:
            config['audio_capture'] = {}

        config['audio_capture']['device_index'] = device_id

        # Write back to file
        with open('config.yaml', 'w', encoding='utf-8') as f:
            yaml.safe_dump(config, f, default_flow_style=False, sort_keys=False)

    except Exception as e:
        print(f"Error updating config: {e}")

if __name__ == '__main__':
    main()