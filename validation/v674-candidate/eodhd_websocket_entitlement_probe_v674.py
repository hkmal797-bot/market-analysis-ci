"""V674 verifies EODHD real-time entitlement with a no-subscription TLS handshake."""
from __future__ import annotations

import asyncio
import json
from datetime import datetime, timezone
from urllib.parse import urlencode

from ma_engine.eodhd_websocket_transport_v1 import (
    EODHDWebSocketClientV1,
    EODHDWebSocketHandshakeRejected,
)

SCHEMA = "EODHD_WEBSOCKET_ENTITLEMENT_PROBE_V674"
ENDPOINT = "/ws/us-candles"


class EODHDWebSocketAuthorizationRejected(ConnectionError):
    def __init__(self, status_code):
        if type(status_code) is not int or not 100 <= status_code <= 599:
            raise ValueError("EODHD_WS_AUTHORIZATION_STATUS_INVALID")
        self.status_code = status_code
        super().__init__("EODHD_WS_AUTHORIZATION_REJECTED_" + str(status_code))


def enrich_eodhd_account_check_v674(
    *, account_check, token_loader, socket_factory=None, now=None,
):
    """Add handshake-backed entitlement evidence to a successful /api/user check.

    The probe opens and immediately closes the TLS WebSocket handshake. It
    sends no subscription message, requests no symbols, receives no bars,
    writes no market data, and never contacts a broker.
    """
    account = dict(account_check) if isinstance(account_check, dict) else {}
    if account.get("status") != "CONNECTED":
        return account

    # Preserve explicit evidence already captured from EODHD dashboard/support.
    source = account.get("websocket_entitlement_source")
    if (
        account.get("websocket_entitlement_verified") is True
        and account.get("live_websocket_entitlement") == "INCLUDED"
        and source in {"EODHD_ACCOUNT_DASHBOARD", "EODHD_SUPPORT_CONFIRMATION"}
    ):
        return account

    try:
        token = token_loader()
    except Exception:
        token = None
    if not isinstance(token, str) or not token.strip():
        return {
            **account,
            "websocket_entitlement_verified": False,
            "live_websocket_entitlement": "UNKNOWN",
            "websocket_entitlement_source": None,
            "websocket_probe_status": "CREDENTIALS_REQUIRED",
        }

    url = "wss://ws.eodhistoricaldata.com" + ENDPOINT + "?" + urlencode(
        {"api_token": token.strip()}
    )
    factory = socket_factory or EODHDWebSocketClientV1.connect

    async def open_and_authorize():
        socket = await factory(url)
        try:
            # EODHD sends an authorization control frame immediately after
            # opening the socket. Read only that first frame; do not subscribe.
            frame = await asyncio.wait_for(socket.recv(), timeout=12)
            if isinstance(frame, bytes):
                frame = frame.decode("utf-8", errors="strict")
            payload = json.loads(frame)
            if not isinstance(payload, dict):
                raise ValueError("EODHD_WS_AUTHORIZATION_FRAME_INVALID")
            status_code = payload.get("status", payload.get("status_code"))
            if type(status_code) is not int or not 100 <= status_code <= 599:
                raise ValueError("EODHD_WS_AUTHORIZATION_FRAME_INVALID")
            if status_code != 200:
                raise EODHDWebSocketAuthorizationRejected(status_code)
            return True
        finally:
            await socket.close()

    try:
        asyncio.run(open_and_authorize())
    except EODHDWebSocketAuthorizationRejected as exc:
        # The preceding /api/user success proves that the token is recognized.
        # A 403 authorization frame therefore means real-time access is absent.
        probe_status = "NOT_INCLUDED" if exc.status_code == 403 else "UNKNOWN"
        return {
            **account,
            "websocket_entitlement_verified": False,
            "live_websocket_entitlement": probe_status,
            "websocket_entitlement_source": None,
            "websocket_probe_status": probe_status,
            "websocket_handshake_status_code": 101,
            "websocket_authorization_status_code": exc.status_code,
            "websocket_authorization_endpoint": ENDPOINT,
        }
    except EODHDWebSocketHandshakeRejected as exc:
        probe_status = "NOT_INCLUDED" if exc.status_code == 403 else "UNKNOWN"
        return {
            **account,
            "websocket_entitlement_verified": False,
            "live_websocket_entitlement": probe_status,
            "websocket_entitlement_source": None,
            "websocket_probe_status": probe_status,
            "websocket_handshake_status_code": exc.status_code,
            "websocket_authorization_endpoint": ENDPOINT,
        }
    except Exception:
        return {
            **account,
            "websocket_entitlement_verified": False,
            "live_websocket_entitlement": "UNKNOWN",
            "websocket_entitlement_source": None,
            "websocket_probe_status": "PROBE_UNAVAILABLE",
        }

    checked_at = now or datetime.now(timezone.utc)
    if not isinstance(checked_at, datetime) or checked_at.tzinfo is None or checked_at.utcoffset() is None:
        raise ValueError("TIMEZONE_AWARE_CLOCK_REQUIRED")
    return {
        **account,
        "websocket_entitlement_verified": True,
        "live_websocket_entitlement": "INCLUDED",
        "websocket_entitlement_source": "EODHD_WEBSOCKET_HANDSHAKE",
        "websocket_probe_status": "INCLUDED",
        "websocket_handshake_status_code": 101,
        "websocket_handshake_endpoint": ENDPOINT,
        "websocket_entitlement_checked_at_utc": checked_at.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
        "websocket_probe_subscribed_symbols": False,
        "websocket_probe_market_data_received": False,
        "websocket_probe_market_data_persisted": False,
        "paper_order_submission_enabled": False,
        "live_trading_enabled": False,
    }
