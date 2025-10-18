#!/usr/bin/env python3
"""
Optimized STT Server - Enhanced faster-whisper server for real-time applications
Includes fastest recognition modes and streaming optimizations
"""

import asyncio
import time
import json
import tempfile
import os
from pathlib import Path
from typing import Optional, Dict, Any
from contextlib import asynccontextmanager

from fastapi import FastAPI, File, UploadFile, HTTPException, Depends, Query
from fastapi.responses import JSONResponse
import uvicorn
from faster_whisper import WhisperModel
import torch
import numpy as np

# Global model instance and configuration
whisper_model: Optional[WhisperModel] = None
model_config: Dict[str, Any] = {}

# Recognition mode presets for different use cases
RECOGNITION_MODES = {
    "realtime": {
        "beam_size": 1,
        "best_of": 1,
        "temperature": 0.0,
        "condition_on_previous_text": False,
        "vad_filter": True,
        "vad_parameters": {"min_silence_duration_ms": 200},
        "word_timestamps": False,
        "prepend_punctuations": "",
        "append_punctuations": ""
    },
    "fast": {
        "beam_size": 1,
        "best_of": 1,
        "temperature": 0.0,
        "condition_on_previous_text": False,
        "vad_filter": True,
        "vad_parameters": {"min_silence_duration_ms": 300},
        "word_timestamps": False
    },
    "balanced": {
        "beam_size": 2,
        "best_of": 2,
        "temperature": 0.0,
        "condition_on_previous_text": True,
        "vad_filter": True,
        "vad_parameters": {"min_silence_duration_ms": 500},
        "word_timestamps": False
    },
    "accurate": {
        "beam_size": 5,
        "best_of": 5,
        "temperature": [0.0, 0.2, 0.4, 0.6, 0.8],
        "condition_on_previous_text": True,
        "vad_filter": True,
        "vad_parameters": {"min_silence_duration_ms": 500},
        "word_timestamps": True
    }
}

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage model lifecycle with optimizations."""
    global whisper_model, model_config

    print("* Initializing optimized faster-whisper STT server...")

    # Load configuration with optimizations
    model_config = {
        "model_size": os.getenv("WHISPER_MODEL", "tiny"),
        "device": os.getenv("WHISPER_DEVICE", "cuda"),
        "compute_type": os.getenv("WHISPER_COMPUTE_TYPE", "float16"),
        "default_mode": os.getenv("WHISPER_MODE", "realtime"),
    }

    print(f"* Model config: {model_config}")
    print(f"* Default recognition mode: {model_config['default_mode']}")

    try:
        # Check CUDA availability
        if model_config["device"] == "cuda":
            if torch.cuda.is_available():
                gpu_name = torch.cuda.get_device_name(0)
                gpu_memory = torch.cuda.get_device_properties(0).total_memory / 1024**3
                print(f"* GPU detected: {gpu_name} ({gpu_memory:.1f}GB)")
            else:
                print("* CUDA requested but not available, falling back to CPU")
                model_config["device"] = "cpu"
                model_config["compute_type"] = "int8"

        # Load the model with optimizations
        print(f"* Loading {model_config['model_size']} model on {model_config['device']}...")
        start_time = time.time()

        model_params = {
            "device": model_config["device"],
            "compute_type": model_config["compute_type"]
        }

        whisper_model = WhisperModel(
            model_config["model_size"],
            **model_params
        )

        load_time = time.time() - start_time
        print(f"* Model loaded successfully in {load_time:.2f}s")

        # Optimized warmup with fastest settings
        print("* Warming up model with realtime mode...")
        try:
            warmup_audio = np.zeros(8000, dtype=np.float32)  # 0.5 second at 16kHz
            warmup_params = RECOGNITION_MODES["realtime"].copy()
            list(whisper_model.transcribe(warmup_audio, language="en", **warmup_params))
            print("* Model warmup complete")
        except Exception as e:
            print(f"* Model warmup failed: {e}")

    except Exception as e:
        print(f"* Error loading model: {e}")
        whisper_model = None
        raise

    yield

    # Cleanup
    print("* Shutting down optimized STT server...")
    whisper_model = None

app = FastAPI(
    title="Optimized Faster-Whisper STT Server",
    description="Real-time optimized speech-to-text server with recognition modes",
    version="2.0.0",
    lifespan=lifespan
)

def get_model() -> WhisperModel:
    """Dependency to get the loaded model."""
    if whisper_model is None:
        raise HTTPException(status_code=503, detail="Model not loaded")
    return whisper_model

@app.get("/")
async def root():
    """Root endpoint with server info."""
    return {
        "name": "Optimized Faster-Whisper STT Server",
        "version": "2.0.0",
        "status": "running",
        "model_config": model_config,
        "model_loaded": whisper_model is not None,
        "available_modes": list(RECOGNITION_MODES.keys()),
        "default_mode": model_config.get("default_mode", "realtime")
    }

@app.get("/health")
async def health():
    """Health check endpoint."""
    return {
        "status": "healthy" if whisper_model is not None else "unhealthy",
        "timestamp": time.time(),
        "model_loaded": whisper_model is not None,
        "device": model_config.get("device", "unknown"),
        "model_size": model_config.get("model_size", "unknown"),
        "default_mode": model_config.get("default_mode", "realtime")
    }

@app.get("/modes")
async def list_modes():
    """List available recognition modes."""
    return {
        "available_modes": {
            mode: {
                "description": get_mode_description(mode),
                "parameters": params
            }
            for mode, params in RECOGNITION_MODES.items()
        },
        "default_mode": model_config.get("default_mode", "realtime")
    }

def get_mode_description(mode: str) -> str:
    """Get description for recognition mode."""
    descriptions = {
        "realtime": "Fastest recognition for real-time applications (RTF < 0.1x)",
        "fast": "Fast recognition with good accuracy (RTF < 0.2x)",
        "balanced": "Balance of speed and accuracy (RTF < 0.4x)",
        "accurate": "Best accuracy for critical applications (RTF < 0.8x)"
    }
    return descriptions.get(mode, "Unknown mode")

@app.post("/transcribe")
async def transcribe_audio(
    audio: UploadFile = File(...),
    language: Optional[str] = Query(None, description="Language code (auto-detect if not provided)"),
    mode: str = Query("realtime", description="Recognition mode: realtime, fast, balanced, accurate"),
    model: WhisperModel = Depends(get_model)
):
    """
    Transcribe uploaded audio file with selectable recognition modes.

    Recognition Modes:
    - realtime: Fastest for real-time (RTF < 0.1x)
    - fast: Quick recognition (RTF < 0.2x)
    - balanced: Speed/accuracy balance (RTF < 0.4x)
    - accurate: Best accuracy (RTF < 0.8x)
    """
    start_time = time.time()

    try:
        # Validate recognition mode
        if mode not in RECOGNITION_MODES:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid mode '{mode}'. Available: {list(RECOGNITION_MODES.keys())}"
            )

        # Validate file type
        if not audio.content_type or not audio.content_type.startswith('audio/'):
            raise HTTPException(status_code=400, detail="Invalid audio file type")

        # Save uploaded file temporarily
        with tempfile.NamedTemporaryFile(suffix='.wav', delete=False) as temp_file:
            content = await audio.read()
            temp_file.write(content)
            temp_file_path = temp_file.name

        file_size_mb = len(content) / (1024 * 1024)
        print(f"* Transcribing {audio.filename} ({file_size_mb:.2f}MB) with '{mode}' mode")

        try:
            # Get recognition parameters for selected mode
            recognition_params = RECOGNITION_MODES[mode].copy()

            # Add language if specified
            if language:
                recognition_params["language"] = language

            # Transcribe with selected mode
            transcribe_start = time.time()

            segments, info = model.transcribe(
                temp_file_path,
                **recognition_params
            )

            # Collect all segments
            segments_list = []
            full_text = ""

            for segment in segments:
                segment_data = {
                    "start": segment.start,
                    "end": segment.end,
                    "text": segment.text,
                    "confidence": getattr(segment, 'avg_logprob', None)
                }

                # Add word timestamps if available
                if hasattr(segment, 'words') and segment.words:
                    segment_data["words"] = [
                        {
                            "start": word.start,
                            "end": word.end,
                            "word": word.word,
                            "confidence": getattr(word, 'probability', None)
                        }
                        for word in segment.words
                    ]

                segments_list.append(segment_data)
                full_text += segment.text

            transcribe_time = time.time() - transcribe_start
            total_time = time.time() - start_time

            # Calculate real-time factor
            audio_duration = info.duration
            rtf = transcribe_time / audio_duration if audio_duration > 0 else 0

            result = {
                "text": full_text.strip(),
                "language": info.language,
                "language_probability": info.language_probability,
                "duration": audio_duration,
                "segments": segments_list,
                "processing_time": transcribe_time,
                "total_time": total_time,
                "real_time_factor": rtf,
                "recognition_mode": mode,
                "mode_description": get_mode_description(mode),
                "model_info": {
                    "model_size": model_config["model_size"],
                    "device": model_config["device"],
                    "compute_type": model_config["compute_type"]
                }
            }

            print(f"* Transcribed in {transcribe_time:.2f}s (RTF: {rtf:.2f}x, mode: {mode}): '{full_text.strip()}'")

            return JSONResponse(content=result)

        finally:
            # Clean up temp file
            Path(temp_file_path).unlink(missing_ok=True)

    except Exception as e:
        print(f"* Transcription error: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Transcription failed: {str(e)}")

@app.get("/stats")
async def server_stats():
    """Get server performance statistics."""
    stats = {
        "model_config": model_config,
        "model_loaded": whisper_model is not None,
        "timestamp": time.time(),
        "available_modes": list(RECOGNITION_MODES.keys()),
        "default_mode": model_config.get("default_mode", "realtime")
    }

    if torch.cuda.is_available() and model_config.get("device") == "cuda":
        stats["gpu_stats"] = {
            "device_name": torch.cuda.get_device_name(0),
            "memory_allocated": torch.cuda.memory_allocated(0) / 1024**3,
            "memory_reserved": torch.cuda.memory_reserved(0) / 1024**3,
            "max_memory_allocated": torch.cuda.max_memory_allocated(0) / 1024**3
        }

    return stats

if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Optimized Faster-Whisper STT Server")
    parser.add_argument("--host", default="127.0.0.1", help="Host to bind to")
    parser.add_argument("--port", type=int, default=8081, help="Port to bind to")
    parser.add_argument("--model", default="tiny", help="Whisper model size")
    parser.add_argument("--device", default="cuda", choices=["cuda", "cpu"], help="Device to use")
    parser.add_argument("--compute-type", default="float16", help="Compute type")
    parser.add_argument("--mode", default="realtime", choices=list(RECOGNITION_MODES.keys()),
                       help="Default recognition mode")

    args = parser.parse_args()

    # Set environment variables from command line args
    os.environ["WHISPER_MODEL"] = args.model
    os.environ["WHISPER_DEVICE"] = args.device
    os.environ["WHISPER_COMPUTE_TYPE"] = args.compute_type
    os.environ["WHISPER_MODE"] = args.mode

    print("* Starting Optimized Faster-Whisper STT Server...")
    print(f"* Server will be available at: http://{args.host}:{args.port}")
    print(f"* Model: {args.model} on {args.device} ({args.compute_type})")
    print(f"* Default mode: {args.mode}")
    print("* Press Ctrl+C to stop")
    print()

    uvicorn.run(
        app,
        host=args.host,
        port=args.port,
        log_level="info",
        access_log=True
    )