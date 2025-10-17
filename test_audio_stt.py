#!/usr/bin/env python3
"""
Test script for audio capture and STT workflow.
Provides configurable parameters for experimentation.
"""

import asyncio
import argparse
import yaml
import time
import sys
from pathlib import Path

from orchestrator.audio import AudioSource, AudioBuffer
from orchestrator.vad import EnergyVAD, StreamingVAD
from orchestrator.stt_client import STTClient, STTLogger


async def test_audio_capture_only(config: dict, duration: float = 5.0):
    """Test basic audio capture and save to file."""
    print(f"Testing audio capture for {duration} seconds...")

    audio_config = config['audio_capture']
    audio_source = AudioSource(
        device_sample_rate=audio_config['device_sample_rate'],
        target_sample_rate=audio_config['target_sample_rate'],
        chunk_ms=audio_config['chunk_ms'],
        channels=audio_config['channels'],
        device_index=audio_config.get('device_index'),
        output_dir=audio_config['output_dir']
    )

    # Record to file
    timestamp = int(time.time())
    filename = f"test_recording_{timestamp}.wav"

    print("Recording... (speak into microphone)")
    audio_file = await audio_source.record_to_file(filename, duration)
    print(f"Audio saved to: {audio_file}")

    return audio_file


async def test_vad_processing(config: dict, duration: float = 10.0):
    """Test VAD processing with real-time audio."""
    print(f"Testing VAD processing for {duration} seconds...")

    audio_config = config['audio_capture']
    vad_config = config['vad']

    audio_source = AudioSource(
        device_sample_rate=audio_config['device_sample_rate'],
        target_sample_rate=audio_config['target_sample_rate'],
        chunk_ms=audio_config['chunk_ms'],
        channels=audio_config['channels'],
        device_index=audio_config.get('device_index'),
        output_dir=audio_config['output_dir']
    )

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

    audio_buffer = AudioBuffer(sample_rate=audio_config['target_sample_rate'])

    print("Listening for speech events... (speak to test VAD)")
    print("VAD Events:")

    start_time = time.time()

    async def audio_stream():
        async for chunk in audio_source.stream():
            yield chunk
            if time.time() - start_time > duration:
                break

    async for vad_event in vad.process_stream(audio_stream()):
        print(f"  {vad_event['type']}: {vad_event['start_ms']}ms - {vad_event['end_ms']}ms")

        if vad_event['type'] == 'speech_end':
            # Save speech segment to file
            timestamp = int(time.time())
            segment_file = Path(audio_config['output_dir']) / f"speech_segment_{timestamp}.wav"
            # Note: In a full implementation, we'd extract the actual audio segment
            print(f"  Would save speech segment to: {segment_file}")


async def test_stt_transcription(config: dict, audio_file: str = None):
    """Test STT transcription with an audio file."""
    print("* Starting STT Transcription Test")
    print("=" * 50)

    stt_config = config['stt']
    stt_client = STTClient(
        base_url=stt_config['url'],
        enable_console=True,
        enable_logging=True
    )

    # Check STT server health first
    if not await stt_client.health_check():
        print("\n* STT server is not available - transcription will fail")
        print("* To start the mock STT server, run:")
        print("   python mock_stt_server.py")
        print()

    if audio_file and Path(audio_file).exists():
        print(f"\n* Processing audio file: {Path(audio_file).name}")
        print("-" * 30)

        transcription = await stt_client.transcribe_file(audio_file)

        print("\n* Session Summary:")
        stt_client.print_session_stats()

        return transcription
    else:
        print("* No audio file provided or file doesn't exist")
        return None


async def test_audio_capture_and_stt(config: dict, duration: float = 5.0):
    """Test complete audio capture → STT workflow."""
    print("* Starting Audio Capture -> STT Test")
    print("=" * 50)

    # First, capture audio
    print(f"* Recording audio for {duration} seconds...")
    audio_file = await test_audio_capture_only(config, duration)

    if audio_file:
        print(f"\n* Audio captured: {Path(audio_file).name}")
        print("\n* Starting STT transcription...")

        # Then transcribe it
        transcription = await test_stt_transcription(config, audio_file)

        if transcription:
            print(f"\n* Complete workflow successful!")
            print(f"* Audio: {audio_file}")
            print(f"* Text: \"{transcription}\"")
        else:
            print(f"\n* STT transcription failed")

        return audio_file, transcription
    else:
        print("* Audio capture failed")
        return None, None


async def test_full_pipeline(config: dict, duration: float = 10.0):
    """Test the complete audio capture + VAD + STT pipeline."""
    print(f"Testing full pipeline for {duration} seconds...")

    audio_config = config['audio_capture']
    vad_config = config['vad']
    stt_config = config['stt']

    # Initialize components
    audio_source = AudioSource(
        device_sample_rate=audio_config['device_sample_rate'],
        target_sample_rate=audio_config['target_sample_rate'],
        chunk_ms=audio_config['chunk_ms'],
        channels=audio_config['channels'],
        device_index=audio_config.get('device_index'),
        output_dir=audio_config['output_dir']
    )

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

    stt_client = STTClient(stt_config['url'])
    stt_logger = STTLogger()
    audio_buffer = AudioBuffer(sample_rate=audio_config['target_sample_rate'])

    print("Starting full pipeline test...")
    print("Speak into the microphone to test the complete workflow")

    start_time = time.time()
    speech_segments = []

    async def audio_stream():
        chunk_count = 0
        async for chunk in audio_source.stream():
            audio_buffer.add_chunk(chunk, time.time())
            yield chunk
            chunk_count += 1
            if time.time() - start_time > duration:
                break

    async for vad_event in vad.process_stream(audio_stream()):
        print(f"VAD Event: {vad_event['type']} at {vad_event['start_ms']}ms")

        if vad_event['type'] == 'speech_end':
            # Save the speech segment
            timestamp = int(time.time())
            segment_file = f"speech_{timestamp}.wav"
            segment_path = Path(audio_config['output_dir']) / segment_file

            # Extract and save audio segment
            segment_data = audio_buffer.get_segment(
                vad_event['start_ms'],
                vad_event['end_ms']
            )

            if len(segment_data) > 0:
                audio_buffer.save_to_file(str(segment_path), audio_config['channels'])
                print(f"Saved speech segment: {segment_path}")

                # Transcribe the segment
                transcription = await stt_client.transcribe_file(str(segment_path))
                print(f"Transcription: '{transcription}'")

                # Log the result
                stt_logger.log_result(str(segment_path), transcription)

                speech_segments.append({
                    'file': str(segment_path),
                    'transcription': transcription,
                    'start_ms': vad_event['start_ms'],
                    'end_ms': vad_event['end_ms']
                })

    print(f"\nProcessed {len(speech_segments)} speech segments")
    for i, segment in enumerate(speech_segments, 1):
        print(f"  {i}. {segment['transcription']} ({segment['file']})")


def load_config(config_path: str):
    """Load configuration from YAML file."""
    with open(config_path, 'r', encoding='utf-8') as f:
        return yaml.safe_load(f)


def print_current_config(config: dict):
    """Print current configuration for easy parameter adjustment."""
    print("\nCurrent Configuration:")
    print("======================")

    print("\nAudio Capture:")
    for key, value in config['audio_capture'].items():
        print(f"  {key}: {value}")

    print("\nVAD Parameters:")
    for key, value in config['vad'].items():
        print(f"  {key}: {value}")

    print("\nSTT Settings:")
    for key, value in config['stt'].items():
        print(f"  {key}: {value}")
    print()


async def main():
    parser = argparse.ArgumentParser(description="Test audio capture and STT workflow")
    parser.add_argument('--config', default='config.yaml', help='Config file path')
    parser.add_argument('--test', choices=['capture', 'vad', 'stt', 'audio-stt', 'full'],
                       default='full', help='Test mode')
    parser.add_argument('--duration', type=float, default=10.0,
                       help='Test duration in seconds')
    parser.add_argument('--audio-file', help='Audio file for STT testing')
    parser.add_argument('--show-config', action='store_true',
                       help='Show current configuration')

    args = parser.parse_args()

    # Load configuration
    try:
        config = load_config(args.config)
    except FileNotFoundError:
        print(f"Config file not found: {args.config}")
        sys.exit(1)
    except Exception as e:
        print(f"Error loading config: {e}")
        sys.exit(1)

    if args.show_config:
        print_current_config(config)
        return

    print(f"Starting {args.test} test...")

    try:
        if args.test == 'capture':
            audio_file = await test_audio_capture_only(config, args.duration)
            print(f"Test complete. Audio file: {audio_file}")

        elif args.test == 'vad':
            await test_vad_processing(config, args.duration)
            print("VAD test complete.")

        elif args.test == 'stt':
            if args.audio_file:
                await test_stt_transcription(config, args.audio_file)
            else:
                # First capture audio, then transcribe
                audio_file = await test_audio_capture_only(config, args.duration)
                await test_stt_transcription(config, audio_file)
            print("STT test complete.")

        elif args.test == 'audio-stt':
            await test_audio_capture_and_stt(config, args.duration)
            print("Audio -> STT workflow test complete.")

        elif args.test == 'full':
            await test_full_pipeline(config, args.duration)
            print("Full pipeline test complete.")

    except KeyboardInterrupt:
        print("\nTest interrupted by user")
    except Exception as e:
        print(f"Test failed with error: {e}")
        import traceback
        traceback.print_exc()


if __name__ == '__main__':
    # Ensure event loop policy is set for Windows
    if sys.platform == 'win32':
        asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

    asyncio.run(main())