from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Any
from fastapi import WebSocket


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class EventBus:
    """Thread-safe async WebSocket & in-process event broadcaster."""

    def __init__(self) -> None:
        self._connections: set[WebSocket] = set()
        self._listeners: list[asyncio.Queue[dict[str, Any]]] = []
        self._lock = asyncio.Lock()

    async def connect(self, websocket: WebSocket) -> None:
        await websocket.accept()
        async with self._lock:
            self._connections.add(websocket)

    async def disconnect(self, websocket: WebSocket) -> None:
        async with self._lock:
            self._connections.discard(websocket)

    def subscribe_queue(self) -> asyncio.Queue[dict[str, Any]]:
        q: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=256)
        self._listeners.append(q)
        return q

    def unsubscribe_queue(self, q: asyncio.Queue[dict[str, Any]]) -> None:
        if q in self._listeners:
            self._listeners.remove(q)

    async def emit(self, event_type: str, payload: dict[str, Any]) -> None:
        envelope = {
            "type": event_type,
            "timestamp": utc_now_iso(),
            "payload": payload,
        }
        for q in list(self._listeners):
            try:
                q.put_nowait(envelope)
            except asyncio.QueueFull:
                pass

        async with self._lock:
            targets = list(self._connections)

        stale: list[WebSocket] = []
        for ws in targets:
            try:
                await ws.send_json(envelope)
            except Exception:
                stale.append(ws)
        if stale:
            async with self._lock:
                for ws in stale:
                    self._connections.discard(ws)
