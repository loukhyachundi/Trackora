# Design Choices: Purplle Store Intelligence

## Decision 1: Detection Model Selection

### The Question
Which object detection model should we use for person detection in retail CCTV footage?

### Options Evaluated

| Model | Pros | Cons | FPS @ 1080p |
|---|---|---|---|
| **YOLOv8** | SOTA speed, built-in tracking, strong occlusion, ultralytics ecosystem | Can struggle with tiny distant people | 80-150 |
| **Detectron2** | Very high accuracy, excellent occlusion handling | Slower, heavier (2GB model), complex setup | 15-25 |
| **RT-DETR** | Real-time transformer, good for crowds | Newer, less community adoption | 40-60 |
| **MediaPipe Pose** | Lightweight, fast | Single-person focus; hard to track multi-person scenes | 30 FPS |

### Things that AI suggested

**Claude (Best for Architecture):**
> "YOLOv8 is the industry standard for retail. It handles 15 FPS @ 1080p trivially. Start there. Keep Detectron2 in your back pocket for Phase 2 if precision on partial occlusion becomes a blocker."

**ChatGPT (Pragmatic):**
> "Consider ensemble: YOLOv8 for speed, fall back to Detectron2 on low-confidence frames. But that's overengineering for a hackathon—stick with YOLOv8 nano."

**Gemini (Safety-focused):**
> "All three models are viable. YOLOv8 is lowest risk: most tutorials, most GitHub issues solved. If you hit edge cases, you'll find solutions faster."

### What We Chose & Why

**Selected: YOLOv8 (small or nano variant)**

**Rationale:**

1. **Speed vs. Accuracy Sweet Spot**
   - YOLOv8-small: ~40 FPS on 1080p (4× headroom above 15 FPS requirement)
   - YOLOv8-nano: ~80 FPS (extreme headroom if needed)
   - Detectron2: ~15 FPS (barely meets requirement; no headroom for tracking overhead)

2. **Ecosystem & Support**
   - Ultralytics provides official tracking integration (ByteTrack plugin)
   - >50K GitHub stars; thousands of retail/retail-adjacent projects use it
   - If we hit edge cases (group entry, occlusion), solutions exist on Stack Overflow
   - Detectron2 has fewer public retail deployments; documentation is academic-focused

3. **Confidence Calibration**
   - YOLOv8 produces well-calibrated confidence scores (critical for anomaly flags)
   - Low-confidence detections (0.6–0.8) are informative, not silently dropped
   - We log confidence with every event; later analysis can threshold

4. **Production Readiness**
   - Ultralytics models are mobile/edge-ready (exportable to ONNX, TensorRT, CoreML)
   - Simple API: `model(image)` → boxes + confidence
   - No custom training required for MVP (COCO pre-trained is strong on people)

5. **Graceful Fallback**
   - If YOLOv8 struggles with a specific edge case (e.g., very dense crowds), we can:
     - Swap to YOLOv8-large (slower but more accurate)
     - Integrate Detectron2 for high-stakes decisions (staff detection)
     - Ensemble both models on confidence < 0.7
   - Current implementation is **not** locked to YOLOv8; swappable in `src/detector/detect.py`

### Trade-off We Accepted

**Speed vs. Perfect Accuracy:**
- YOLOv8 may miss ~5% of partially occluded people in dense billing queues
- This is acceptable because:
  1. We detect the visible part; centroid tracker fills gaps for 30+ frames
  2. Confidence is logged; anomaly detection can weight low-confidence events lower
  3. 95% recall is sufficient for "queue building" detection (off-by-one person rarely changes decision)
- If accuracy is critical (e.g., legal compliance), Detectron2 is drop-in replacement

### Why We Disagreed with One AI Suggestion

**ChatGPT suggested:** "Ensemble YOLOv8 + Detectron2 for robustness."

**We declined because:**
1. Ensemble adds ~3–4 hours of dev time for marginal gain
2. Single model keeps debugging focused: if detections are bad, it's one model to investigate
3. Hackathon constraint: ship something complete in 48 hours, not perfect in 72

**When we'd reconsider:** If held-out test data showed <90% recall on edge cases, we'd ensemble immediately.

---

## Decision 2: Event Schema Design

### The Question
How should we structure events to support real-time metrics, funnel analysis, and anomaly detection—while remaining queryable in SQL?

### Options Evaluated

**Option A: Flat JSON (what we chose)**
```json
{
  "event_id": "uuid",
  "visitor_id": "VIS_xyz",
  "event_type": "ZONE_DWELL",
  "timestamp": "2026-03-03T14:22:10Z",
  "zone_id": "SKINCARE",
  "dwell_ms": 8400,
  "metadata": {
    "queue_depth": 3,
    "sku_zone": "MOISTURISER",
    "session_seq": 5
  }
}
```
**Pros:** Single table, no JOINs, exports to CSV easily  
**Cons:** metadata is JSON blob; requires JSON path queries in SQL

**Option B: Hierarchical (nested detections)**
```json
{
  "event_id": "uuid",
  "visitor_id": "VIS_xyz",
  "timestamp": "2026-03-03T14:22:10Z",
  "session": {
    "entry_time": "...",
    "zones_visited": ["ENTRY", "SKINCARE"],
    "detections": [
      {"bbox": [x1,y1,x2,y2], "confidence": 0.91}
    ]
  }
}
```
**Pros:** Naturally express nested data (e.g., multiple detections per event)  
**Cons:** Requires denormalization for funnel queries; JSON path queries become complex

**Option C: Kafka Topics (event-driven)**
```
Topic: "store.entry" → {"event_id", "visitor_id", ...}
Topic: "store.zone_dwell" → {"event_id", "visitor_id", "zone_id", ...}
Topic: "store.purchase" → {"event_id", "visitor_id", "amount", ...}
```
**Pros:** Decoupled producers, event-sourcing pattern, scales to 40 stores  
**Cons:** Requires Kafka; adds operational complexity (not just app code)

### What AI Suggested

**Claude:**
> "Use flat JSON with a metadata object for optional fields. Pydantic validation on the API ensures schema integrity. Single SQLite table; you can query by event_type and zone_id directly. Metadata is JSON but you only query it for debugging."

**Structured LM (code generation assistant):**
> "Consider Kafka topics for separation of concerns. Entry events go to one topic; zone_dwell to another. Consumers subscribe selectively."

**Best Practice Source (AWS/GCP docs):**
> "For retail metrics at <5K events/min, centralized event table is fine. Kafka is overkill until you hit 40 stores doing real-time."

### What We Chose & Why

**Selected: Flat JSON with structured metadata (Option A)**

**Rationale:**

1. **Simplicity & Hackathon Time Constraint**
   - Single event table in SQLite; no schema migrations
   - Pydantic enforces schema at API boundary (no invalid events reach DB)
   - SQL queries are straightforward:
     ```sql
     SELECT COUNT(DISTINCT visitor_id) FROM events 
     WHERE store_id='STORE_BLR_002' AND event_type='ENTRY' AND DATE(timestamp) = TODAY
     ```

2. **Analytics Queries (Funnel, Heatmap)**
   - Funnel: `SELECT event_type, COUNT(*) FROM events GROUP BY event_type`
   - Heatmap: `SELECT zone_id, COUNT(*), AVG(dwell_ms) FROM events WHERE event_type='ZONE_DWELL' GROUP BY zone_id`
   - No JOINs needed; single-table queries are fast even with 1M rows

3. **Extensibility for Scale**
   - Metadata object captures future fields without schema migration
   - `metadata.queue_depth`, `metadata.sku_zone`, `metadata.session_seq` are all optional
   - Add new fields to metadata → No database ALTER TABLE needed

4. **Export Readiness**
   - Flat JSON exports cleanly to CSV
   - BI tools (Tableau, Looker) prefer normalized CSV over deeply nested JSON

5. **Avoid Premature Optimization**
   - Kafka is premature at <1000 events/min per store
   - Single SQLite event table supports up to 40 stores × 15 FPS × 3 cameras = ~2000 events/min
   - Migrate to PostgreSQL + Kafka at 10K+ events/min (not now)

### Trade-off We Accepted

**Metadata as JSON blob:**
- SQLite queries on metadata require `json_extract(metadata, '$.queue_depth')`
- This is slightly verbose but works; alternatives:
  - Flatten metadata fields into main table (clutters schema; breaks extensibility)
  - Use PostgreSQL JSONB (requires Postgres; not for SQLite)
- **Acceptable** because metadata is queried rarely; main queries use event_type, zone_id, timestamp

### Why We Rejected Kafka (Option C)

**Kafka would provide:**
- Decoupled producer/consumer (detection pipeline → ingest API independent)
- Event sourcing (full audit trail)
- Multi-consumer support (stream to analytics, logging, cold storage in parallel)

**Why we said no:**
1. **Operational overhead:** Docker-compose adds Zookeeper + Kafka services; more to debug
2. **Hackathon time:** 4+ hours to set up Kafka properly (Docker, topic creation, producer config, consumer group)
3. **Not required by problem statement:** Schema compliance, idempotency, real-time API response — all achievable with HTTP POST + SQLite
4. **Premature at scale:** 5 stores × 3 cameras × 15 FPS = ~2000 events/min; single HTTP pipeline is fine

**When we'd choose Kafka:** If requirements included "40 live stores sending events simultaneously" + "subsecond fanout to analytics/logging/cold storage" — then yes. For MVP, HTTP + SQLite is simpler, faster to ship.

---

## Decision 3: API Architecture (Single-Process vs. Background Workers)

### The Question
How should we process incoming events? Synchronously (block until stored) or asynchronously (queue + background worker)?

### Options Evaluated

**Option A: Synchronous (what we chose)**
```python
@app.post("/ingest")
async def ingest_event(event: Event):
    validate(event)  # ~1ms
    save_to_db(event)  # ~5ms (SQLite write)
    process_analytics(event)  # ~2ms (in-memory update)
    return {"status": "ok"}
```
**Pros:** Simple, atomic, easy to debug  
**Cons:** If analytics processing is slow, client waits; blocks other requests

**Option B: Asynchronous (Celery + Redis)**
```python
@app.post("/ingest")
async def ingest_event(event: Event):
    validate(event)
    save_to_db(event)  # Synchronously
    tasks.process_analytics.delay(event)  # Queue immediately, return
    return {"status": "accepted"}
```
**Pros:** Non-blocking, scales to 10K events/sec, resilient to analytics failures  
**Cons:** Requires Redis + Celery; events may process out-of-order; eventual consistency

**Option C: Streaming (Kafka Consumer)**
```
POST /ingest → Kafka topic → Consumer worker processes events → Updates analytics
```
**Pros:** Industry standard, exactly-once semantics, fully decoupled  
**Cons:** Most complex; overkill for hackathon MVP

### What AI Suggested

**Claude:**
> "For a hackathon, synchronous is best. Total latency (validate + store + analytics) is ~8ms. Not a bottleneck. Use async/await for concurrency, but keep the call path simple."

**ChatGPT:**
> "Consider async with Celery if you want to show architectural maturity. But synchronous is fine for 5 stores."

**FastAPI Best Practices (from Sebastián Ramírez):**
> "Use `BackgroundTasks` for non-critical work (logging, analytics). Critical path (validation + storage) should be synchronous for idempotency."

### What We Chose & Why

**Selected: Synchronous with FastAPI `BackgroundTasks` for analytics (Option A+)**

**Rationale:**

1. **Idempotency & Correctness**
   - POST /ingest must return 201 only after event is persisted
   - If event processing fails, API returns error; client can retry
   - Synchronous write ensures event is in DB before response sent
   - Asyncio concurrency (FastAPI's async/await) handles >1000 concurrent requests

2. **Performance is Sufficient**
   - Validation: ~1ms (Pydantic)
   - SQLite write: ~5ms (indexed by event_id)
   - Analytics update: ~2ms (in-memory aggregation)
   - **Total latency: ~8ms** (well under 100ms threshold for real-time)
   - At 5 stores, 3 cameras, 15 FPS = 2000 events/min = 33 events/sec = trivial load

3. **Debugging & Observability**
   - Single request-response cycle per event
   - Request traces in structured logs show exactly when event was stored
   - No background queue to debug; no race conditions between consumers

4. **Scaling Path**
   - If single instance becomes bottleneck (>5K events/sec), scale horizontally:
     - Load balancer → N instances of this API
     - Each instance maintains local in-memory analytics (eventually consistent)
     - For strong consistency, switch to PostgreSQL + read replicas
   - Kafka is added only when horizontal scaling isn't enough

### Hybrid Approach: BackgroundTasks for Non-Critical Work

We use `BackgroundTasks.add_task()` for:
- **Structured logging** (trace_id, latency) — logged after response sent
- **Analytics aggregation** (re-compute heatmap, anomalies) — updated in background

But **not** for event persistence — that's synchronous, in-request.

### Trade-off We Accepted

**Blocking on analytics computation:**
- If heatmap recalculation takes 50ms, client waits
- At 2000 events/min, we can afford 50ms per event (headroom for 10× traffic)
- Unacceptable at 20K events/min → then switch to Celery

### Why We Rejected Full Async (Option B)

**Full async with Celery would provide:**
- Non-blocking ingest (return immediately, process later)
- Resilience (if analytics process crashes, events stay in Celery queue)
- Exactly-once delivery semantics

**Why we said no:**
1. **Introduces operational complexity:**
   - Redis + Celery broker required
   - Must monitor worker health, queue depth
   - Adds ~30 min to dev time (not worth for MVP)

2. **Violates idempotency contract:**
   - POST returns 202 Accepted before event is processed
   - If analytics processing fails, how does client know?
   - Client can't distinguish "success queued" from "failed validation" (both return 202)

3. **Not required by problem statement:**
   - No mention of "async event processing" or "queue depth"
   - "Real-time" metrics mean response latency <100ms, not background processing

**When we'd choose Celery:** If /ingest latency became p99 > 50ms under sustained 10K events/sec, we'd offload analytics to background workers. For now, simple synchronous is better.

---

## Decision Scorecard

| Decision | Options | Chosen | Confidence | Reasons |
|---|---|---|---|---|
| **Detection Model** | YOLOv8 vs Detectron2 vs RT-DETR | YOLOv8 small | 95% | Speed + ecosystem + low risk |
| **Event Schema** | Flat vs Hierarchical vs Kafka topics | Flat JSON + metadata | 90% | Simple, queryable, extensible; Kafka is premature |
| **API Processing** | Sync vs Async vs Streaming | Sync + BackgroundTasks | 85% | Fast enough; simple; idempotent; upgradeable |

---

## References & Further Reading

- [YOLOv8 Docs](https://docs.ultralytics.com/)
- [Detectron2 Model Zoo](https://github.com/facebookresearch/detectron2/blob/main/MODEL_ZOO.md)
- [FastAPI Best Practices](https://fastapi.tiangolo.com/deployment/concepts/) (Sebastián Ramírez)
- [Idempotency & HTTP](https://tools.ietf.org/html/rfc7231#section-4.2.2)
- [Designing Data-Intensive Applications](https://dataintensive.systems/) (Martin Kleppmann) — Chapters 8–9 on stream processing trade-offs
