from pathlib import Path
import shutil
import sys

root = Path(sys.argv[1]).resolve()
transport_path = root / "src/ma_engine/eodhd_websocket_transport_v1.py"
entitlement_path = root / "tools/eodhd_realtime_entitlement_v638.py"
server_path = root / "tools/local_server.py"

def replace_once(path, old, new, label):
    content = path.read_text(encoding="utf-8")
    count = content.count(old)
    if count != 1:
        raise SystemExit(f"V674_PATCH_EXPECTED_ONE_{label}_FOUND_{count}")
    path.write_text(content.replace(old, new, 1), encoding="utf-8")

transport = transport_path.read_text(encoding="utf-8")
old = '''class EODHDWebSocketTransportError(ConnectionError):
    """Safe transport/protocol failure; never includes the credential URL."""


class EODHDWebSocketClientV1:'''
new = '''class EODHDWebSocketTransportError(ConnectionError):
    """Safe transport/protocol failure; never includes the credential URL."""


class EODHDWebSocketHandshakeRejected(EODHDWebSocketTransportError):
    """HTTP handshake rejection with a numeric status only; never the URL."""

    def __init__(self, status_code):
        if type(status_code) is not int or not 100 <= status_code <= 599:
            raise ValueError("EODHD_WS_HANDSHAKE_STATUS_INVALID")
        self.status_code = status_code
        super().__init__("EODHD_WS_HANDSHAKE_REJECTED_HTTP_" + str(status_code))


class EODHDWebSocketClientV1:'''
if transport.count(old) != 1:
    raise SystemExit("V674_PATCH_TRANSPORT_EXCEPTION_ANCHOR_INVALID")
transport = transport.replace(old, new, 1)
old = '''            status = lines[0].split()
            if len(status) < 2 or status[1] != "101":
                raise ValueError("not switching protocols")'''
new = '''            status = lines[0].split()
            if len(status) < 2 or not status[1].isdigit():
                raise ValueError("invalid HTTP status line")
            status_code = int(status[1])
            if status_code != 101:
                raise EODHDWebSocketHandshakeRejected(status_code)'''
if transport.count(old) != 1:
    raise SystemExit("V674_PATCH_TRANSPORT_STATUS_ANCHOR_INVALID")
transport = transport.replace(old, new, 1)
old = '''        except Exception:
            raise EODHDWebSocketTransportError("EODHD_WS_HANDSHAKE_REJECTED") from None

    async def send(self, value):'''
new = '''        except EODHDWebSocketHandshakeRejected:
            raise
        except Exception:
            raise EODHDWebSocketTransportError("EODHD_WS_HANDSHAKE_REJECTED") from None

    async def send(self, value):'''
if transport.count(old) != 1:
    raise SystemExit("V674_PATCH_TRANSPORT_CATCH_ANCHOR_INVALID")
transport = transport.replace(old, new, 1)

old = "\n".join([
    '            try:',
    '                await client._handshake(parsed.path + "?" + parsed.query)',
    '            except Exception:',
    '                await client.close()',
    '                raise',
    '            return client',
]) + "\n"
new = "\n".join([
    '            try:',
    '                await client._handshake(parsed.path + "?" + parsed.query)',
    '            except Exception:',
    '                # Failed upgrade: close TCP directly without a WebSocket frame.',
    '                client._closed = True',
    '                try:',
    '                    if not writer.is_closing():',
    '                        writer.close()',
    '                        await writer.wait_closed()',
    '                except Exception:',
    '                    pass',
    '                raise',
    '            return client',
]) + "\n"
if transport.count(old) != 1:
    raise SystemExit("V674_PATCH_CONNECT_CLEANUP_ANCHOR_INVALID")
transport = transport.replace(old, new, 1)
transport_path.write_text(transport, encoding="utf-8")

entitlement = entitlement_path.read_text(encoding="utf-8")
old = '''    verified = (
        account_check.get("websocket_entitlement_verified") is True
        and account_check.get("live_websocket_entitlement") == "INCLUDED"
        and account_check.get("websocket_entitlement_source") in {
            "EODHD_ACCOUNT_DASHBOARD",
            "EODHD_SUPPORT_CONFIRMATION",
        }
    )'''
new = '''    source = account_check.get("websocket_entitlement_source")
    dashboard_or_support_verified = (
        account_check.get("websocket_entitlement_verified") is True
        and account_check.get("live_websocket_entitlement") == "INCLUDED"
        and source in {
            "EODHD_ACCOUNT_DASHBOARD",
            "EODHD_SUPPORT_CONFIRMATION",
        }
    )
    handshake_verified = (
        account_check.get("websocket_entitlement_verified") is True
        and account_check.get("live_websocket_entitlement") == "INCLUDED"
        and source == "EODHD_WEBSOCKET_HANDSHAKE"
        and account_check.get("websocket_handshake_status_code") == 101
        and account_check.get("websocket_authorization_status_code") == 200
        and account_check.get("websocket_authorization_endpoint") == "/ws/us-candles"
    )
    verified = dashboard_or_support_verified or handshake_verified'''
if entitlement.count(old) != 1:
    raise SystemExit("V674_PATCH_ENTITLEMENT_ANCHOR_INVALID")
entitlement = entitlement.replace(old, new, 1)
old_not_included = '''    if verified:
        return {'''
new_not_included = '''    if (
        account_check.get("websocket_probe_status") == "NOT_INCLUDED"
        and (
            account_check.get("websocket_authorization_status_code") == 403
            or account_check.get("websocket_handshake_status_code") == 403
        )
    ):
        return {
            **base,
            "status": "NOT_INCLUDED",
            "reason": "EODHD_WEBSOCKET_HANDSHAKE_REJECTED",
            "subscription_type": subscription_type.strip()[:100],
        }

    if verified:
        return {'''
if entitlement.count(old_not_included) != 1:
    raise SystemExit("V674_PATCH_NOT_INCLUDED_BRANCH_ANCHOR_INVALID")
entitlement = entitlement.replace(old_not_included, new_not_included, 1)
entitlement_path.write_text(entitlement, encoding="utf-8")

server = server_path.read_text(encoding="utf-8")
anchor = '''def build_status_payload(runtime, *, broker_connection=None, market_data_entitlement=None, market_data_account_check=None) -> dict:'''
helper = '''def check_eodhd_account_with_websocket_probe_v674(*, token_loader):
    """Combine the read-only /api/user check with a no-subscription WS handshake."""
    from tools.eodhd_connection_check_v637 import check_eodhd_account_connection
    from tools.eodhd_websocket_entitlement_probe_v674 import enrich_eodhd_account_check_v674

    account = check_eodhd_account_connection(token_loader=token_loader)
    return enrich_eodhd_account_check_v674(
        account_check=account,
        token_loader=token_loader,
    )


def build_status_payload(runtime, *, broker_connection=None, market_data_entitlement=None, market_data_account_check=None) -> dict:'''
if server.count(anchor) != 1:
    raise SystemExit("V674_PATCH_SERVER_HELPER_ANCHOR_INVALID")
server = server.replace(anchor, helper, 1)
server_replacements = [
    (
        'entitlement_checker=lambda: check_eodhd_account_connection(token_loader=selected_token_loader),',
        'entitlement_checker=lambda: check_eodhd_account_with_websocket_probe_v674(token_loader=selected_token_loader),',
        "TRADER_ENTITLEMENT_CHECKER",
    ),
    (
        'payload = check_eodhd_account_connection(token_loader=eodhd_credential_vault.load)',
        'payload = check_eodhd_account_with_websocket_probe_v674(token_loader=eodhd_credential_vault.load)',
        "CREDENTIALS_CHECK_ROUTE",
    ),
    (
        '''eodhd_account_check = check_eodhd_account_connection(
                                token_loader=eodhd_credential_vault.load
                            )''',
        '''eodhd_account_check = check_eodhd_account_with_websocket_probe_v674(
                                token_loader=eodhd_credential_vault.load
                            )''',
        "READINESS_ACCOUNT_CHECK",
    ),
    (
        '''market_data_account_check = check_eodhd_account_connection(
                                    token_loader=eodhd_credential_vault.load
                                )''',
        '''market_data_account_check = check_eodhd_account_with_websocket_probe_v674(
                                    token_loader=eodhd_credential_vault.load
                                )''',
        "STATUS_ACCOUNT_CHECK",
    ),
]
for old, new, label in server_replacements:
    count = server.count(old)
    expected_count = 2 if label == "READINESS_ACCOUNT_CHECK" else 1
    if count != expected_count:
        raise SystemExit(f"V674_PATCH_EXPECTED_{expected_count}_{label}_FOUND_{count}")
    server = server.replace(old, new)
server_path.write_text(server, encoding="utf-8")

candidate_root = Path(__file__).resolve().parent
shutil.copyfile(
    candidate_root / "eodhd_websocket_entitlement_probe_v674.py",
    root / "tools/eodhd_websocket_entitlement_probe_v674.py",
)
shutil.copyfile(
    candidate_root / "test_eodhd_websocket_entitlement_probe_v674.py",
    root / "tests/test_eodhd_websocket_entitlement_probe_v674.py",
)
shutil.copyfile(
    candidate_root / "V674_EODHD_WEBSOCKET_HANDSHAKE_ENTITLEMENT.md",
    root / "docs/V674_EODHD_WEBSOCKET_HANDSHAKE_ENTITLEMENT.md",
)

# Existing local-server integration tests must not depend on a live provider.
# When no dashboard/support evidence is supplied, simulate EODHD's documented
# 403 rejection deterministically rather than opening a real network socket.
local_test_path = root / "tests/test_autonomous_paper_trader_local_server_v632.py"
local_test = local_test_path.read_text(encoding="utf-8")
old_test_setup = '''        paper_patch.start();entitlement_patch.start();clock_patch.start()
        self.addCleanup(paper_patch.stop);self.addCleanup(entitlement_patch.stop);self.addCleanup(clock_patch.stop)'''
new_test_setup = '''        paper_patch.start();entitlement_patch.start();clock_patch.start()
        self.addCleanup(paper_patch.stop);self.addCleanup(entitlement_patch.stop);self.addCleanup(clock_patch.stop)
        if not websocket_evidence:
          from ma_engine.eodhd_websocket_transport_v1 import EODHDWebSocketHandshakeRejected
          async def rejected_websocket_probe(_url):
            raise EODHDWebSocketHandshakeRejected(403)
          websocket_probe_patch = patch(
            "tools.eodhd_websocket_entitlement_probe_v674.EODHDWebSocketClientV1.connect",
            side_effect=rejected_websocket_probe,
          )
          websocket_probe_patch.start()
          self.addCleanup(websocket_probe_patch.stop)'''
if local_test.count(old_test_setup) != 1:
    raise SystemExit("V674_PATCH_LOCAL_TEST_SETUP_ANCHOR_INVALID")
local_test = local_test.replace(old_test_setup, new_test_setup, 1)
old_error = '"EODHD_ENTITLEMENT_UNVERIFIED"'
if local_test.count(old_error) != 2:
    raise SystemExit("V674_PATCH_EXPECTED_TWO_LOCAL_TEST_ENTITLEMENT_ERRORS")
local_test = local_test.replace(old_error, '"EODHD_WEBSOCKET_NOT_INCLUDED"')
local_test_path.write_text(local_test, encoding="utf-8")

print("V674_PATCH_APPLIED: websocket handshake + authorization probe, deterministic 403 test, no subscription/no market data")
