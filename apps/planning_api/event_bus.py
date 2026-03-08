"""In-process event bus for SSE streaming."""

import asyncio
from dataclasses import dataclass, field
from typing import Any
from datetime import datetime


@dataclass
class PlanningEvent:
    event_type: str       # e.g. "status_changed", "coa_generated", "nl_response", "fragord_applied"
    session_id: str
    payload: dict
    timestamp: str = field(default_factory=lambda: datetime.utcnow().isoformat())


class EventBus:
    """Singleton event bus with per-session asyncio queues."""
    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._queues: dict[str, list[asyncio.Queue]] = {}
        return cls._instance

    def subscribe(self, session_id: str) -> asyncio.Queue:
        """Subscribe to events for a session."""
        q: asyncio.Queue = asyncio.Queue(maxsize=100)
        self._queues.setdefault(session_id, []).append(q)
        return q

    def unsubscribe(self, session_id: str, q: asyncio.Queue):
        """Unsubscribe from events for a session."""
        if session_id in self._queues:
            try:
                self._queues[session_id].remove(q)
            except ValueError:
                pass

    async def publish(self, event: PlanningEvent):
        """Publish an event to all subscribers."""
        for q in self._queues.get(event.session_id, []):
            try:
                q.put_nowait(event)
            except asyncio.QueueFull:
                pass


event_bus = EventBus()
