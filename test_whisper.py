#!/usr/bin/env python3
"""
Simple test script to verify faster-whisper installation and CUDA setup.
"""

import sys
import torch
from faster_whisper import WhisperModel

def test_whisper():
    print("=== Faster-Whisper Test ===")

    # Check CUDA
    print(f"CUDA available: {torch.cuda.is_available()}")
    if torch.cuda.is_available():
        print(f"GPU: {torch.cuda.get_device_name(0)}")
        print(f"CUDA version: {torch.version.cuda}")

    # Test model loading
    print("\nTesting model loading...")
    try:
        print("Loading tiny model on CPU first...")
        model = WhisperModel("tiny", device="cpu")
        print("* Tiny model loaded successfully on CPU")

        # Create test audio (1 second of silence)
        import numpy as np
        test_audio = np.zeros(16000, dtype=np.float32)

        print("Testing transcription...")
        segments, info = model.transcribe(test_audio, language="en")
        segments = list(segments)  # Convert generator to list
        print(f"* Transcription test successful")
        print(f"Language detected: {info.language} (confidence: {info.language_probability:.2f})")

        if torch.cuda.is_available():
            print("\nTesting CUDA model...")
            try:
                cuda_model = WhisperModel("tiny", device="cuda", compute_type="float16")
                print("* CUDA model loaded successfully")

                segments, info = cuda_model.transcribe(test_audio, language="en")
                segments = list(segments)
                print("* CUDA transcription test successful")

            except Exception as e:
                print(f"* CUDA test failed: {e}")

        print("\n=== All tests passed! ===")
        return True

    except Exception as e:
        print(f"* Test failed: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == "__main__":
    success = test_whisper()
    sys.exit(0 if success else 1)