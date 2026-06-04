from datetime import datetime
from typing import List, Optional, Literal

from pydantic import BaseModel, Field

class Detection(BaseModel):
    id: int
    label: str
    confidence: float
    bbox: List[float]  # [x1, y1, x2, y2]

class EventMetadata(BaseModel):
    queue_depth: Optional[int] = None
    sku_zone: Optional[str] = None
    session_seq: Optional[int] = None

class Event(BaseModel):
    event_id: str
    # optional fields to accept lightweight test payloads
    store_id: Optional[str] = None
    camera_id: Optional[str] = None
    visitor_id: Optional[str] = None
    event_type: Optional[Literal["ENTRY", "EXIT", "ZONE_ENTER", "ZONE_EXIT", "ZONE_DWELL", "BILLING_QUEUE_JOIN", "BILLING_QUEUE_ABANDON", "REENTRY"]] = None
    timestamp: datetime
    frame_id: Optional[str] = None
    detections: List[Detection] = Field(default_factory=list)
    zone_id: Optional[str] = None
    dwell_ms: int = 0
    is_staff: bool = False
    confidence: float = 0.0
    metadata: EventMetadata = Field(default_factory=EventMetadata)
