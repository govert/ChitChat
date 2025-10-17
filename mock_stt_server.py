#!/usr/bin/env python3
"""
Mock STT server for testing ChitChat pipeline.
Simulates faster-whisper server behavior for development.
"""

import asyncio
import time
import json
import wave
import tempfile
from pathlib import Path
from fastapi import FastAPI, File, UploadFile, HTTPException
from fastapi.responses import JSONResponse
import uvicorn

app = FastAPI(title="Mock STT Server", description="Mock faster-whisper server for testing")

# Mock transcription responses for testing
MOCK_RESPONSES = [
    "Hello, this is a test of the speech recognition system.",
    "The quick brown fox jumps over the lazy dog.",
    "Testing one two three four five.",
    "This is working great for speech to text conversion.",
    "ChitChat pipeline is functioning correctly.",
    "Voice activity detection is working as expected.",
    "Sample rate conversion from 48 kilohertz to 16 kilohertz is successful.",
    "Real time audio capture with lifecycle integration complete.",
]

response_index = 0

def analyze_audio_file(file_path: str) -> dict:
    """Analyze audio file and return mock transcription based on duration."""
    global response_index

    try:
        # Read the WAV file to get duration
        with wave.open(file_path, 'rb') as wav_file:
            frames = wav_file.getnframes()
            sample_rate = wav_file.getframerate()
            duration = frames / sample_rate

        # Simulate processing delay based on audio duration
        processing_time = min(duration * 0.1, 0.5)  # 10% of audio duration, max 0.5s

        # Select mock response (cycle through them)
        response_text = MOCK_RESPONSES[response_index % len(MOCK_RESPONSES)]
        response_index += 1

        return {
            "text": response_text,
            "duration": duration,
            "processing_time": processing_time,
            "segments": [
                {
                    "start": 0.0,
                    "end": duration,
                    "text": response_text,
                    "confidence": 0.95
                }
            ]
        }

    except Exception as e:
        return {
            "text": f"Error processing audio: {str(e)}",
            "duration": 0.0,
            "processing_time": 0.1,
            "segments": []
        }

@app.get("/")
async def root():
    """Root endpoint with server info."""
    return {
        "name": "Mock STT Server",
        "version": "1.0.0",
        "status": "running",
        "description": "Mock faster-whisper server for ChitChat testing"
    }

@app.get("/health")
async def health():
    """Health check endpoint."""
    return {"status": "healthy", "timestamp": time.time()}

@app.post("/transcribe")
async def transcribe_audio(audio: UploadFile = File(...)):
    """
    Transcribe uploaded audio file.
    Compatible with faster-whisper server API.
    """
    try:
        # Validate file type
        if not audio.content_type or not audio.content_type.startswith('audio/'):
            raise HTTPException(status_code=400, detail="Invalid audio file type")

        # Save uploaded file temporarily
        with tempfile.NamedTemporaryFile(suffix='.wav', delete=False) as temp_file:
            content = await audio.read()
            temp_file.write(content)
            temp_file_path = temp_file.name

        # Analyze the audio file
        analysis = analyze_audio_file(temp_file_path)

        # Simulate processing delay
        await asyncio.sleep(analysis["processing_time"])

        # Clean up temp file
        Path(temp_file_path).unlink(missing_ok=True)

        # Return transcription result
        result = {
            "text": analysis["text"],
            "language": "en",
            "duration": analysis["duration"],
            "segments": analysis["segments"]
        }

        print(f"STT Mock: Transcribed {analysis['duration']:.2f}s audio -> '{analysis['text']}'")

        return JSONResponse(content=result)

    except Exception as e:
        print(f"STT Mock Error: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Transcription failed: {str(e)}")

@app.get("/models")
async def list_models():
    """List available models (mock)."""
    return {
        "models": [
            {
                "name": "medium",
                "language": "en",
                "size": "769 MB",
                "parameters": "769M"
            }
        ]
    }

if __name__ == "__main__":
    print("* Starting Mock STT Server...")
    print("* Server will be available at: http://127.0.0.1:8081")
    print("* Endpoints:")
    print("   GET  /health        - Health check")
    print("   POST /transcribe    - Transcribe audio")
    print("   GET  /models        - List models")
    print("* Press Ctrl+C to stop")
    print()

    uvicorn.run(
        app,
        host="127.0.0.1",
        port=8081,
        log_level="info",
        access_log=True
    )