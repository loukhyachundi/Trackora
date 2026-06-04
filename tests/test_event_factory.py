from datetime import datetime, timezone
from uuid import UUID

from src.schema.event_factory import build_event_payload


def test_build_event_payload_emits_requested_schema():
    event = build_event_payload(
        camera_id='CAM_FLOOR_01',
        detections=[{'id': 1, 'label': 'person', 'confidence': 0.91, 'bbox': [0, 0, 10, 10], 'track_id': 1}],
        visitor_id='VIS_c8a2f1',
        frame_id='frame-126.jpg',
        frame_offset_ms=8400,
        clip_start_ts=datetime(2026, 3, 3, 14, 22, 1, tzinfo=timezone.utc),
        event_type='ZONE_DWELL',
        zone_id='SKINCARE',
        dwell_ms=8400,
        is_staff=False,
        confidence=0.91,
        session_seq=5,
    )

    UUID(event['event_id'])
    assert event['store_id'] == 'STORE_BLR_002'
    assert event['camera_id'] == 'CAM_FLOOR_01'
    assert event['visitor_id'] == 'VIS_c8a2f1'
    assert event['event_type'] == 'ZONE_DWELL'
    assert event['timestamp'] == '2026-03-03T14:22:09.400000Z'
    assert event['zone_id'] == 'SKINCARE'
    assert event['dwell_ms'] == 8400
    assert event['is_staff'] is False
    assert event['confidence'] == 0.91
    assert event['metadata'] == {'queue_depth': None, 'sku_zone': 'MOISTURISER', 'session_seq': 5}