#!/usr/bin/env python3
"""
Quick test script for the working STT console
Tests each function programmatically
"""

import asyncio
import sys

# Set event loop policy for Windows
if sys.platform == 'win32':
    asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

from working_stt_console import WorkingSTTConsole

async def test_all_functions():
    """Test all console functions."""
    console = WorkingSTTConsole()

    print("=" * 80)
    print("TESTING ALL CONSOLE FUNCTIONS")
    print("=" * 80)

    # Test 1: Check STT server
    print("\n[TEST 1] Checking STT server status...")
    await console.check_stt_server()

    # Test 2: Show configuration
    print("\n[TEST 2] Showing configuration...")
    console.show_config()

    # Test 3: Test microphone (short duration)
    print("\n[TEST 3] Testing microphone for 3 seconds...")
    print("Speak into the microphone to see audio levels!")
    await console.test_microphone(duration=3)

    # Test 4: Test VAD
    print("\n[TEST 4] Testing VAD for 5 seconds...")
    print("Speak to test voice activity detection!")
    await console.test_vad(duration=5)

    # Test 5: Continuous STT (short test)
    print("\n[TEST 5] Testing continuous STT for 10 seconds...")
    print("Speak to test the full pipeline!")
    await console.continuous_stt(duration=10)

    print("\n" + "=" * 80)
    print("ALL TESTS COMPLETED!")
    print("=" * 80)
    console.display_stats()

if __name__ == "__main__":
    asyncio.run(test_all_functions())
