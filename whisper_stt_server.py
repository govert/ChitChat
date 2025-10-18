#!/usr/bin/env python3
"""
Real STT server using faster-whisper for ChitChat pipeline.
Optimized for GPU acceleration with configurable model settings.
"""

import asyncio
import time
import json
import tempfile
import os
import math
from pathlib import Path
from typing import Optional, Dict, Any
from contextlib import asynccontextmanager

from fastapi import FastAPI, File, UploadFile, HTTPException, Depends
from fastapi.responses import JSONResponse
import uvicorn
from faster_whisper import WhisperModel
import torch

# Global model instance
whisper_model: Optional[WhisperModel] = None
model_config: Dict[str, Any] = {}

def clean_nan(value):
    """Convert NaN/inf values to None for JSON serialization."""
    if value is None:
        return None
    if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
        return None
    return value

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage model lifecycle - load on startup, cleanup on shutdown."""
    global whisper_model, model_config

    print("* Initializing faster-whisper STT server...")

    # Load configuration
    model_config = {
        "model_size": os.getenv("WHISPER_MODEL", "medium"),
        "device": os.getenv("WHISPER_DEVICE", "cuda"),
        "compute_type": os.getenv("WHISPER_COMPUTE_TYPE", "float16"),
        "cpu_threads": int(os.getenv("WHISPER_CPU_THREADS", "0")),
        "num_workers": int(os.getenv("WHISPER_NUM_WORKERS", "1")),
    }

    print(f"* Model config: {model_config}")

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

        # Load the model
        print(f"* Loading {model_config['model_size']} model on {model_config['device']}...")
        start_time = time.time()

        # Build parameters for WhisperModel (only include valid parameters)
        model_params = {
            "device": model_config["device"],
            "compute_type": model_config["compute_type"]
        }

        # Note: cpu_threads and num_workers are not valid WhisperModel parameters

        whisper_model = WhisperModel(
            model_config["model_size"],
            **model_params
        )

        load_time = time.time() - start_time
        print(f"* Model loaded successfully in {load_time:.2f}s")

        # Warm up the model with a short audio clip
        print("* Warming up model...")
        try:
            # Create a short silence for warmup
            import numpy as np
            warmup_audio = np.zeros(16000, dtype=np.float32)  # 1 second of silence at 16kHz
            list(whisper_model.transcribe(warmup_audio, language="en", beam_size=1))
            print("* Model warmup complete")
        except Exception as e:
            print(f"* Model warmup failed: {e}")

    except Exception as e:
        print(f"* Error loading model: {e}")
        whisper_model = None
        raise

    yield

    # Cleanup
    print("* Shutting down STT server...")
    whisper_model = None

# Create FastAPI app with lifespan management
app = FastAPI(
    title="Faster-Whisper STT Server",
    description="Real-time speech-to-text server using faster-whisper",
    version="1.0.0",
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
        "name": "Faster-Whisper STT Server",
        "version": "1.0.0",
        "status": "running",
        "model_config": model_config,
        "model_loaded": whisper_model is not None
    }

@app.get("/health")
async def health():
    """Health check endpoint."""
    return {
        "status": "healthy" if whisper_model is not None else "unhealthy",
        "timestamp": time.time(),
        "model_loaded": whisper_model is not None,
        "device": model_config.get("device", "unknown"),
        "model_size": model_config.get("model_size", "unknown")
    }

@app.post("/transcribe")
async def transcribe_audio(
    audio: UploadFile = File(...),
    language: Optional[str] = None,
    model: WhisperModel = Depends(get_model)
):
    """
    Transcribe uploaded audio file using faster-whisper.

    Parameters:
    - audio: Audio file (WAV, MP3, FLAC, etc.)
    - language: Language code (optional, auto-detect if not provided)
    """
    start_time = time.time()

    try:
        # Validate file type
        if not audio.content_type or not audio.content_type.startswith('audio/'):
            raise HTTPException(status_code=400, detail="Invalid audio file type")

        # Save uploaded file temporarily
        with tempfile.NamedTemporaryFile(suffix='.wav', delete=False) as temp_file:
            content = await audio.read()
            temp_file.write(content)
            temp_file_path = temp_file.name

        file_size_mb = len(content) / (1024 * 1024)
        print(f"* Transcribing {audio.filename} ({file_size_mb:.2f}MB)")

        # Debug: Check if file is too small or empty
        if len(content) < 1000:
            print(f"  WARNING: Audio file very small ({len(content)} bytes), may not contain valid audio")

        try:
            # Transcribe with faster-whisper
            transcribe_start = time.time()

            segments, info = model.transcribe(
                temp_file_path,
                language=language,
                beam_size=1,  # Fast inference
                best_of=1,    # Fast inference
                temperature=0.0,  # Deterministic
                condition_on_previous_text=False,  # Faster for short clips
                vad_filter=True,  # Built-in VAD
                vad_parameters=dict(min_silence_duration_ms=300)
            )

            # Collect all segments
            segments_list = []
            full_text = ""

            for segment in segments:
                # Debug: Log raw values before cleaning
                raw_start = segment.start
                raw_end = segment.end
                raw_confidence = getattr(segment, 'avg_logprob', None)

                if math.isnan(raw_start) or math.isnan(raw_end) or (raw_confidence and math.isnan(raw_confidence)):
                    print(f"  DEBUG: Found NaN values - start:{raw_start}, end:{raw_end}, confidence:{raw_confidence}")

                segment_data = {
                    "start": clean_nan(segment.start),
                    "end": clean_nan(segment.end),
                    "text": segment.text,
                    "confidence": clean_nan(getattr(segment, 'avg_logprob', None))
                }
                segments_list.append(segment_data)
                full_text += segment.text

            transcribe_time = time.time() - transcribe_start
            total_time = time.time() - start_time

            # Calculate real-time factor
            audio_duration = info.duration
            rtf = transcribe_time / audio_duration if audio_duration > 0 else 0

            # Debug: Check for NaN in info object
            if math.isnan(info.language_probability) if info.language_probability else False:
                print(f"  DEBUG: language_probability is NaN")
            if math.isnan(audio_duration) if audio_duration else False:
                print(f"  DEBUG: audio_duration is NaN")

            result = {
                "text": full_text.strip(),
                "language": info.language,
                "language_probability": clean_nan(info.language_probability),
                "duration": clean_nan(audio_duration),
                "segments": segments_list,
                "processing_time": clean_nan(transcribe_time),
                "total_time": clean_nan(total_time),
                "real_time_factor": clean_nan(rtf),
                "model_info": {
                    "model_size": model_config["model_size"],
                    "device": model_config["device"],
                    "compute_type": model_config["compute_type"]
                }
            }

            print(f"* Transcribed in {transcribe_time:.2f}s (RTF: {rtf:.2f}x): '{full_text.strip()}'")

            return JSONResponse(content=result)

        finally:
            # Clean up temp file
            Path(temp_file_path).unlink(missing_ok=True)

    except Exception as e:
        print(f"* Transcription error: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Transcription failed: {str(e)}")

@app.get("/models")
async def list_models():
    """List available models and current configuration."""
    available_models = [
        "tiny", "tiny.en", "base", "base.en", "small", "small.en",
        "medium", "medium.en", "large-v1", "large-v2", "large-v3", "large"
    ]

    return {
        "available_models": available_models,
        "current_model": model_config.get("model_size", "unknown"),
        "device": model_config.get("device", "unknown"),
        "compute_type": model_config.get("compute_type", "unknown"),
        "model_loaded": whisper_model is not None
    }

@app.get("/stats")
async def server_stats():
    """Get server performance statistics."""
    stats = {
        "model_config": model_config,
        "model_loaded": whisper_model is not None,
        "timestamp": time.time()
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

    parser = argparse.ArgumentParser(description="Faster-Whisper STT Server")
    parser.add_argument("--host", default="127.0.0.1", help="Host to bind to")
    parser.add_argument("--port", type=int, default=8081, help="Port to bind to")
    parser.add_argument("--model", default="medium", help="Whisper model size")
    parser.add_argument("--device", default="cuda", choices=["cuda", "cpu"], help="Device to use")
    parser.add_argument("--compute-type", default="float16", help="Compute type")
    parser.add_argument("--workers", type=int, default=1, help="Number of workers")

    args = parser.parse_args()

    # Set environment variables from command line args
    os.environ["WHISPER_MODEL"] = args.model
    os.environ["WHISPER_DEVICE"] = args.device
    os.environ["WHISPER_COMPUTE_TYPE"] = args.compute_type
    os.environ["WHISPER_NUM_WORKERS"] = str(args.workers)

    print("* Starting Faster-Whisper STT Server...")
    print(f"* Server will be available at: http://{args.host}:{args.port}")
    print(f"* Model: {args.model} on {args.device} ({args.compute_type})")
    print("* Press Ctrl+C to stop")
    print()

    uvicorn.run(
        app,
        host=args.host,
        port=args.port,
        log_level="info",
        access_log=True
    )