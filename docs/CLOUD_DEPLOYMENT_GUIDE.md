# NEXTGEN DIALER — Cloud VPS Deployment & SIP Networking Guide

## 1. Recommended VPS Sizing (20+ Agents per Company)

| Tier | Concurrent Agents | vCPU | RAM | Storage | Notes |
|---|---|---|---|---|---|
| Initial Production | Up to 40 (e.g., 2 companies × 20 agents) | 4 vCPU | 8 GB | 80 GB NVMe | Single VPS with Docker Compose |
| Multi-Tenant Growth | 100–250 agents | 8 vCPU | 16 GB | 250 GB NVMe | Separate Asterisk media node + managed PostgreSQL |
| Enterprise Scale | 500+ agents | Dedicated cluster | 32+ GB | S3/GCS recordings | Kamailio/OpenSIPS SBC in front of multiple Asterisk nodes, horizontally scaled FastAPI + Redis Pub/Sub |

## 2. HTTPS / TLS Setup (Nginx + Let's Encrypt)

1. Point your domain (e.g., `dialer.yourdomain.com`) to the VPS public IPv4 address.
2. Provision certificates with Certbot:
   ```bash
   sudo certbot certonly --standalone -d dialer.yourdomain.com
   mkdir -p nginx/certs asterisk/config/keys
   cp /etc/letsencrypt/live/dialer.yourdomain.com/fullchain.pem nginx/certs/fullchain.pem
   cp /etc/letsencrypt/live/dialer.yourdomain.com/privkey.pem nginx/certs/privkey.pem
   cp /etc/letsencrypt/live/dialer.yourdomain.com/fullchain.pem asterisk/config/keys/asterisk.pem
   cp /etc/letsencrypt/live/dialer.yourdomain.com/privkey.pem asterisk/config/keys/asterisk.key
   ```
3. Update `.env` with `ASTERISK_WSS_URL=wss://dialer.yourdomain.com/ws-asterisk` and `ASTERISK_SIP_DOMAIN=dialer.yourdomain.com`.

## 3. SIP & WebRTC Firewall / Networking Requirements

Open ONLY the required ports on your cloud firewall (UFW / Security Group):

| Port / Protocol | Direction | Purpose |
|---|---|---|
| `80/TCP` | Inbound (Public) | HTTP -> HTTPS redirect |
| `443/TCP` | Inbound (Public) | Web UI, REST API, App WebSocket (`/ws`), WebRTC SIP WSS (`/ws-asterisk`) |
| `5060/UDP,TCP` | Inbound (SIP Provider IPs ONLY) | SIP trunk signaling |
| `5061/TCP` | Inbound (SIP Provider IPs ONLY) | SIP TLS trunk signaling |
| `10000-10200/UDP` | Inbound/Outbound | RTP / SRTP media streams (expand range to `10000-20000/UDP` for 100+ concurrent calls) |
| `5038/TCP`, `8088/TCP` | Internal Docker network ONLY | Asterisk AMI & ARI (NEVER expose publicly!) |
| `5432/TCP`, `6379/TCP` | Internal Docker network ONLY | PostgreSQL & Redis (NEVER expose publicly!) |

### NAT Traversal for Asterisk
In `asterisk/config/pjsip.conf`, uncomment and set your VPS public IP:
```ini
external_media_address=YOUR_VPS_PUBLIC_IP
external_signaling_address=YOUR_VPS_PUBLIC_IP
```
For high-volume WebRTC across strict corporate firewalls, deploy a co-located **Coturn** TURN/STUN server and configure `stunaddr` in `asterisk/config/rtp.conf`.

## 4. Health Checks & Monitoring

- Application & DB Health: `GET https://dialer.yourdomain.com/health`
- Platform Owner Live Health Dashboard: `GET /api/v1/platform/overview` (monitors PostgreSQL, Redis, active WebSockets, and live Asterisk ARI/AMI connectivity).
- Logs: `docker compose logs -f backend asterisk nginx`
