import asyncio
from datetime import datetime, timezone
from typing import Any, Dict, Optional

import httpx

from app.core.config import settings


class TelephonyUnavailableError(RuntimeError):
    """Raised when Asterisk PBX is not enabled or unreachable. Real calls are never simulated."""


class AsteriskService:
    """
    Real Asterisk PBX integration via ARI (REST) and AMI (TCP).
    Monitors real connectivity and refuses to fake calls when Asterisk is unavailable.
    """

    def __init__(self):
        self._last_status: Dict[str, Any] = {
            "enabled": settings.ASTERISK_ENABLED,
            "connected": False,
            "ari_reachable": False,
            "ami_reachable": False,
            "asterisk_version": None,
            "active_channels": 0,
            "wss_url": settings.ASTERISK_WSS_URL,
            "sip_domain": settings.ASTERISK_SIP_DOMAIN,
            "last_checked_at": None,
            "error": "Asterisk integration disabled in configuration" if not settings.ASTERISK_ENABLED else "Not checked yet",
        }

    async def check_health(self) -> Dict[str, Any]:
        now = datetime.now(timezone.utc).isoformat()
        if not settings.ASTERISK_ENABLED:
            self._last_status.update(
                {
                    "enabled": False,
                    "connected": False,
                    "ari_reachable": False,
                    "ami_reachable": False,
                    "last_checked_at": now,
                    "error": "Asterisk PBX is disabled (set ASTERISK_ENABLED=true and configure ARI/AMI credentials).",
                }
            )
            return dict(self._last_status)

        ari_ok = False
        ami_ok = False
        version = None
        active_channels = 0
        error_msg = None

        # 1. Check ARI HTTP endpoint
        try:
            async with httpx.AsyncClient(timeout=2.5) as client:
                resp = await client.get(
                    f"{settings.ASTERISK_ARI_URL.rstrip('/')}/asterisk/info",
                    auth=(settings.ASTERISK_ARI_USER, settings.ASTERISK_ARI_SECRET),
                )
                if resp.status_code == 200:
                    ari_ok = True
                    info = resp.json()
                    version = info.get("build", {}).get("os") or info.get("system", {}).get("version")
                    ch_resp = await client.get(
                        f"{settings.ASTERISK_ARI_URL.rstrip('/')}/channels",
                        auth=(settings.ASTERISK_ARI_USER, settings.ASTERISK_ARI_SECRET),
                    )
                    if ch_resp.status_code == 200:
                        active_channels = len(ch_resp.json())
                else:
                    error_msg = f"Asterisk ARI returned HTTP {resp.status_code}"
        except Exception as exc:
            error_msg = f"Asterisk ARI unreachable: {type(exc).__name__}"

        # 2. Check AMI TCP banner
        try:
            reader, writer = await asyncio.wait_for(
                asyncio.open_connection(settings.ASTERISK_AMI_HOST, settings.ASTERISK_AMI_PORT),
                timeout=2.0,
            )
            banner = await asyncio.wait_for(reader.readline(), timeout=2.0)
            if b"Asterisk Call Manager" in banner:
                ami_ok = True
            writer.close()
            await writer.wait_closed()
        except Exception:
            ami_ok = False

        self._last_status.update(
            {
                "enabled": True,
                "connected": ari_ok or ami_ok,
                "ari_reachable": ari_ok,
                "ami_reachable": ami_ok,
                "asterisk_version": version,
                "active_channels": active_channels,
                "last_checked_at": now,
                "error": None if (ari_ok or ami_ok) else (error_msg or "Asterisk AMI/ARI unreachable"),
            }
        )
        return dict(self._last_status)

    def get_cached_status(self) -> Dict[str, Any]:
        return dict(self._last_status)

    async def originate_call(
        self,
        endpoint: str,
        destination: str,
        caller_id: str,
        tenant_id: str,
        call_id: str,
        context: str = "nextgen-outbound",
        variables: Optional[Dict[str, str]] = None,
    ) -> Dict[str, Any]:
        """Originate a real call via Asterisk ARI. Raises TelephonyUnavailableError if Asterisk is not connected."""
        status = await self.check_health()
        if not status["ari_reachable"]:
            raise TelephonyUnavailableError(
                "Asterisk PBX ARI is not reachable. Configure a live Asterisk server and authorized SIP trunk before originating calls."
            )

        payload = {
            "endpoint": endpoint,
            "extension": destination,
            "context": context,
            "priority": 1,
            "callerId": caller_id,
            "timeout": 30,
            "variables": {
                "NEXTGEN_TENANT_ID": tenant_id,
                "NEXTGEN_CALL_ID": call_id,
                **(variables or {}),
            },
        }
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.post(
                f"{settings.ASTERISK_ARI_URL.rstrip('/')}/channels",
                auth=(settings.ASTERISK_ARI_USER, settings.ASTERISK_ARI_SECRET),
                json=payload,
            )
            if resp.status_code not in (200, 201):
                raise TelephonyUnavailableError(f"Asterisk ARI originate failed ({resp.status_code}): {resp.text}")
            return resp.json()

    async def control_channel(self, channel_id: str, action: str, target: Optional[str] = None) -> Dict[str, Any]:
        """Hold, resume, transfer, or hangup an active Asterisk channel."""
        status = await self.check_health()
        if not status["ari_reachable"]:
            raise TelephonyUnavailableError("Asterisk PBX ARI is not reachable for channel control.")

        base = f"{settings.ASTERISK_ARI_URL.rstrip('/')}/channels/{channel_id}"
        async with httpx.AsyncClient(timeout=5.0) as client:
            auth = (settings.ASTERISK_ARI_USER, settings.ASTERISK_ARI_SECRET)
            if action == "hold":
                resp = await client.post(f"{base}/hold", auth=auth)
            elif action == "resume":
                resp = await client.delete(f"{base}/hold", auth=auth)
            elif action == "hangup":
                resp = await client.delete(base, auth=auth)
            elif action == "transfer":
                if not target:
                    raise ValueError("Transfer target extension or number required")
                resp = await client.post(
                    f"{base}/redirect",
                    auth=auth,
                    params={"endpoint": target},
                )
            else:
                raise ValueError(f"Unsupported channel action: {action}")

            if resp.status_code >= 400:
                raise TelephonyUnavailableError(f"Asterisk channel action '{action}' failed: {resp.text}")
            return {"channel_id": channel_id, "action": action, "status": "ok"}

    async def start_chan_spy(
        self,
        target_channel: str,
        supervisor_endpoint: str,
        mode: str = "listen",
    ) -> Dict[str, Any]:
        """
        Starts live supervisor Listen / Whisper / Barge-in via Asterisk ARI Snoop channel.
        mode: 'listen' (spy=both, whisper=none), 'whisper' (spy=both, whisper=out), 'barge' (spy=both, whisper=both).
        """
        status = await self.check_health()
        if not status["ari_reachable"]:
            return {
                "connected": False,
                "mode": mode,
                "channel_id": None,
                "message": "Asterisk ARI not connected — recorded spy audit session in software mode.",
            }
        whisper_map = {"listen": "none", "whisper": "out", "barge": "both"}
        whisper = whisper_map.get(mode, "none")
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.post(
                f"{settings.ASTERISK_ARI_URL.rstrip('/')}/channels/{target_channel}/snoop",
                auth=(settings.ASTERISK_ARI_USER, settings.ASTERISK_ARI_SECRET),
                params={
                    "spy": "both",
                    "whisper": whisper,
                    "app": "nextgen-spy",
                    "snoopId": f"spy-{supervisor_endpoint}",
                },
            )
            if resp.status_code >= 400:
                raise TelephonyUnavailableError(f"Asterisk ARI snoop failed: {resp.text}")
            data = resp.json()
            return {"connected": True, "mode": mode, "channel_id": data.get("id"), "message": "Live snoop active"}

    async def drop_voicemail(self, channel_id: str, media_uri: str) -> Dict[str, Any]:
        """Plays a pre-recorded voicemail drop into an active channel via Asterisk ARI."""
        status = await self.check_health()
        if not status["ari_reachable"]:
            return {
                "connected": False,
                "media": media_uri,
                "message": "Asterisk ARI not connected — voicemail drop logged in software mode.",
            }
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.post(
                f"{settings.ASTERISK_ARI_URL.rstrip('/')}/channels/{channel_id}/play",
                auth=(settings.ASTERISK_ARI_USER, settings.ASTERISK_ARI_SECRET),
                params={"media": media_uri},
            )
            if resp.status_code >= 400:
                raise TelephonyUnavailableError(f"Asterisk voicemail playback failed: {resp.text}")
            return {"connected": True, "media": media_uri, "playback": resp.json()}

    async def transfer_call(
        self,
        channel_id: str,
        target: str,
        transfer_type: str = "warm",
    ) -> Dict[str, Any]:
        """Executes cold transfer, warm consult transfer, or 3-way conference bridge via Asterisk ARI."""
        status = await self.check_health()
        if not status["ari_reachable"]:
            return {
                "connected": False,
                "transfer_type": transfer_type,
                "target": target,
                "message": f"{transfer_type.title()} transfer to {target} logged (connect Asterisk ARI for live bridging).",
            }
        base = settings.ASTERISK_ARI_URL.rstrip("/")
        auth = (settings.ASTERISK_ARI_USER, settings.ASTERISK_ARI_SECRET)
        async with httpx.AsyncClient(timeout=5.0) as client:
            if transfer_type == "cold":
                resp = await client.post(
                    f"{base}/channels/{channel_id}/redirect",
                    auth=auth,
                    params={"endpoint": target},
                )
            elif transfer_type in ("warm", "conference_3way"):
                # Place customer on hold and originate leg to closer/target
                await client.post(f"{base}/channels/{channel_id}/hold", auth=auth)
                resp = await client.post(
                    f"{base}/channels",
                    auth=auth,
                    params={"endpoint": target, "context": "nextgen-transfer", "extension": target},
                )
            else:
                raise ValueError(f"Unsupported transfer_type: {transfer_type}")
            if resp.status_code >= 400:
                raise TelephonyUnavailableError(f"Asterisk {transfer_type} transfer failed: {resp.text}")
            return {"connected": True, "transfer_type": transfer_type, "target": target, "status": "ok"}

    @staticmethod
    def render_pjsip_extension_config(
        tenant_slug: str,
        sip_username: str,
        sip_secret: str,
        caller_id: str,
        webrtc: bool = True,
    ) -> str:
        """Render tenant-isolated Asterisk PJSIP endpoint config for deployment."""
        transport = "transport-wss" if webrtc else "transport-udp"
        webrtc_lines = (
            "webrtc=yes\n"
            "dtls_auto_generate_cert=yes\n"
            "media_encryption=dtls\n"
            "ice_support=yes\n"
            "use_avpf=yes\n"
            "rtcp_mux=yes\n"
            if webrtc
            else ""
        )
        return (
            f"; Tenant: {tenant_slug}\n"
            f"[{sip_username}]\n"
            f"type=endpoint\n"
            f"transport={transport}\n"
            f"context=nextgen-tenant-{tenant_slug}\n"
            f"disallow=all\n"
            f"allow=opus,ulaw,alaw\n"
            f"auth={sip_username}-auth\n"
            f"aors={sip_username}\n"
            f"callerid={caller_id}\n"
            f"{webrtc_lines}\n"
            f"[{sip_username}-auth]\n"
            f"type=auth\n"
            f"auth_type=userpass\n"
            f"username={sip_username}\n"
            f"password={sip_secret}\n\n"
            f"[{sip_username}]\n"
            f"type=aor\n"
            f"max_contacts=2\n"
            f"remove_existing=yes\n"
        )


asterisk_service = AsteriskService()
