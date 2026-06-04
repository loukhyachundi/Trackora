import asyncio
import json
import os
from typing import Dict
import httpx

KAFKA_BOOTSTRAP = os.getenv('KAFKA_BOOTSTRAP', '')
EVENT_API_URL = os.getenv('EVENT_API_URL', 'http://127.0.0.1:8010/ingest')

async def send_via_http(event: Dict, api_url: str = EVENT_API_URL) -> None:
    async with httpx.AsyncClient() as client:
        await client.post(api_url, json=event, timeout=10.0)

async def produce_event(event: Dict) -> None:
    """Attempt to send to Kafka; if not configured, send via HTTP to local API."""
    if KAFKA_BOOTSTRAP:
        try:
            from aiokafka import AIOKafkaProducer
            producer = AIOKafkaProducer(bootstrap_servers=KAFKA_BOOTSTRAP)
            await producer.start()
            try:
                await producer.send_and_wait('store-events', json.dumps(event).encode('utf-8'))
            finally:
                await producer.stop()
            return
        except Exception:
            pass

    # fallback
    await send_via_http(event)

def produce_event_sync(event: Dict):
    asyncio.run(produce_event(event))
