import os
import argparse
import cv2
from src.detector.detect import load_model, detect_objects
from src.tracker.centroid_tracker import CentroidTracker
from src.streamer.producer import produce_event_sync
from datetime import datetime, timezone

from src.schema.event_factory import build_event_payload

def bbox_to_rect(bbox):
    # bbox is [x1,y1,x2,y2]
    return [float(bbox[0]), float(bbox[1]), float(bbox[2]), float(bbox[3])]

def attach_track_ids(detections, tracks):
    dets_with_tracks = []
    for d in detections:
        rect = bbox_to_rect(d['bbox'])
        assigned_id = None
        # simple nearest centroid matching
        for oid, cent in tracks.items():
            # compute centroid of rect
            cx = (rect[0] + rect[2]) / 2.0
            cy = (rect[1] + rect[3]) / 2.0
            if abs(cent[0] - cx) < 100 and abs(cent[1] - cy) < 100:
                assigned_id = int(oid)
                break
        dets_with_tracks.append({**d, 'track_id': assigned_id})
    return dets_with_tracks


def record_visitor_observation(visitor_records, camera_id, frame_id, frame_offset_ms, clip_start_ts, detections):
    for detection in detections:
        track_id = detection.get('track_id')
        if track_id is None:
            continue
        visitor_id = f"VIS_{int(track_id):04d}"
        record = visitor_records.setdefault(
            visitor_id,
            {
                'camera_id': camera_id,
                'visitor_id': visitor_id,
                'first_frame_id': frame_id,
                'last_frame_id': frame_id,
                'first_offset_ms': frame_offset_ms,
                'last_offset_ms': frame_offset_ms,
                'clip_start_ts': clip_start_ts,
                'detections': [],
                'max_confidence': 0.0,
                'is_staff': False,
                'event_type': None,
                'zone_id': None,
                'queue_depth': None,
                'sku_zone': None,
            },
        )
        record['last_frame_id'] = frame_id
        record['last_offset_ms'] = frame_offset_ms
        record['detections'].append(detection)
        record['max_confidence'] = max(record['max_confidence'], float(detection.get('confidence', 0.0)))
        record['is_staff'] = record['is_staff'] or bool(detection.get('is_staff', False))


def finalize_visitor_events(visitor_records):
    events = []
    for visitor_id, record in sorted(visitor_records.items(), key=lambda item: item[1]['first_offset_ms']):
        dwell_ms = max(int(record['last_offset_ms']) - int(record['first_offset_ms']), 0)
        event_type = record.get('event_type') or 'ZONE_DWELL'
        if record['camera_id'] == 'CAM_ENTRY_01':
            event_type = 'ENTRY'
        elif record['camera_id'] == 'CAM_BILLING_01':
            event_type = 'BILLING_QUEUE_JOIN'

        zone_id = record.get('zone_id')
        if event_type in {'ENTRY', 'EXIT'}:
            zone_id = None

        event = build_event_payload(
            camera_id=record['camera_id'],
            detections=record['detections'][-1:],
            visitor_id=visitor_id,
            frame_id=record['last_frame_id'],
            frame_offset_ms=int(record['last_offset_ms']),
            clip_start_ts=record['clip_start_ts'],
            event_type=event_type,
            zone_id=zone_id,
            dwell_ms=dwell_ms,
            is_staff=record['is_staff'],
            confidence=record['max_confidence'],
            queue_depth=record.get('queue_depth'),
            session_seq=1,
            store_id='STORE_BLR_002',
        )
        events.append(event)
    return events


def extract_frames_from_video(video_path, output_folder, frame_step=1, max_frames=None):
    os.makedirs(output_folder, exist_ok=True)
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        raise RuntimeError(f'Unable to open video file: {video_path}')

    saved = 0
    frame_index = 0
    while True:
        ret, frame = cap.read()
        if not ret:
            break
        if frame_index % frame_step == 0:
            out_path = os.path.join(output_folder, f'frame_{frame_index:06d}.jpg')
            cv2.imwrite(out_path, frame)
            saved += 1
            if max_frames is not None and saved >= max_frames:
                break
        frame_index += 1

    cap.release()
    return output_folder


def process_video(video_path, camera_id='cam-1', frame_step=1, max_frames=100, send_events=True):
    video_base = os.path.splitext(os.path.basename(video_path))[0]
    output_folder = os.path.join(os.path.dirname(video_path), f'tmp_frames_{video_base}')
    print(f'Extracting frames from {video_path} to {output_folder}')
    extract_frames_from_video(video_path, output_folder, frame_step=frame_step, max_frames=max_frames)
    return process_folder(output_folder, camera_id=camera_id, send_events=send_events)


def process_folder(folder, camera_id='cam-1', ext=('jpg','png'), send_events=True):
    model = load_model()
    tracker = CentroidTracker(max_disappeared=30, max_distance=100)
    visitor_records = {}
    clip_start_ts = datetime.now(timezone.utc)
    files = [os.path.join(folder, f) for f in sorted(os.listdir(folder)) if f.split('.')[-1].lower() in ext]
    for idx, fpath in enumerate(files):
        detections = detect_objects(model, fpath)
        rects = [d['bbox'] for d in detections]
        tracks = tracker.update(rects)
        frame_offset_ms = int(idx * (1000 / 15))
        dets_with_tracks = attach_track_ids(detections, tracks)
        record_visitor_observation(visitor_records, camera_id, os.path.basename(fpath), frame_offset_ms, clip_start_ts, dets_with_tracks)

    events = finalize_visitor_events(visitor_records)
    for event in events:
        action = 'Sending' if send_events else 'Prepared'
        print(f"{action} event {event['event_id']} visitor {event['visitor_id']} frame {event['frame_id']} detections {len(event.get('detections', []))}")
        if send_events:
            produce_event_sync(event)
    return events

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--folder', help='Folder with frames (images)')
    parser.add_argument('--video', help='Video file to extract frames from')
    parser.add_argument('--camera', default='cam-1')
    parser.add_argument('--frame-step', type=int, default=1, help='Sample every Nth frame from the video')
    parser.add_argument('--max-frames', type=int, default=100, help='Maximum frames to extract from the video')
    args = parser.parse_args()

    if args.video and args.folder:
        parser.error('Use either --video or --folder, not both.')
    if args.video:
        process_video(args.video, camera_id=args.camera, frame_step=args.frame_step, max_frames=args.max_frames)
    elif args.folder:
        process_folder(args.folder, camera_id=args.camera)
    else:
        parser.error('Either --video or --folder is required.')

if __name__ == '__main__':
    main()
