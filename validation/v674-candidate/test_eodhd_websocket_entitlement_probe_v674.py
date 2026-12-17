import asyncio
import unittest
from datetime import datetime, timezone
from unittest.mock import patch

from ma_engine.eodhd_websocket_transport_v1 import (
    EODHDWebSocketClientV1,
    EODHDWebSocketHandshakeRejected,
)
from tools.eodhd_realtime_entitlement_v638 import evaluate_eodhd_websocket_entitlement_v638
from tools.eodhd_websocket_entitlement_probe_v674 import (
    ENDPOINT,
    enrich_eodhd_account_check_v674,
)

NOW = datetime(2026, 12, 17, 12, 0, tzinfo=timezone.utc)


class FakeWriter:
    def write(self, _value): pass
    async def drain(self): pass
    def is_closing(self): return False
    def close(self): pass
    async def wait_closed(self): pass


class FakeReader:
    def __init__(self, header):
        self.header = header

    async def readuntil(self, _marker):
        return self.header


class FakeSocket:
    def __init__(self, frame='{"status_code":200,"message":"Authorized"}'):
        self.closed = False
        self.frame = frame

    async def recv(self):
        return self.frame

    async def close(self):
        self.closed = True


class WebSocketEntitlementProbeV674Tests(unittest.TestCase):
    def account(self):
        return {
            "schema": "EODHD_ACCOUNT_CONNECTION_CHECK_V637",
            "status": "CONNECTED",
            "provider": "EODHD",
            "subscription_type": "EOD + Intraday All-World Extended",
            "live_websocket_entitlement": "NOT_TESTED",
        }

    def test_transport_preserves_numeric_http_handshake_rejection(self):
        async def scenario():
            client = EODHDWebSocketClientV1(
                FakeReader(b"HTTP/1.1 403 Forbidden\\r\\nContent-Length: 0\\r\\n\\r\\n"),
                FakeWriter(),
            )
            with self.assertRaises(EODHDWebSocketHandshakeRejected) as caught:
                await client._handshake("/ws/us-candles?api_token=redacted")
            self.assertEqual(caught.exception.status_code, 403)
            self.assertNotIn("redacted", str(caught.exception))
        asyncio.run(scenario())

    def test_failed_http_upgrade_closes_tcp_without_websocket_close_frame(self):
        async def scenario():
            reader = FakeReader(b"HTTP/1.1 403 Forbidden\\r\\nContent-Length: 0\\r\\n\\r\\n")
            writer = FakeWriter()

            async def fake_open_connection(*_args, **_kwargs):
                return reader, writer

            with patch(
                "ma_engine.eodhd_websocket_transport_v1.asyncio.open_connection",
                side_effect=fake_open_connection,
            ):
                with self.assertRaises(EODHDWebSocketHandshakeRejected) as caught:
                    await EODHDWebSocketClientV1.connect(
                        "wss://ws.eodhistoricaldata.com/ws/us-candles?api_token=redacted"
                    )

            self.assertEqual(caught.exception.status_code, 403)
            self.assertTrue(writer.closed)
            self.assertIn("GET /ws/us-candles?api_token=redacted HTTP/1.1", writer.data.decode("ascii"))
            self.assertNotIn(bytes((0x88, 0x80)), bytes(writer.data))

        asyncio.run(scenario())
    def test_handshake_evidence_is_accepted_by_existing_fail_closed_entitlement_gate(self):
        socket = FakeSocket()
        async def factory(_url):
            return socket
        account = enrich_eodhd_account_check_v674(
            account_check=self.account(),
            token_loader=lambda: "private-token",
            socket_factory=factory,
            now=NOW,
        )
        result = evaluate_eodhd_websocket_entitlement_v638(account)
        self.assertEqual(result["status"], "INCLUDED")
        self.assertTrue(result["websocket_included"])
        self.assertEqual(result["entitlement_source"], "EODHD_WEBSOCKET_HANDSHAKE")

    def test_successful_handshake_proves_entitlement_without_subscribing(self):
        calls = []
        socket = FakeSocket()

        async def factory(url):
            calls.append(url)
            return socket

        result = enrich_eodhd_account_check_v674(
            account_check=self.account(),
            token_loader=lambda: "private-token",
            socket_factory=factory,
            now=NOW,
        )
        self.assertEqual(result["websocket_probe_status"], "INCLUDED")
        self.assertTrue(result["websocket_entitlement_verified"])
        self.assertEqual(result["live_websocket_entitlement"], "INCLUDED")
        self.assertEqual(result["websocket_entitlement_source"], "EODHD_WEBSOCKET_HANDSHAKE")
        self.assertEqual(result["websocket_handshake_status_code"], 101)
        self.assertEqual(result["websocket_authorization_status_code"], 200)
        self.assertEqual(result["websocket_authorization_endpoint"], ENDPOINT)
        self.assertFalse(result["websocket_probe_subscribed_symbols"])
        self.assertFalse(result["websocket_probe_market_data_received"])
        self.assertFalse(result["websocket_probe_market_data_persisted"])
        self.assertFalse(result["paper_order_submission_enabled"])
        self.assertFalse(result["live_trading_enabled"])
        self.assertTrue(socket.closed)
        self.assertEqual(len(calls), 1)
        self.assertIn("wss://ws.eodhistoricaldata.com/ws/us-candles?", calls[0])
        self.assertNotIn("private-token", str(result))

    def test_recognized_api_token_with_authorization_403_means_no_realtime_entitlement(self):
        socket = FakeSocket('{"status_code":403,"message":"Not entitled"}')
        async def factory(_url):
            return socket

        result = enrich_eodhd_account_check_v674(
            account_check=self.account(),
            token_loader=lambda: "private-token",
            socket_factory=factory,
            now=NOW,
        )
        self.assertEqual(result["websocket_probe_status"], "NOT_INCLUDED")
        self.assertEqual(result["live_websocket_entitlement"], "NOT_INCLUDED")
        self.assertEqual(result["websocket_authorization_status_code"], 403)
        self.assertFalse(result["websocket_entitlement_verified"])
        self.assertFalse(result["paper_order_submission_enabled"])
        self.assertFalse(result["live_trading_enabled"])
        evaluated = evaluate_eodhd_websocket_entitlement_v638(result)
        self.assertEqual(evaluated["status"], "NOT_INCLUDED")

    def test_http_handshake_403_without_socket_open_is_not_included(self):
        async def factory(_url):
            raise EODHDWebSocketHandshakeRejected(403)
        result = enrich_eodhd_account_check_v674(
            account_check=self.account(),
            token_loader=lambda: "private-token",
            socket_factory=factory,
            now=NOW,
        )
        self.assertEqual(result["websocket_probe_status"], "NOT_INCLUDED")
        self.assertEqual(result["websocket_handshake_status_code"], 403)
        self.assertEqual(
            evaluate_eodhd_websocket_entitlement_v638(result)["status"],
            "NOT_INCLUDED",
        )

    def test_other_handshake_rejections_remain_unknown(self):
        async def factory(_url):
            raise EODHDWebSocketHandshakeRejected(429)

        result = enrich_eodhd_account_check_v674(
            account_check=self.account(),
            token_loader=lambda: "private-token",
            socket_factory=factory,
            now=NOW,
        )
        self.assertEqual(result["websocket_probe_status"], "UNKNOWN")
        self.assertEqual(result["live_websocket_entitlement"], "UNKNOWN")
        self.assertFalse(result["websocket_entitlement_verified"])

    def test_non_authorization_first_frame_fails_closed(self):
        socket = FakeSocket('{"s":"AAPL","p":123.45,"t":1797508800000}')
        async def factory(_url):
            return socket
        result = enrich_eodhd_account_check_v674(
            account_check=self.account(),
            token_loader=lambda: "private-token",
            socket_factory=factory,
            now=NOW,
        )
        self.assertEqual(result["websocket_probe_status"], "PROBE_UNAVAILABLE")
        self.assertEqual(result["live_websocket_entitlement"], "UNKNOWN")
        self.assertFalse(result["websocket_entitlement_verified"])
        self.assertFalse(result["paper_order_submission_enabled"])
        self.assertFalse(result["live_trading_enabled"])
        self.assertTrue(socket.closed)

    def test_unavailable_account_never_attempts_websocket(self):
        calls = []
        result = enrich_eodhd_account_check_v674(
            account_check={"status": "NETWORK_UNAVAILABLE"},
            token_loader=lambda: calls.append("token"),
            socket_factory=lambda _url: calls.append("socket"),
            now=NOW,
        )
        self.assertEqual(result["status"], "NETWORK_UNAVAILABLE")
        self.assertEqual(calls, [])

    def test_existing_independent_manual_evidence_is_preserved_without_probe(self):
        calls = []
        account = {
            **self.account(),
            "websocket_entitlement_verified": True,
            "live_websocket_entitlement": "INCLUDED",
            "websocket_entitlement_source": "EODHD_SUPPORT_CONFIRMATION",
        }
        result = enrich_eodhd_account_check_v674(
            account_check=account,
            token_loader=lambda: calls.append("token"),
            socket_factory=lambda _url: calls.append("socket"),
            now=NOW,
        )
        self.assertEqual(result["websocket_entitlement_source"], "EODHD_SUPPORT_CONFIRMATION")
        self.assertEqual(calls, [])

    def test_missing_token_fails_closed_without_network(self):
        calls = []
        result = enrich_eodhd_account_check_v674(
            account_check=self.account(),
            token_loader=lambda: None,
            socket_factory=lambda _url: calls.append("socket"),
            now=NOW,
        )
        self.assertEqual(result["websocket_probe_status"], "CREDENTIALS_REQUIRED")
        self.assertFalse(result["websocket_entitlement_verified"])
        self.assertEqual(calls, [])


if __name__ == "__main__":
    unittest.main()
