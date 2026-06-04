import sys
import os
sys.path.append(os.path.join(os.path.dirname(__file__), '..'))

from fastapi.testclient import TestClient
from src.app.main import app
from datetime import datetime

client = TestClient(app)

def test_ingest_and_metrics():
    ev = {
        'event_id': 'test-1',
        'store_id': 'STORE_BLR_002',
        'camera_id': 'CAM_FLOOR_01',
        'visitor_id': 'VIS_c8a2f1',
        'event_type': 'ZONE_DWELL',
        'timestamp': datetime.utcnow().isoformat() + 'Z',
        'frame_id': 'frame-1',
        'zone_id': 'SKINCARE',
        'dwell_ms': 8400,
        'is_staff': False,
        'confidence': 0.91,
        'detections': [{'id':1,'label':'person','confidence':0.9,'bbox':[0,0,10,10],'track_id':1}],
        'metadata': {'queue_depth': None, 'sku_zone': 'MOISTURISER', 'session_seq': 5}
    }
    r = client.post('/ingest', json=ev)
    assert r.status_code == 201
    r2 = client.get('/metrics')
    assert r2.status_code == 200
    r3 = client.get('/events/recent')
    assert r3.status_code == 200
    data = r3.json()
    assert data['count'] >= 1
