import streamlit as st
import requests
from datetime import datetime
from streamlit.errors import StreamlitSecretNotFoundError



try:
    default_api_base = st.secrets.get('api_base', 'http://127.0.0.1:8010')
except StreamlitSecretNotFoundError:
    default_api_base = 'http://127.0.0.1:8010'

st.set_page_config(page_title='Store Intelligence — Live', layout='wide')

st.title('Store Intelligence — Live Dashboard')

with st.sidebar:
    st.header('Dashboard settings')
    api_base = st.text_input('API base URL', value=default_api_base)
    refresh_secs = st.number_input('Refresh interval (seconds)', min_value=1, max_value=30, value=5)
    limit = st.number_input('Events to fetch', min_value=1, max_value=200, value=50)
    st.markdown('---')
    st.write('If the API returns `404`, verify the backend is running at the API base URL.')

if st.button('Refresh'):
    st.experimental_rerun()

st.write(f'**API:** {api_base}')

source_type = st.selectbox('Ingest source type', ['Local file path', 'Live stream URL'])
if source_type == 'Local file path':
    video_source = st.text_input('Video file path', value='CCTV Footage-20260529T160731Z-3-00144614ea/CCTV Footage/CAM 1.mp4')
else:
    video_source = st.text_input('Live stream URL', value='')

camera_id = st.text_input('Camera ID', value='CAM_1')
frame_step = st.number_input('Frame step / sample every Nth frame', min_value=1, max_value=10, value=2)
max_frames = st.number_input('Max frames to process', min_value=1, max_value=500, value=100)

if video_source:
    st.markdown('#### Preview source')
    try:
        st.video(video_source)
    except Exception:
        st.write('Preview not available for this source.')

ingest_result = None
if 'ingest_result' not in st.session_state:
    st.session_state.ingest_result = None

if st.button('Start ingest'):
    payload = {
        'source': video_source,
        'camera_id': camera_id,
        'frame_step': frame_step,
        'max_frames': max_frames,
        'source_type': 'stream' if source_type == 'Live stream URL' else 'file',
    }
    try:
        r = requests.post(f'{api_base}/ingest/video', json=payload, timeout=10)
        if r.status_code in (200, 201):
            st.session_state.ingest_result = r.json()
        else:
            st.session_state.ingest_result = {
                'status': 'error',
                'detail': f'Ingest request failed with status {r.status_code}.',
            }
            st.error(f'Ingest request failed: {r.status_code} {r.text}')
    except requests.RequestException as exc:
        st.session_state.ingest_result = {'status': 'error', 'detail': str(exc)}
        st.error(f'Unable to reach backend: {exc}')

if st.session_state.ingest_result:
    status_value = st.session_state.ingest_result.get('status')
    if status_value == 'started':
        st.success('Ingest request submitted. The backend is processing the video.')
    elif status_value == 'ok':
        st.success('Ingest completed successfully.')
    else:
        st.warning(f"Ingest status: {status_value}")
        if st.session_state.ingest_result.get('detail'):
            st.write(st.session_state.ingest_result.get('detail'))

@st.cache_data(ttl=5)
def fetch_events(api_base: str, limit: int = 50):
    try:
        response = requests.get(f'{api_base}/events/recent?limit={limit}', timeout=5)
        if response.status_code == 200:
            return response.json()
    except Exception:
        pass
    return {'count': 0, 'events': []}


@st.cache_data(ttl=5)
def fetch_stream_status(api_base: str):
    try:
        for endpoint in ['/stream/status', '/status', '/info']:
            response = requests.get(f'{api_base}{endpoint}', timeout=5)
            if response.status_code == 200:
                return response.json()
    except Exception:
        pass
    return {
        'active': False,
        'last_event_received': None,
        'events_buffered': 0,
        'status': 'offline',
        'current_source': None,
    }

status = {
    'active': False,
    'last_event_received': None,
    'events_buffered': 0,
    'status': 'unknown',
    'current_source': None,
}
last_updated = None

data = fetch_events(api_base, limit)
events = data.get('events', [])
count = data.get('count', 0)

status = fetch_stream_status(api_base)
last_updated = datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S UTC')

if last_updated:
    st.caption(f'Last updated: {last_updated}')

total_detections = sum(len(e.get('detections', [])) for e in events)
unique_visitors = len({e.get('visitor_id') for e in events if e.get('visitor_id')})
avg_confidence = (
    sum(e.get('confidence', 0.0) for e in events) / len(events)
    if events
    else 0.0
)

metric_cols = st.columns(4)
metric_cols[0].metric('Recent events', count)
metric_cols[1].metric('Unique visitors', unique_visitors)
metric_cols[2].metric('Total detections', total_detections)
metric_cols[3].metric('Avg confidence', f'{avg_confidence:.2f}')

status_cols = st.columns(4)
status_cols[0].metric('Live ingestion', 'Active' if status.get('active') else 'Idle')
status_cols[1].metric('Source status', status.get('status', 'unknown'))
status_cols[2].metric('Buffered events', status.get('events_buffered', 0))
status_cols[3].metric('Last event', status.get('last_event_received') or 'N/A')

if status.get('current_source'):
    st.caption(f"Current source: {status.get('current_source')}")

st.markdown('### Latest ingestion results')
cam_events = [e for e in events if e.get('camera_id') == camera_id]
display_mode = st.selectbox('Display format', ['Table', 'JSON'], index=0)

if cam_events:
    if display_mode == 'Table':
        table_data = []
        for e in cam_events:
            table_data.append(
                {
                    'Event ID': e.get('event_id'),
                    'Timestamp': e.get('timestamp'),
                    'Type': e.get('event_type'),
                    'Visitor': e.get('visitor_id'),
                    'Dwell (ms)': e.get('dwell_ms'),
                    'Confidence': f"{e.get('confidence', 0.0):.2f}",
                    'Zone': e.get('zone_id') or 'N/A',
                    'Detections': len(e.get('detections', [])),
                }
            )
        st.dataframe(table_data, use_container_width=True)
        if st.checkbox('Show raw JSON data'):
            st.json({'count': len(cam_events), 'events': cam_events})
    else:
        st.json({'count': len(cam_events), 'events': cam_events})
else:
    st.write('No results yet. Click Start ingest and wait for events to appear.')

st.markdown(f'_Data refresh interval: {refresh_secs} seconds. Press Refresh for an immediate update._')
