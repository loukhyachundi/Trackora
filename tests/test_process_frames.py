from datetime import datetime, timezone

from src.run.process_frames import finalize_visitor_events, record_visitor_observation


def test_finalize_visitor_events_emits_one_event_per_visitor():
    visitor_records = {}
    clip_start_ts = datetime(2026, 3, 3, 14, 22, 1, tzinfo=timezone.utc)

    record_visitor_observation(
        visitor_records,
        'CAM_FLOOR_01',
        'frame-1.jpg',
        0,
        clip_start_ts,
        [{'track_id': 1, 'label': 'person', 'confidence': 0.9, 'bbox': [0, 0, 10, 10]}],
    )
    record_visitor_observation(
        visitor_records,
        'CAM_FLOOR_01',
        'frame-2.jpg',
        8400,
        clip_start_ts,
        [{'track_id': 1, 'label': 'person', 'confidence': 0.91, 'bbox': [1, 1, 11, 11]}],
    )
    record_visitor_observation(
        visitor_records,
        'CAM_FLOOR_01',
        'frame-2.jpg',
        8400,
        clip_start_ts,
        [{'track_id': 2, 'label': 'person', 'confidence': 0.88, 'bbox': [20, 20, 30, 30]}],
    )

    events = finalize_visitor_events(visitor_records)
    assert len(events) == 2
    assert {event['visitor_id'] for event in events} == {'VIS_0001', 'VIS_0002'}
    assert all(event['session_seq'] == 1 for event in events)