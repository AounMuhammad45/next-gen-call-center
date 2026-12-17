from datetime import datetime, timezone
import hashlib
import hmac
from typing import Optional, Tuple
from urllib.parse import quote, urlparse

import httpx

from app.core.config import settings


def _sign(key: bytes, msg: str) -> bytes:
    return hmac.new(key, msg.encode("utf-8"), hashlib.sha256).digest()


def _get_signature_key(secret_key: str, date_stamp: str, region_name: str, service_name: str = "s3") -> bytes:
    k_date = _sign(("AWS4" + secret_key).encode("utf-8"), date_stamp)
    k_region = _sign(k_date, region_name)
    k_service = _sign(k_region, service_name)
    return _sign(k_service, "aws4_request")


class S3RecordingStorage:
    """
    Lightweight AWS Signature v4 S3-compatible client (supports AWS S3, Cloudflare R2, Tigris, MinIO)
    with zero heavy SDK dependencies for Vercel serverless compatibility.
    """

    @property
    def is_configured(self) -> bool:
        return bool(
            settings.AWS_ACCESS_KEY_ID
            and settings.AWS_SECRET_ACCESS_KEY
            and (settings.AWS_ENDPOINT_URL_S3 or settings.S3_RECORDINGS_BUCKET)
        )

    def _build_url(self, bucket: str, key: str) -> Tuple[str, str, str]:
        clean_key = key.lstrip("/")
        encoded_key = quote(clean_key, safe="/")
        if settings.AWS_ENDPOINT_URL_S3:
            base = settings.AWS_ENDPOINT_URL_S3.rstrip("/")
            parsed = urlparse(base)
            url = f"{base}/{bucket}/{encoded_key}"
            canonical_uri = f"/{bucket}/{encoded_key}"
            host = parsed.netloc
        else:
            region = settings.AWS_REGION or "us-east-1"
            host = f"{bucket}.s3.{region}.amazonaws.com"
            url = f"https://{host}/{encoded_key}"
            canonical_uri = f"/{encoded_key}"
        return url, host, canonical_uri

    def _sigv4_headers(
        self,
        method: str,
        host: str,
        canonical_uri: str,
        payload_hash: str,
        content_type: Optional[str] = None,
    ) -> dict:
        now = datetime.now(timezone.utc)
        amz_date = now.strftime("%Y%m%dT%H%M%SZ")
        date_stamp = now.strftime("%Y%m%d")
        region = settings.AWS_REGION or "us-east-1"

        headers_map = {
            "host": host,
            "x-amz-content-sha256": payload_hash,
            "x-amz-date": amz_date,
        }
        if content_type:
            headers_map["content-type"] = content_type

        sorted_keys = sorted(headers_map.keys())
        canonical_headers = "".join(f"{k}:{headers_map[k]}\n" for k in sorted_keys)
        signed_headers = ";".join(sorted_keys)

        canonical_request = "\n".join(
            [method, canonical_uri, "", canonical_headers, signed_headers, payload_hash]
        )
        credential_scope = f"{date_stamp}/{region}/s3/aws4_request"
        string_to_sign = "\n".join(
            [
                "AWS4-HMAC-SHA256",
                amz_date,
                credential_scope,
                hashlib.sha256(canonical_request.encode("utf-8")).hexdigest(),
            ]
        )
        signing_key = _get_signature_key(settings.AWS_SECRET_ACCESS_KEY, date_stamp, region, "s3")
        signature = hmac.new(signing_key, string_to_sign.encode("utf-8"), hashlib.sha256).hexdigest()

        auth_header = (
            f"AWS4-HMAC-SHA256 Credential={settings.AWS_ACCESS_KEY_ID}/{credential_scope}, "
            f"SignedHeaders={signed_headers}, Signature={signature}"
        )
        out = {
            "x-amz-date": amz_date,
            "x-amz-content-sha256": payload_hash,
            "Authorization": auth_header,
        }
        if content_type:
            out["Content-Type"] = content_type
        return out

    async def upload_bytes(
        self,
        key: str,
        data: bytes,
        content_type: str = "audio/wav",
        bucket: Optional[str] = None,
    ) -> Tuple[bool, str]:
        if not self.is_configured:
            return False, "S3 credentials not configured"
        target_bucket = bucket or settings.S3_RECORDINGS_BUCKET
        url, host, canonical_uri = self._build_url(target_bucket, key)
        payload_hash = hashlib.sha256(data).hexdigest()
        headers = self._sigv4_headers("PUT", host, canonical_uri, payload_hash, content_type=content_type)
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.put(url, content=data, headers=headers)
                if resp.status_code in (200, 201, 204):
                    return True, url
                return False, f"S3 PUT failed ({resp.status_code}): {resp.text[:160]}"
        except Exception as exc:
            return False, f"S3 upload error: {type(exc).__name__}"

    async def download_bytes(self, key: str, bucket: Optional[str] = None) -> Tuple[Optional[bytes], str]:
        if not self.is_configured:
            return None, "S3 credentials not configured"
        target_bucket = bucket or settings.S3_RECORDINGS_BUCKET
        url, host, canonical_uri = self._build_url(target_bucket, key)
        payload_hash = hashlib.sha256(b"").hexdigest()
        headers = self._sigv4_headers("GET", host, canonical_uri, payload_hash)
        try:
            async with httpx.AsyncClient(timeout=20.0) as client:
                resp = await client.get(url, headers=headers)
                if resp.status_code == 200:
                    return resp.content, "ok"
                return None, f"S3 GET failed ({resp.status_code})"
        except Exception as exc:
            return None, f"S3 download error: {type(exc).__name__}"

    def get_status(self) -> dict:
        return {
            "configured": self.is_configured,
            "endpoint": settings.AWS_ENDPOINT_URL_S3 or f"https://s3.{settings.AWS_REGION}.amazonaws.com",
            "bucket": settings.S3_RECORDINGS_BUCKET,
            "region": settings.AWS_REGION,
        }


s3_recording_storage = S3RecordingStorage()
