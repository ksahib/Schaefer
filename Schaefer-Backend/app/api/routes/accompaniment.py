# app/api/route/accompaniment.py
from fastapi import APIRouter, UploadFile, File, HTTPException
from fastapi.responses import FileResponse
import os
import uuid
import asyncio
from pathlib import Path
from transformers import AutoModelForCausalLM
# import anticipation
# print(dir(anticipation))

from anticipation.convert import midi_to_events, events_to_midi, midi_to_compound
import anticipation.ops as ops
from anticipation.tokenize import extract_instruments
from anticipation.sample import generate

import torch

router = APIRouter()

TEMP_DIR = "temp_midi"
os.makedirs(TEMP_DIR, exist_ok=True)

MODEL_NAME = "stanford-crfm/music-large-800k"
model = None

# Load model once on startup
@router.on_event("startup")
async def load_model():
    global model
    model = AutoModelForCausalLM.from_pretrained(MODEL_NAME)
    if torch.cuda.is_available():
        model = model.to("cuda")
        print("Model loaded to CUDA")
    else:
        print("Model loaded to CPU (generation will be slower)")

@router.post("/generate-accompaniment")
async def generate_accompaniment(midi_file: UploadFile = File(...)):
    if not midi_file.filename.lower().endswith((".mid", ".midi")):
        raise HTTPException(status_code=400, detail="Only MIDI files are accepted")

    file_id = str(uuid.uuid4())
    input_path = os.path.join(TEMP_DIR, f"input_{file_id}.mid")
    output_path = os.path.join(TEMP_DIR, f"output_{file_id}.mid")

    try:
        # Save uploaded file
        with open(input_path, "wb") as f:
            f.write(await midi_file.read())

        p = Path(input_path)
        if not p.exists():
            raise HTTPException(status_code=400, detail="Uploaded MIDI file not found")

        # Convert to events
        try:
            events = midi_to_events(str(p))
        except Exception as e:
            # Try compound view for debugging
            try:
                comp = midi_to_compound(str(p))
                print("Compound keys:", list(comp.keys())[:20])
            except:
                pass
            raise HTTPException(status_code=500, detail=f"midi_to_events failed: {str(e)}")

        if not events:
            raise HTTPException(status_code=400, detail="No events found in MIDI")

        # Extract melody (assuming track 0)
        events, melody = extract_instruments(events, [0])
        if not melody:
            raise HTTPException(status_code=400, detail="No melody events found in track 0")

        # Generate accompaniment
        try:
            accompaniment = generate(
                model,
                start_time=0.0,
                end_time=30.0,
                controls=melody,
                top_p=0.98
            )
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Generation failed: {str(e)}")

        # Combine melody + accompaniment
        completed = ops.combine(accompaniment, melody)

        # Convert to MIDI
        mid = events_to_midi(completed)
        mid.save(output_path)

        return FileResponse(
            path=output_path,
            media_type="audio/midi",
            filename=f"accompaniment_{midi_file.filename}"
        )

    finally:
        # Clean up temp files after a short delay
        async def cleanup():
            await asyncio.sleep(5)
            for path in [input_path, output_path]:
                if os.path.exists(path):
                    try:
                        os.remove(path)
                    except:
                        pass
        asyncio.create_task(cleanup())

