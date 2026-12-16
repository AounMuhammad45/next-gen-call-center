from collections import defaultdict
from datetime import datetime, timezone
from typing import Any, Dict, Optional, Set

from fastapi import WebSocket


class ConnectionManager:
    """Tenant-isolated WebSocket manager for real-time agent, supervisor, and dialer events."""

    def __init__(self):
        self._tenant_connections: Dict[str, Set[WebSocket]] = defaultdict(set)
        self._user_connections: Dict[str, Set[WebSocket]] = defaultdict(set)
        self._platform_connections: Set[WebSocket] = set()
        self._socket_meta: Dict[WebSocket, Dict[str, Any]] = {}

    async def connect(
        self,
        websocket: WebSocket,
        user_id: str,
        role: str,
        tenant_id: Optional[str],
    ) -> None:
        await websocket.accept()
        self._socket_meta[websocket] = {
            "user_id": user_id,
            "role": role,
            "tenant_id": tenant_id,
            "connected_at": datetime.now(timezone.utc).isoformat(),
        }
        self._user_connections[user_id].add(websocket)
        if tenant_id:
            self._tenant_connections[tenant_id].add(websocket)
        if role == "super_admin":
            self._platform_connections.add(websocket)

    def disconnect(self, websocket: WebSocket) -> None:
        meta = self._socket_meta.pop(websocket, None)
        if not meta:
            return
        self._user_connections[meta["user_id"]].discard(websocket)
        if meta["tenant_id"]:
            self._tenant_connections[meta["tenant_id"]].discard(websocket)
        self._platform_connections.discard(websocket)

    async def send_to_user(self, user_id: str, event: str, payload: Dict[str, Any]) -> None:
        message = {
            "event": event,
            "payload": payload,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        dead = []
        for ws in list(self._user_connections.get(user_id, set())):
            try:
                await ws.send_json(message)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.disconnect(ws)

    async def broadcast_to_tenant(
        self,
        tenant_id: str,
        event: str,
        payload: Dict[str, Any],
        roles: Optional[Set[str]] = None,
    ) -> None:
        message = {
            "event": event,
            "payload": payload,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        dead = []
        for ws in list(self._tenant_connections.get(tenant_id, set())):
            meta = self._socket_meta.get(ws)
            if roles and meta and meta.get("role") not in roles:
                continue
            try:
                await ws.send_json(message)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.disconnect(ws)

    async def broadcast_platform(self, event: str, payload: Dict[str, Any]) -> None:
        message = {
            "event": event,
            "payload": payload,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        dead = []
        for ws in list(self._platform_connections):
            try:
                await ws.send_json(message)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.disconnect(ws)

    def stats(self) -> Dict[str, int]:
        return {
            "total_connections": len(self._socket_meta),
            "active_tenants": sum(1 for conns in self._tenant_connections.values() if conns),
            "platform_admins_connected": len(self._platform_connections),
        }


ws_manager = ConnectionManager()
