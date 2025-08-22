from pydantic import BaseModel
from typing import List
class GenerationInput(BaseModel):
    section_name: str
    section_data: dict
    query: str
    user_input_prog: str | None = None