from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, Optional


ROOT_DIR = Path(__file__).resolve().parents[2]
STORE_LAYOUT_PATH = ROOT_DIR / "store_layout.json"

DEFAULT_STORE_LAYOUT: Dict[str, Any] = {
    "store_id": "STORE_BLR_002",
    "cameras": {
        "CAM_ENTRY_01": {
            "default_event_type": "ENTRY",
            "zone_id": None,
            "sku_zone": None,
        },
        "CAM_FLOOR_01": {
            "default_event_type": "ZONE_DWELL",
            "zone_id": "SKINCARE",
            "sku_zone": "MOISTURISER",
        },
        "CAM_BILLING_01": {
            "default_event_type": "BILLING_QUEUE_JOIN",
            "zone_id": "BILLING",
            "sku_zone": "BILLING",
        },
    },
}


def load_store_layout() -> Dict[str, Any]:
    if STORE_LAYOUT_PATH.exists():
        try:
            with STORE_LAYOUT_PATH.open("r", encoding="utf-8") as handle:
                data = json.load(handle)
                if isinstance(data, dict):
                    return data
        except Exception:
            pass
    return DEFAULT_STORE_LAYOUT


def _as_utc(value: Optional[datetime]) -> datetime:
    if value is None:
        return datetime.now(timezone.utc)
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _utc_iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _camera_defaults(camera_id: str) -> Dict[str, Any]:
    layout = load_store_layout()
    cameras = layout.get("cameras", {})
    if isinstance(cameras, dict):
        camera = cameras.get(camera_id, {})
        if isinstance(camera, dict):
            return camera
    return {}


def _track_labels(detections: Iterable[Dict[str, Any]]) -> list[str]:
    labels: list[str] = []
    for detection in detections:
        label = detection.get("label")
        if isinstance(label, str):
            labels.append(label.lower())
    return labels


def build_event_payload(
    *,
    camera_id: str,
    detections: Optional[Iterable[Dict[str, Any]]] = None,
    visitor_id: Optional[str] = None,
    frame_id: Optional[str] = None,
    frame_offset_ms: int = 0,
    clip_start_ts: Optional[datetime] = None,
    event_type: Optional[str] = None,
    zone_id: Optional[str] = None,
    dwell_ms: Optional[int] = None,
    is_staff: Optional[bool] = None,
    confidence: Optional[float] = None,
    queue_depth: Optional[int] = None,
    session_seq: Optional[int] = None,
    store_id: Optional[str] = None,
) -> Dict[str, Any]:
    layout = load_store_layout()
    camera_defaults = _camera_defaults(camera_id)
    detections_list = list(detections or [])

    resolved_event_type = event_type or camera_defaults.get("default_event_type") or "ZONE_DWELL"
    resolved_zone_id = zone_id if zone_id is not None else camera_defaults.get("zone_id")
    if resolved_event_type in {"ENTRY", "EXIT"}:
        resolved_zone_id = None

    resolved_store_id = store_id or layout.get("store_id") or "STORE_BLR_002"
    resolved_visitor_id = visitor_id or f"VIS_{uuid.uuid4().hex[:6]}"
    resolved_is_staff = is_staff if is_staff is not None else any("staff" in label for label in _track_labels(detections_list))
    detection_confidence = max((float(det.get("confidence", 0.0)) for det in detections_list), default=0.0)
    resolved_confidence = confidence if confidence is not None else detection_confidence
    if dwell_ms is not None:
        resolved_dwell_ms = dwell_ms
    elif resolved_event_type == "ZONE_DWELL":
        resolved_dwell_ms = max(frame_offset_ms, 0)
    else:
        resolved_dwell_ms = 0

    ts_base = _as_utc(clip_start_ts)
    timestamp = _utc_iso(ts_base + timedelta(milliseconds=max(frame_offset_ms, 0)))

    sku_zone = camera_defaults.get("sku_zone")
    metadata = {
        "queue_depth": queue_depth,
        "sku_zone": sku_zone,
        "session_seq": session_seq,
    }

    return {
        "event_id": str(uuid.uuid4()),
        "store_id": resolved_store_id,
        "camera_id": camera_id,
        "visitor_id": resolved_visitor_id,
        "event_type": resolved_event_type,
        "timestamp": timestamp,
        "frame_id": frame_id,
        "detections": detections_list,
        "zone_id": resolved_zone_id,
        "dwell_ms": resolved_dwell_ms,
        "is_staff": resolved_is_staff,
        "confidence": resolved_confidence,
        "metadata": metadata,
    }