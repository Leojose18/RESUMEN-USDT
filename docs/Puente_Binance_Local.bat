@python -x "%~f0" %* & pause & exit /b
# -*- coding: utf-8 -*-
"""
PUENTE LOCAL LIGERO - RECONCILIADOR USDT BINANCE
No requiere pip install ni librerias externas (100% libreria estandar de Python).
Escucha en http://127.0.0.1:8000 con soporte CORS y Chrome Private Network Access.
"""

import hashlib
import hmac
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

MIRRORS = [
    "https://api.binance.com",
    "https://api1.binance.com",
    "https://api2.binance.com",
    "https://api3.binance.com",
    "https://api4.binance.com",
]
ALLOWED_COINS = {"USDT", "USDC"}
COMMISSION_RATE = Decimal("0.019")
TWO_PLACES = Decimal("0.01")


def q2(val: Decimal) -> Decimal:
    return val.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def fmt_reg(val: Decimal) -> str:
    q = q2(val)
    sign = "-" if q < 0 else ""
    i_part, d_part = f"{abs(q):.2f}".split(".")
    return f"{sign}{int(i_part):,}".replace(",", ".") + f",{d_part}"


def fmt_csv(val: Decimal) -> str:
    return f"{q2(val):.2f}"


def get_tz(tz_name: str) -> timezone:
    if "Panama" in (tz_name or ""):
        return timezone(timedelta(hours=-5))
    if (tz_name or "").upper() == "UTC":
        return timezone.utc
    return timezone(timedelta(hours=-4))


def http_json(url: str, headers: dict | None = None, timeout: float = 12.0):
    req = urllib.request.Request(url, headers=headers or {}, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", errors="replace")
        try:
            return e.code, json.loads(raw)
        except Exception:
            return e.code, {"code": e.code, "msg": raw}


def find_mirror_and_offset():
    last_err = ""
    for base in MIRRORS:
        t0 = time.perf_counter()
        try:
            code, data = http_json(f"{base}/api/v3/time", timeout=6.0)
            ms = int((time.perf_counter() - t0) * 1000)
            if code == 200 and "serverTime" in data:
                offset = int(data["serverTime"]) - int(time.time() * 1000)
                return base, offset, ms
            last_err = str(data.get("msg", data))
        except Exception as exc:
            last_err = str(exc)
    raise ConnectionError(last_err or "Sin conexion con Binance API")


def signed_get(base: str, path: str, params: dict, api_key: str, api_secret: str, offset: int):
    p = dict(params)
    p["recvWindow"] = 60000
    p["timestamp"] = int(time.time() * 1000) + offset
    qs = urllib.parse.urlencode(p)
    sig = hmac.new(api_secret.encode("utf-8"), qs.encode("utf-8"), hashlib.sha256).hexdigest()
    code, payload = http_json(f"{base}{path}?{qs}&signature={sig}", headers={"X-MBX-APIKEY": api_key})
    if code != 200:
        c = payload.get("code", code) if isinstance(payload, dict) else code
        m = payload.get("msg", str(payload)) if isinstance(payload, dict) else str(payload)
        raise RuntimeError(f"Binance ({c}): {m}")
    return payload


def split_windows(start_ms: int, end_ms: int, max_days: int = 29):
    step = max_days * 86400 * 1000
    out, cur = [], start_ms
    while cur <= end_ms:
        w_end = min(cur + step - 1, end_ms)
        out.append((cur, w_end))
        cur = w_end + 1
    return out


class BridgeHandler(BaseHTTPRequestHandler):
    def _send_cors(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "*")
        self.send_header("Access-Control-Allow-Private-Network", "true")

    def _reply_json(self, status: int, data: dict):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self._send_cors()
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        self.send_response(204)
        self._send_cors()
        self.end_headers()

    def do_GET(self):
        if self.path.startswith("/api/config") or self.path == "/":
            self._reply_json(200, {"status": "ok", "bridge": "RECONCILIADOR USDT BINANCE Local Bridge"})
        else:
            self._reply_json(404, {"detail": "Ruta no encontrada"})

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length).decode("utf-8") if length else "{}"
        payload = json.loads(raw or "{}")

        if self.path.startswith("/api/verify-apis"):
            b_key = (payload.get("binance_api_key") or "").strip()
            b_sec = (payload.get("binance_api_secret") or "").strip()
            if not b_key or not b_sec:
                return self._reply_json(200, {
                    "binance": {"configurada": False, "conectada": False, "detalle": "Ingresa BINANCE_API_KEY y BINANCE_API_SECRET."},
                    "gemini": {"configurada": False, "conectada": False, "detalle": "Verificada en navegador"},
                })
            try:
                base, offset, ms = find_mirror_and_offset()
                signed_get(base, "/sapi/v1/account/apiRestrictions", {}, b_key, b_sec, offset)
                return self._reply_json(200, {
                    "binance": {
                        "configurada": True,
                        "conectada": True,
                        "latencia_ms": ms,
                        "detalle": f"CONECTADA en vivo a {base} ({ms} ms) desde tu PC.",
                    },
                    "gemini": {"configurada": False, "conectada": False, "detalle": "Verificada en navegador"},
                })
            except Exception as exc:
                return self._reply_json(200, {
                    "binance": {"configurada": True, "conectada": False, "detalle": str(exc)},
                    "gemini": {"configurada": False, "conectada": False, "detalle": ""},
                })

        if self.path.startswith("/api/binance/sync"):
            try:
                b_key = (payload.get("binance_api_key") or "").strip()
                b_sec = (payload.get("binance_api_secret") or "").strip()
                if not b_key or not b_sec:
                    return self._reply_json(401, {"detail": "Faltan BINANCE_API_KEY y BINANCE_API_SECRET."})

                tz = get_tz(payload.get("zona_horaria", "America/Caracas"))
                d1 = datetime.strptime(payload["fecha_inicio"], "%Y-%m-%d").replace(tzinfo=tz)
                d2 = datetime.strptime(payload["fecha_fin"], "%Y-%m-%d").replace(hour=23, minute=59, second=59, microsecond=999000, tzinfo=tz)
                start_ms, end_ms = int(d1.timestamp() * 1000), int(d2.timestamp() * 1000)

                base, offset, _ = find_mirror_and_offset()
                txs_out = []

                # 1. Binance Pay (/sapi/v1/pay/transactions)
                if payload.get("incluir_pay", True):
                    seen = set()
                    for ws, we in split_windows(start_ms, end_ms, 29):
                        cs, ce = ws, we
                        for _ in range(80):
                            if cs > ce:
                                break
                            res = signed_get(base, "/sapi/v1/pay/transactions", {"startTime": cs, "endTime": ce, "limit": 100}, b_key, b_sec, offset)
                            items = res.get("data", []) if isinstance(res, dict) else []
                            if not items:
                                break
                            ts_list, new_n = [], 0
                            for it in items:
                                tid = str(it.get("transactionId") or "")
                                t_ms = int(it.get("transactionTime") or 0)
                                if t_ms:
                                    ts_list.append(t_ms)
                                if tid and tid in seen:
                                    continue
                                if tid:
                                    seen.add(tid)
                                    new_n += 1
                                coin = str(it.get("currency") or "").upper()
                                amt = Decimal(str(it.get("amount") or "0"))
                                if coin in ALLOWED_COINS and amt > 0 and start_ms <= t_ms <= end_ms:
                                    dt = datetime.fromtimestamp(t_ms / 1000.0, tz=tz)
                                    pi = it.get("payerInfo") or {}
                                    usr = pi.get("name") or pi.get("accountId") or pi.get("binanceId") or f"Pay-{tid[-6:]}"
                                    m_q = q2(amt)
                                    c_q = q2(m_q * COMMISSION_RATE)
                                    txs_out.append({
                                        "fecha": dt.strftime("%Y-%m-%d"),
                                        "hora": dt.strftime("%H:%M:%S"),
                                        "usuario": str(usr).strip(),
                                        "moneda": coin,
                                        "estado": "Completado",
                                        "origen": f"API Binance Pay (#{tid[-8:]})",
                                        "monto_csv": fmt_csv(m_q),
                                        "comision_csv": fmt_csv(c_q),
                                        "neto_csv": fmt_csv(m_q - c_q),
                                    })
                            if len(items) < 100 or not ts_list or new_n == 0:
                                break
                            if ts_list[0] >= ts_list[-1]:
                                ce = min(ts_list) - 1
                            else:
                                cs = max(ts_list) + 1

                # 2. Depositos en Red (/sapi/v1/capital/deposit/hisrec)
                if payload.get("incluir_depositos", True):
                    seen_d = set()
                    for ws, we in split_windows(start_ms, end_ms, 29):
                        off = 0
                        while True:
                            items = signed_get(base, "/sapi/v1/capital/deposit/hisrec", {"status": 1, "startTime": ws, "endTime": we, "offset": off, "limit": 1000}, b_key, b_sec, offset)
                            if not isinstance(items, list) or not items:
                                break
                            for dp in items:
                                did = str(dp.get("id") or dp.get("txId") or "")
                                if did and did in seen_d:
                                    continue
                                if did:
                                    seen_d.add(did)
                                coin = str(dp.get("coin") or "").upper()
                                t_ms = int(dp.get("insertTime") or 0)
                                amt = Decimal(str(dp.get("amount") or "0"))
                                if int(dp.get("status", 0)) == 1 and coin in ALLOWED_COINS and amt > 0 and start_ms <= t_ms <= end_ms:
                                    dt = datetime.fromtimestamp(t_ms / 1000.0, tz=tz)
                                    net = dp.get("network") or "SPOT"
                                    m_q = q2(amt)
                                    c_q = q2(m_q * COMMISSION_RATE)
                                    txs_out.append({
                                        "fecha": dt.strftime("%Y-%m-%d"),
                                        "hora": dt.strftime("%H:%M:%S"),
                                        "usuario": f"Deposito {net} ({did[-8:]})",
                                        "moneda": coin,
                                        "estado": "Completado",
                                        "origen": f"API Deposito {net}",
                                        "monto_csv": fmt_csv(m_q),
                                        "comision_csv": fmt_csv(c_q),
                                        "neto_csv": fmt_csv(m_q - c_q),
                                    })
                            if len(items) < 1000:
                                break
                            off += 1000

                # 3. Compras P2P / C2C (/sapi/v1/c2c/orderMatch/listUserOrderHistory)
                if payload.get("incluir_p2p", True):
                    seen_p = set()
                    for ws, we in split_windows(start_ms, end_ms, 29):
                        pg = 1
                        while pg <= 30:
                            res = signed_get(base, "/sapi/v1/c2c/orderMatch/listUserOrderHistory", {"tradeType": "BUY", "startTimestamp": ws, "endTimestamp": we, "page": pg, "rows": 100}, b_key, b_sec, offset)
                            items = res.get("data", []) if isinstance(res, dict) else []
                            if not items:
                                break
                            for od in items:
                                ono = str(od.get("orderNumber") or "")
                                if ono and ono in seen_p:
                                    continue
                                if ono:
                                    seen_p.add(ono)
                                st = str(od.get("orderStatus") or "").upper()
                                coin = str(od.get("asset") or "").upper()
                                t_ms = int(od.get("createTime") or 0)
                                amt = Decimal(str(od.get("amount") or "0"))
                                if st in ("COMPLETED", "4") and coin in ALLOWED_COINS and amt > 0 and start_ms <= t_ms <= end_ms:
                                    dt = datetime.fromtimestamp(t_ms / 1000.0, tz=tz)
                                    nick = str(od.get("counterPartNickName") or "").strip() or f"P2P-{ono[-6:]}"
                                    m_q = q2(amt)
                                    c_q = q2(m_q * COMMISSION_RATE)
                                    txs_out.append({
                                        "fecha": dt.strftime("%Y-%m-%d"),
                                        "hora": dt.strftime("%H:%M:%S"),
                                        "usuario": nick,
                                        "moneda": coin,
                                        "estado": "Completado",
                                        "origen": f"API Binance P2P (#{ono[-8:]})",
                                        "monto_csv": fmt_csv(m_q),
                                        "comision_csv": fmt_csv(c_q),
                                        "neto_csv": fmt_csv(m_q - c_q),
                                    })
                            if len(items) < 100:
                                break
                            pg += 1

                return self._reply_json(200, {"transacciones": txs_out})
            except Exception as exc:
                return self._reply_json(502, {"detail": str(exc)})

        self._reply_json(404, {"detail": "Endpoint no soportado"})


if __name__ == "__main__":
    os.system("title Puente Local - RECONCILIADOR USDT BINANCE" if os.name == "nt" else "true")
    print("=" * 62)
    print("  PUENTE PYTHON BINANCE SAPI ACTIVO EN http://127.0.0.1:8000")
    print("  Ya puedes volver a la web y pulsar 'Guardar y Verificar APIs'")
    print("  (Deja esta ventana abierta mientras extraes tus periodos)")
    print("=" * 62)
    srv = ThreadingHTTPServer(("127.0.0.1", 8000), BridgeHandler)
    srv.serve_forever()
