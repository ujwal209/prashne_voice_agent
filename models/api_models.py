from pydantic import BaseModel
from typing import Optional

class TokenRequest(BaseModel):
    room_name: str
    identity: str
    name: Optional[str] = None