#!/usr/bin/env python3
"""Isolated, zero-dependency Authoritative DNS Leak Responder + localhost HTTP lookup API.

Safety & Isolation Guarantees:
- Zero access to bot .env, BOT_TOKEN, DATABASE_URL, or Remnawave credentials.
- Binds DNS strictly to DNS_LEAK_BIND_IP:53 (never 0.0.0.0 unless explicitly forced),
  avoiding any collision with systemd-resolved (127.0.0.53:53).
- Only answers A queries matching `<nonce>.<token>.<DNS_LEAK_DOMAIN>`; refuses/NXDOMAINs
  all other domains so it can never be abused as an open DNS resolver.
- Binds lookup HTTP server strictly to 127.0.0.1:8053.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import socket
import struct
import time
from collections import OrderedDict

BIND_IP = os.environ.get("DNS_LEAK_BIND_IP", "").strip()
DNS_PORT = int(os.environ.get("DNS_LEAK_PORT", "53"))
HTTP_HOST = os.environ.get("DNS_LEAK_HTTP_HOST", "127.0.0.1").strip()
HTTP_PORT = int(os.environ.get("DNS_LEAK_HTTP_PORT", "8053"))
LEAK_DOMAIN = os.environ.get("DNS_LEAK_DOMAIN", "").strip().lower().rstrip(".")
ANSWER_IP = os.environ.get("DNS_LEAK_ANSWER_IP", "").strip() or BIND_IP or "127.0.0.1"

TTL_SECONDS = 120
MAX_TOKENS = 5000
TOKEN_RE = re.compile(r"^[a-f0-9]{16,32}$")

# OrderedDict[token, dict[resolver_ip, last_seen_ts]]
_HITS: OrderedDict[str, dict[str, float]] = OrderedDict()


def _prune_hits(now: float) -> None:
    stale = [tok for tok, ips in _HITS.items() if not ips or (now - max(ips.values())) > TTL_SECONDS]
    for tok in stale:
        _HITS.pop(tok, None)
    while len(_HITS) > MAX_TOKENS:
        _HITS.popitem(last=False)


def _record_hit(token: str, resolver_ip: str) -> None:
    now = time.time()
    _prune_hits(now)
    bucket = _HITS.get(token)
    if bucket is None:
        bucket = {}
        _HITS[token] = bucket
    else:
        _HITS.move_to_end(token)
    if len(bucket) < 16 or resolver_ip in bucket:
        bucket[resolver_ip] = now


def _parse_qname(packet: bytes, offset: int = 12) -> tuple[str, int]:
    labels: list[str] = []
    pos = offset
    length = len(packet)
    while pos < length:
        ln = packet[pos]
        if ln == 0:
            pos += 1
            break
        if (ln & 0xC0) == 0xC0:
            pos += 2
            break
        pos += 1
        if pos + ln > length:
            return "", length
        labels.append(packet[pos : pos + ln].decode("ascii", errors="ignore").lower())
        pos += ln
    return ".".join(labels), pos


def _extract_token(qname: str) -> str:
    if not LEAK_DOMAIN or not qname:
        return ""
    suffix = f".{LEAK_DOMAIN}"
    if not qname.endswith(suffix):
        return ""
    sub = qname[: -len(suffix)]
    parts = [p for p in sub.split(".") if p]
    for part in reversed(parts):
        if TOKEN_RE.match(part):
            return part
    return ""


def _build_dns_reply(query: bytes, resolver_ip: str) -> bytes:
    if len(query) < 12:
        return b""
    tx_id = query[:2]
    flags_in = struct.unpack("!H", query[2:4])[0]
    rd = flags_in & 0x0100
    qname, qend = _parse_qname(query, 12)
    if qend + 4 > len(query):
        return b""

    question = query[12 : qend + 4]
    qtype, qclass = struct.unpack("!HH", query[qend : qend + 4])
    token = _extract_token(qname)

    if not token:
        # Refuse / NXDOMAIN for anything outside our leak domain (never act as open resolver)
        flags_out = 0x8400 | rd | 0x0003  # QR=1, AA=1, RCODE=3 (NXDOMAIN)
        header = struct.pack("!HHHHHH", struct.unpack("!H", tx_id)[0], flags_out, 1, 0, 0, 0)
        return header + question

    _record_hit(token, resolver_ip)
    flags_out = 0x8400 | rd  # QR=1, AA=1, RCODE=0 (NOERROR)

    if qtype == 1 and qclass == 1:  # A IN
        header = struct.pack("!HHHHHH", struct.unpack("!H", tx_id)[0], flags_out, 1, 1, 0, 0)
        rdata = socket.inet_aton(ANSWER_IP)
        answer = struct.pack("!HHHIH", 0xC00C, 1, 1, 10, 4) + rdata
        return header + question + answer

    header = struct.pack("!HHHHHH", struct.unpack("!H", tx_id)[0], flags_out, 1, 0, 0, 0)
    return header + question


class _DnsUdpProtocol(asyncio.DatagramProtocol):
    def connection_made(self, transport: asyncio.DatagramTransport) -> None:
        self.transport = transport

    def datagram_received(self, data: bytes, addr: tuple[str, int]) -> None:
        reply = _build_dns_reply(data, addr[0])
        if reply:
            self.transport.sendto(reply, addr)


async def _handle_dns_tcp(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    try:
        peer = writer.get_extra_info("peername")
        peer_ip = peer[0] if peer else ""
        raw_len = await asyncio.wait_for(reader.readexactly(2), timeout=3.0)
        msg_len = struct.unpack("!H", raw_len)[0]
        if 12 <= msg_len <= 4096:
            data = await asyncio.wait_for(reader.readexactly(msg_len), timeout=3.0)
            reply = _build_dns_reply(data, peer_ip)
            if reply:
                writer.write(struct.pack("!H", len(reply)) + reply)
                await writer.drain()
    except Exception:
        pass
    finally:
        writer.close()


async def _handle_http_lookup(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    try:
        req_line = await asyncio.wait_for(reader.readline(), timeout=2.0)
        parts = req_line.decode("ascii", errors="ignore").split()
        status = "404 Not Found"
        body = {"ok": False, "resolvers": []}
        if len(parts) >= 2 and parts[0] == "GET" and parts[1].startswith("/lookup/"):
            tok = parts[1].split("/lookup/", 1)[1].split("?", 1)[0].strip().lower()
            if TOKEN_RE.match(tok):
                now = time.time()
                _prune_hits(now)
                bucket = _HITS.get(tok, {})
                status = "200 OK"
                body = {
                    "ok": True,
                    "resolvers": [
                        {"ip": ip, "seen_at": int(ts)}
                        for ip, ts in sorted(bucket.items(), key=lambda x: x[1], reverse=True)
                    ],
                }
            else:
                status = "400 Bad Request"
        payload = json.dumps(body).encode("utf-8")
        headers = (
            f"HTTP/1.1 {status}\r\n"
            "Content-Type: application/json\r\n"
            f"Content-Length: {len(payload)}\r\n"
            "Connection: close\r\n\r\n"
        ).encode("ascii")
        writer.write(headers + payload)
        await writer.drain()
    except Exception:
        pass
    finally:
        writer.close()


async def main() -> None:
    if not BIND_IP or not LEAK_DOMAIN:
        raise SystemExit(
            "DNS_LEAK_BIND_IP (server public IP) and DNS_LEAK_DOMAIN (e.g. leak.example.com) must be set."
        )
    loop = asyncio.get_running_loop()
    udp_transport, _ = await loop.create_datagram_endpoint(
        _DnsUdpProtocol,
        local_addr=(BIND_IP, DNS_PORT),
    )
    tcp_server = await asyncio.start_server(_handle_dns_tcp, BIND_IP, DNS_PORT)
    http_server = await asyncio.start_server(_handle_http_lookup, HTTP_HOST, HTTP_PORT)
    print(f"DNS Leak Responder listening on {BIND_IP}:{DNS_PORT} (domain={LEAK_DOMAIN}), HTTP {HTTP_HOST}:{HTTP_PORT}")
    try:
        async with tcp_server, http_server:
            await asyncio.Future()
    finally:
        udp_transport.close()


if __name__ == "__main__":
    asyncio.run(main())
