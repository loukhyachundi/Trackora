from sqlmodel import SQLModel, Field
from typing import Optional
from datetime import datetime
from sqlalchemy import Column
from sqlalchemy.dialects.sqlite import JSON as SAJSON


class EventModel(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    event_id: str = Field(index=True)
    timestamp: datetime
    camera_id: str
    frame_id: Optional[str]
    detections: dict = Field(sa_column=Column(SAJSON))
