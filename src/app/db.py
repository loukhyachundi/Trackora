import os

# Support running without `sqlmodel`/`sqlalchemy` installed (useful for
# lightweight demo runs or CI environments). If those packages are present
# we'll use them; otherwise provide no-op implementations so the API still
# operates in-memory.
try:
    from sqlmodel import SQLModel, Session, create_engine
    from .models import EventModel

    DB_PATH = os.getenv('EVENTS_DB', 'sqlite:///data/events.db')
    engine = create_engine(DB_PATH, echo=False)

    def init_db():
        # create folder
        os.makedirs(os.path.dirname(DB_PATH.replace('sqlite:///', '')), exist_ok=True)
        SQLModel.metadata.create_all(engine)

    def save_event(event: dict):
        ev = EventModel(
            event_id=event.get('event_id'),
            timestamp=event.get('timestamp'),
            camera_id=event.get('camera_id'),
            frame_id=event.get('frame_id'),
            detections=event.get('detections', [])
        )
        with Session(engine) as session:
            session.add(ev)
            session.commit()
            session.refresh(ev)
        return ev

    def get_recent_events(limit: int = 50):
        with Session(engine) as session:
            q = session.exec("SELECT * FROM eventmodel ORDER BY id DESC LIMIT :limit", {'limit': limit})
            return q.fetchall()
except Exception:
    # Fallback no-op implementations
    def init_db():
        print("sqlmodel not available; skipping DB initialization")

    def save_event(event: dict):
        print("sqlmodel not available; event not persisted")
        return None

    def get_recent_events(limit: int = 50):
        return []
