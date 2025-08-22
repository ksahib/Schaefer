# app.py
from fastapi import FastAPI, File, UploadFile, HTTPException
from fastapi.responses import FileResponse
import tempfile
from pathlib import Path
import shutil
import os
import asyncio

# model / anticipatory imports
from transformers import AutoModelForCausalLM
import torch
from anticipation.convert import midi_to_events, events_to_midi, midi_to_compound
from anticipation.tokenize import extract_instruments
from anticipation import ops
from anticipation.sample import generate

# fallbacks / cleanup
import pretty_midi
import mido
import logging

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("accompaniment-api")

APP = FastAPI(title="AI Accompaniment API")

# Configuration - change as needed
MODEL_NAME = os.environ.get("ANTICIPATORY_MODEL", "stanford-crfm/music-small-800k")
DEFAULT_GENERATION_SECONDS = 30.0

# Globals (loaded at startup)
model = None
device = "cuda" if torch.cuda.is_available() else "cpu"
model_lock = asyncio.Lock()  # ensure only one request uses model sampling concurrently (optional)

@APP.on_event("startup")
async def load_model():
    global model, device
    log.info("Loading Anticipatory model: %s", MODEL_NAME)
    # Lazy fallback: use local path if set, or HF name
    model = AutoModelForCausalLM.from_pretrained(MODEL_NAME)
    if device == "cuda":
        model = model.to("cuda")
        log.info("Model moved to CUDA")
    else:
        log.info("CUDA not available; running on CPU (may be slow)")

def try_pretty_midi_notes(path: str):
    """Return number of notes and first instrument index with notes (or None)."""
    try:
        pm = pretty_midi.PrettyMIDI(path)
        total = sum(len(inst.notes) for inst in pm.instruments)
        if total == 0:
            return 0, None
        for i, inst in enumerate(pm.instruments):
            if len(inst.notes) > 0 and not inst.is_drum:
                return total, i
        # fallback to first instrument with notes (even if drum)
        for i, inst in enumerate(pm.instruments):
            if len(inst.notes) > 0:
                return total, i
    except Exception:
        return 0, None
    return 0, None

def attempt_clean_with_prettymidi(src: str, dest: str):
    """Try to read + rewrite the MIDI with pretty_midi to fix odd encodings."""
    try:
        pm = pretty_midi.PrettyMIDI(src)
        pm.write(dest)
        return True
    except Exception as e:
        log.warning("pretty_midi rewrite failed: %s", e)
        return False

@APP.post("/generate")
async def generate_accompaniment_file(file: UploadFile = File(...), start_time: float = 0.0, duration: float = DEFAULT_GENERATION_SECONDS):
    """
    Upload a MIDI file and get back a generated accompaniment MIDI.
    Query params: start_time (float seconds), duration (float seconds)
    """
    # Save upload to temp file
    tmp_in = tempfile.NamedTemporaryFile(suffix=".mid", delete=False)
    try:
        content = await file.read()
        tmp_in.write(content)
        tmp_in.flush()
        tmp_in.close()
        in_path = tmp_in.name
        log.info("Saved uploaded MIDI to %s", in_path)

        # Try main pipeline: midi_to_events -> extract_instruments
        try:
            events = midi_to_events(in_path)
        except Exception as e:
            log.warning("midi_to_events failed: %s", e)
            # Attempt to clean with pretty_midi and retry
            cleaned = in_path + ".cleaned.mid"
            cleaned_ok = attempt_clean_with_prettymidi(in_path, cleaned)
            if cleaned_ok:
                log.info("Wrote cleaned MIDI to %s, retrying midi_to_events...", cleaned)
                try:
                    events = midi_to_events(cleaned)
                    in_path = cleaned  # prefer cleaned file downstream
                except Exception as e2:
                    log.error("midi_to_events still failed after cleaning: %s", e2)
                    raise HTTPException(status_code=400, detail=f"Could not parse MIDI after cleaning: {e2}")
            else:
                raise HTTPException(status_code=400, detail=f"Could not parse MIDI and pretty_midi cleaning failed: {e}")

        if not events or len(events) == 0:
            raise HTTPException(status_code=400, detail="No musical events found in MIDI (no notes).")

        # Try to extract melody track(s). Default to index 0; if empty try auto-detect with pretty_midi.
        events_copy = events  # keep for reference
        events_extracted, melody = extract_instruments(events, [0])
        if not melody or len(melody) == 0:
            # automatic detection via pretty_midi
            total_notes, pm_index = try_pretty_midi_notes(in_path)
            if pm_index is not None:
                log.info("Auto-detected melody instrument index (pretty_midi): %s", pm_index)
                try:
                    events_extracted, melody = extract_instruments(events, [pm_index])
                except Exception as e:
                    log.warning("extract_instruments with pm_index failed: %s", e)
            else:
                log.info("No melody detected by pretty_midi; defaulting to first instrument index (0)")
                events_extracted, melody = extract_instruments(events, [0])

        if not melody or len(melody) == 0:
            raise HTTPException(status_code=400, detail="Failed to extract melody instrument from MIDI - no notes found in candidate tracks.")

        # Load/generate with model (serialize accesses with lock to avoid concurrency issues)
        async with model_lock:
            try:
                # generate expects start/end in seconds
                start = float(start_time)
                end = float(start_time + duration)
                log.info("Generating accompaniment from %.2f to %.2f seconds", start, end)
                accompaniment = generate(model, start_time=start, end_time=end, controls=melody, top_p=0.98)
            except Exception as e:
                log.exception("Model generation failed")
                raise HTTPException(status_code=500, detail=f"Model generation failed: {e}")

        # combine and save output MIDI
        try:
            completed = ops.combine(accompaniment, melody)
            midi_obj = events_to_midi(completed)
            tmp_out = tempfile.NamedTemporaryFile(suffix=".mid", delete=False)
            midi_obj.save(tmp_out.name)
            tmp_out.flush(); tmp_out.close()
            log.info("Saved generated MIDI to %s", tmp_out.name)
            return FileResponse(tmp_out.name, media_type="audio/midi", filename="accompaniment.mid")
        except Exception as e:
            log.exception("Failed building/saving output MIDI")
            raise HTTPException(status_code=500, detail=f"Failed to produce MIDI: {e}")

    finally:
        # cleanup original upload file
        try:
            os.unlink(tmp_in.name)
        except Exception:
            pass
