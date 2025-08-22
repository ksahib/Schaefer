# from fastapi import APIRouter
# from pydantic import BaseModel
# from typing import List
# from app.model.midiModel import Note, Marker
# from app.services.jsontoscore import json_to_music21_score
# from app.services.Features import analyze_score_by_markers
# from app.db.mongo_client import insert_by_label
# from app.services.retrieval import process_query  

# router = APIRouter()

# class MidiData(BaseModel):
#     bpm: int
#     notes: List[Note]
#     markers: List[Marker]
#     query: str 

# @router.post("/continue-progression/", tags=["harmony"])
# async def continue_progression(data: MidiData):
  
#     score = json_to_music21_score(data.notes, data.bpm)

#     results = analyze_score_by_markers(score, data.markers, data.bpm)

 
#     insert_by_label("mongodb://localhost:27017/", "featureDB", "songsections", results)

    
#     llm_output, section = process_query(data.query)

  
#     try:
#         import json
#         chords_json = json.loads(llm_output)
#     except Exception as e:
#         return {"error": "LLM output is not valid JSON", "raw_output": llm_output, "exception": str(e)}

#     return {
#         "section": section,
#         "progression": chords_json
#     }
