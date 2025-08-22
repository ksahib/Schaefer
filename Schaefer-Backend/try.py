# generate_accompaniment.py
from transformers import AutoModelForCausalLM
import anticipation
from anticipation.convert import midi_to_events, events_to_midi, midi_to_compound
from anticipation.tokenize import extract_instruments
from anticipation import ops
from anticipation.sample import generate
from pathlib import Path
import sys

INPUT_MIDI = r"C:/Schaefer/Schaefer-Backend/input.mid"   # <-- raw string avoids \ escapes
OUTPUT_MIDI = "generated_accompaniment.mid"
MODEL_NAME = "stanford-crfm/music-medium-800k"

p = Path(INPUT_MIDI)
if not p.exists():
    raise SystemExit(f"ERROR: input MIDI not found: {p}")

# Try to convert and guard the empty-token error with helpful debug
try:
    events = midi_to_events(str(p))
except Exception as e:
    print("midi_to_events failed:", repr(e))
    # Try to inspect the compound representation for diagnostics
    try:
        print("Attempting midi_to_compound for more details...")
        comp = midi_to_compound(str(p))
        print("compound keys:", list(comp.keys())[:20])
        # if comp has note tracks but tokens are empty, print lengths
        if "tracks" in comp:
            for i, t in enumerate(comp["tracks"]):
                print(f" track {i}: messages={len(t.get('messages', []))} events_preview={t.get('messages', [])[:10]}")
    except Exception as e2:
        print("midi_to_compound also failed:", repr(e2))
    raise SystemExit("Stopping because midi_to_events returned empty tokens. See above diagnostics.")

# If we get here, events is non-empty
print("Events loaded. number of events:", len(events))

# Extract instruments - you may need to inspect which instrument index is your melody
events, melody = extract_instruments(events, [0])  # change [0] if needed
print("Melody events:", len(melody))

# Load and move model to GPU if available
model = AutoModelForCausalLM.from_pretrained(MODEL_NAME)
import torch
if torch.cuda.is_available():
    model = model.to("cuda")
    print("Model moved to CUDA")
else:
    print("CUDA not available; generation will be slow on CPU.")

# Determine sensible start/end times from events (fallback)
try:
    start_time = 0.0
    end_time = 30.0
    accompaniment = generate(model, start_time=start_time, end_time=end_time, controls=melody, top_p=0.98)
except Exception as e:
    print("Generation failed:", repr(e))
    raise

completed = ops.combine(accompaniment, melody)
mid = events_to_midi(completed)
mid.save(OUTPUT_MIDI)
print("Saved:", OUTPUT_MIDI)
