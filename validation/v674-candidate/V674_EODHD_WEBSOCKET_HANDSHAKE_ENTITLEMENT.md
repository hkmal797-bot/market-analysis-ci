# V674 — EODHD WebSocket entitlement handshake probe

## Purpose

The EODHD `/api/user` endpoint confirms whether an API credential is accepted, but it does not test real-time WebSocket entitlement. V674 supplements that read-only account check with a server-side TLS WebSocket handshake to the US candle endpoint.

## Probe behavior

- Endpoint: `wss://ws.eodhistoricaldata.com/ws/us-candles`.
- The probe opens the TLS/WebSocket handshake and closes the socket immediately after HTTP 101.
- It sends no subscribe command, requests no symbols, waits for no market message, receives no OHLCV bars, and persists no market data.
- It does not contact Alpaca or submit any order.
- The API token is loaded from the local credential vault and is never included in a response or diagnostic.

## Interpretation

- HTTP 101 after a successful `/api/user` credential check is accepted as evidence that the current token can open the real-time WebSocket.
- HTTP 403 after the successful account check is classified as `NOT_INCLUDED`, consistent with EODHD's documented response when a recognized token lacks real-time entitlement.
- Other HTTP status codes, TLS failures, timeouts, and network errors remain `UNKNOWN` and fail closed.
- Existing explicit evidence from the EODHD account dashboard or EODHD support remains accepted.

## Safety boundaries

WebSocket entitlement is only a market-data capability. It does not enable Paper order submission. The separate persistent Paper authorization remains default-deny and requires explicit confirmation. Live trading remains disabled.

## Source

EODHD WebSocket documentation: https://eodhd.com/financial-apis/new-real-time-data-api-websockets
