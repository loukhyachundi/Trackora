from collections import defaultdict, deque
from datetime import datetime, timedelta
import threading

# Simple in-memory analytics engine for demo purposes

_engine = None


class CameraState:
    def __init__(self):
        self.track_first_seen = {}  # track_id -> timestamp
        self.track_last_seen = {}
        self.track_dwell = {}
        self.recent_events = deque(maxlen=500)
        self.lock = threading.Lock()


class AnalyticsEngine:
    def __init__(self):
        self.cameras = defaultdict(CameraState)
        self.anomalies = deque(maxlen=500)

    def process_event(self, event: dict):
        cam = event.get('camera_id', 'unknown')
        cs = self.cameras[cam]
        with cs.lock:
            ts_val = event.get('timestamp')
            if isinstance(ts_val, str):
                ts = datetime.fromisoformat(ts_val)
            elif isinstance(ts_val, datetime):
                ts = ts_val
            else:
                # fallback to now if timestamp missing or unrecognized
                ts = datetime.utcnow()
            cs.recent_events.appendleft((ts, event))
            # update tracks
            for d in event.get('detections', []):
                tid = d.get('track_id')
                if tid is None:
                    continue
                if tid not in cs.track_first_seen:
                    cs.track_first_seen[tid] = ts
                cs.track_last_seen[tid] = ts
                cs.track_dwell[tid] = (cs.track_last_seen[tid] - cs.track_first_seen[tid]).total_seconds()

            # simple crowding anomaly: count unique tracks in last 10s
            cutoff = ts - timedelta(seconds=10)
            recent_tracks = set()
            for tstamp, ev in list(cs.recent_events):
                if tstamp < cutoff:
                    break
                for d in ev.get('detections', []):
                    if d.get('track_id') is not None:
                        recent_tracks.add(d.get('track_id'))
            crowd_count = len(recent_tracks)
            if crowd_count >= 8:
                self._record_anomaly(cam, ts, 'crowding', {'count': crowd_count})

            # dwell anomaly: any track > threshold
            for tid, dwell in cs.track_dwell.items():
                if dwell >= 30:  # 30s dwell threshold
                    self._record_anomaly(cam, ts, 'dwell', {'track_id': tid, 'dwell': dwell})

    def _record_anomaly(self, cam, ts, kind, info):
        item = {'camera_id': cam, 'timestamp': ts.isoformat(), 'type': kind, 'info': info}
        # avoid duplicates in short window
        if len(self.anomalies) > 0 and self.anomalies[0]['type'] == kind and self.anomalies[0]['camera_id'] == cam:
            return
        self.anomalies.appendleft(item)

    def get_metrics(self):
        out = {}
        for cam, cs in self.cameras.items():
            with cs.lock:
                out[cam] = {
                    'unique_tracks': len(cs.track_last_seen),
                    'avg_dwell_s': sum(cs.track_dwell.values()) / max(1, len(cs.track_dwell)),
                    'recent_events': len(cs.recent_events)
                }
        return out

    def get_anomalies(self):
        return list(self.anomalies)


def init_engine():
    global _engine
    if _engine is None:
        _engine = AnalyticsEngine()


def process_event(event: dict):
    if _engine is None:
        init_engine()
    _engine.process_event(event)


def get_metrics():
    if _engine is None:
        init_engine()
    return _engine.get_metrics()


def get_anomalies():
    if _engine is None:
        init_engine()
    return _engine.get_anomalies()
