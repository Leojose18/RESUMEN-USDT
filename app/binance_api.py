"""Conector oficial firmado (HMAC-SHA256) con la API de Binance para verificación y extracción histórica."""

from __future__ import annotations

import hashlib
import hmac
import os
import time
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from typing import Any
from urllib.parse import urlencode
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import httpx

from app.schemas import FileAuditSummary, RawRecordPayload, SingleApiStatus

DEFAULT_BINANCE_MIRRORS = [
    "https://api.binance.com",
    "https://api1.binance.com",
    "https://api2.binance.com",
    "https://api3.binance.com",
    "https://api4.binance.com",
]

ALLOWED_COINS = {"USDT", "USDC"}
# Ventanas de 29 días cumplen simultáneamente el límite <=30 días de C2C/P2P y <90 días de Pay/Deposits
MAX_WINDOW_DAYS = 29


def _resolve_timezone(tz_name: str) -> timezone | ZoneInfo:
    """Resuelve la zona horaria seleccionada (por defecto America/Caracas UTC-4)."""
    cleaned = (tz_name or "America/Caracas").strip()
    try:
        return ZoneInfo(cleaned)
    except ZoneInfoNotFoundError:
        if "Panama" in cleaned:
            return timezone(timedelta(hours=-5))
        if cleaned.upper() == "UTC":
            return timezone.utc
        return timezone(timedelta(hours=-4))


def parse_period_bounds_ms(
    fecha_inicio: str,
    fecha_fin: str,
    zona_horaria: str = "America/Caracas",
) -> tuple[int, int, timezone | ZoneInfo]:
    """Convierte YYYY-MM-DD (inicio 00:00:00 y fin 23:59:59.999) a epoch milisegundos."""
    tz = _resolve_timezone(zona_horaria)
    try:
        d_start = datetime.strptime(fecha_inicio.strip(), "%Y-%m-%d")
        d_end = datetime.strptime(fecha_fin.strip(), "%Y-%m-%d")
    except ValueError as exc:
        raise ValueError(
            "Las fechas de inicio y fin deben tener formato válido YYYY-MM-DD."
        ) from exc

    dt_start = d_start.replace(hour=0, minute=0, second=0, microsecond=0, tzinfo=tz)
    dt_end = d_end.replace(hour=23, minute=59, second=59, microsecond=999000, tzinfo=tz)

    start_ms = int(dt_start.timestamp() * 1000)
    end_ms = int(dt_end.timestamp() * 1000)
    if start_ms > end_ms:
        raise ValueError(
            "La fecha de inicio no puede ser posterior a la fecha fin del período."
        )
    return start_ms, end_ms, tz


def split_time_windows(
    start_ms: int,
    end_ms: int,
    max_days: int = MAX_WINDOW_DAYS,
) -> list[tuple[int, int]]:
    """Divide cualquier rango histórico (semanas o meses atrás) en bloques continuos sin huecos."""
    step_ms = max_days * 24 * 60 * 60 * 1000
    windows: list[tuple[int, int]] = []
    cursor = start_ms
    while cursor <= end_ms:
        w_end = min(cursor + step_ms - 1, end_ms)
        windows.append((cursor, w_end))
        cursor = w_end + 1
    return windows


def sign_query_params(params: dict[str, Any], api_secret: str) -> str:
    """Genera el query string firmado con HMAC-SHA256 según especificación de Binance."""
    query_string = urlencode(params)
    signature = hmac.new(
        api_secret.encode("utf-8"),
        query_string.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return f"{query_string}&signature={signature}"


async def _select_working_mirror_and_offset(client: httpx.AsyncClient) -> tuple[str, int, int]:
    """Encuentra un mirror accesible de Binance y calcula offset de reloj y latencia en ms."""
    custom_base = (os.getenv("BINANCE_BASE_URL") or "").strip().rstrip("/")
    candidates = [custom_base] + DEFAULT_BINANCE_MIRRORS if custom_base else list(DEFAULT_BINANCE_MIRRORS)

    last_err = ""
    for base_url in candidates:
        if not base_url:
            continue
        try:
            t0 = time.perf_counter()
            res = await client.get(f"{base_url}/api/v3/time", timeout=8.0)
            latency_ms = int((time.perf_counter() - t0) * 1000)
            data = res.json()
            if res.status_code == 200 and "serverTime" in data:
                local_ms = int(time.time() * 1000)
                offset_ms = int(data["serverTime"]) - local_ms
                return base_url, offset_ms, latency_ms
            if isinstance(data, dict) and "restricted location" in str(data.get("msg", "")).lower():
                last_err = (
                    "Restricción geográfica de IP detectada: este servidor en la nube tiene IP de EE. UU. bloqueada por Binance. "
                    "Para conectar tu cuenta real de Binance sin bloqueo, ejecuta iniciar_windows.bat directamente en tu PC."
                )
        except Exception as exc:
            last_err = str(exc)
            continue

    raise ConnectionError(
        last_err or "No fue posible alcanzar los servidores de Binance API."
    )


async def _signed_get(
    client: httpx.AsyncClient,
    base_url: str,
    path: str,
    params: dict[str, Any],
    api_key: str,
    api_secret: str,
    time_offset_ms: int,
) -> Any:
    """Ejecuta una petición GET firmada contra un endpoint SAPI de Binance."""
    req_params = dict(params)
    req_params["recvWindow"] = 60000
    req_params["timestamp"] = int(time.time() * 1000) + time_offset_ms
    signed_qs = sign_query_params(req_params, api_secret)

    res = await client.get(
        f"{base_url}{path}?{signed_qs}",
        headers={"X-MBX-APIKEY": api_key},
        timeout=15.0,
    )
    payload = res.json()

    if res.status_code != 200:
        code = payload.get("code", res.status_code) if isinstance(payload, dict) else res.status_code
        msg = payload.get("msg", res.text) if isinstance(payload, dict) else res.text
        if code in (-2014, -2015, -1022):
            raise PermissionError(
                f"Credenciales de Binance rechazadas ({code}: {msg}). Verifica tu API Key, Secret Key, restricción de IP y permiso 'Enable Reading'."
            )
        raise RuntimeError(f"Error de Binance API ({code}): {msg}")

    return payload


async def verify_binance_connection(
    api_key: str | None = None,
    api_secret: str | None = None,
) -> SingleApiStatus:
    """Verifica en vivo la clave, firma HMAC-SHA256 y permisos de lectura en Binance SAPI."""
    eff_key = (api_key or os.getenv("BINANCE_API_KEY") or "").strip()
    eff_secret = (api_secret or os.getenv("BINANCE_API_SECRET") or "").strip()

    if not eff_key or not eff_secret:
        return SingleApiStatus(
            configurada=False,
            conectada=False,
            detalle="Sin credenciales configuradas (ingresa BINANCE_API_KEY y BINANCE_API_SECRET).",
        )

    try:
        async with httpx.AsyncClient() as client:
            base_url, offset_ms, latency_ms = await _select_working_mirror_and_offset(client)

            # Verificar permisos de la API Key y acceso a Binance Pay SAPI
            restrictions = await _signed_get(
                client=client,
                base_url=base_url,
                path="/sapi/v1/account/apiRestrictions",
                params={},
                api_key=eff_key,
                api_secret=eff_secret,
                time_offset_ms=offset_ms,
            )
            reading_ok = bool(restrictions.get("enableReading", True)) if isinstance(restrictions, dict) else True
            withdraw_on = bool(restrictions.get("enableWithdrawals", False)) if isinstance(restrictions, dict) else False

            if not reading_ok:
                return SingleApiStatus(
                    configurada=True,
                    conectada=False,
                    latencia_ms=latency_ms,
                    detalle="La clave conectó, pero NO tiene habilitado el permiso de Lectura (enableReading=false).",
                )

            # Probar acceso real a /sapi/v1/pay/transactions con limit=1
            pay_probe = await _signed_get(
                client=client,
                base_url=base_url,
                path="/sapi/v1/pay/transactions",
                params={"limit": 1},
                api_key=eff_key,
                api_secret=eff_secret,
                time_offset_ms=offset_ms,
            )
            pay_ok = isinstance(pay_probe, dict) and str(pay_probe.get("code", "000000")) == "000000"
            sec_note = " (Aviso: desactiva permiso de Retiros por seguridad)" if withdraw_on else " · Modo Solo Lectura seguro"

            return SingleApiStatus(
                configurada=True,
                conectada=True,
                latencia_ms=latency_ms,
                detalle=(
                    f"Conectada correctamente a {base_url} ({latency_ms} ms) · "
                    f"Binance Pay SAPI: {'OK' if pay_ok else 'Limitado'}{sec_note}"
                ),
            )
    except Exception as exc:
        return SingleApiStatus(
            configurada=True,
            conectada=False,
            detalle=str(exc),
        )


def _extract_payer_label(tx: dict[str, Any]) -> str:
    """Obtiene el nombre, alias o identificador del pagador en una recepción de Binance Pay."""
    payer = tx.get("payerInfo") or {}
    if isinstance(payer, dict):
        for field in ("name", "accountId", "binanceId", "email", "phoneNumber"):
            val = str(payer.get(field) or "").strip()
            if val:
                return val
    order_type = str(tx.get("orderType") or "PAY").strip()
    tx_id = str(tx.get("transactionId") or "")[-8:]
    return f"BinancePay-{order_type}-{tx_id}" if tx_id else f"BinancePay-{order_type}"


def _extract_receiver_label(tx: dict[str, Any]) -> str:
    """Obtiene el nombre, alias o identificador del destinatario en un envío de Binance Pay."""
    receiver = tx.get("receiverInfo") or {}
    if isinstance(receiver, dict):
        for field in ("name", "accountId", "binanceId", "email", "phoneNumber"):
            val = str(receiver.get(field) or "").strip()
            if val:
                return val
    order_type = str(tx.get("orderType") or "PAY").strip()
    tx_id = str(tx.get("transactionId") or "")[-8:]
    return f"BinancePay-Envio-{order_type}-{tx_id}" if tx_id else f"BinancePay-Envio-{order_type}"


async def fetch_binance_pay_receptions(
    client: httpx.AsyncClient,
    base_url: str,
    api_key: str,
    api_secret: str,
    time_offset_ms: int,
    start_ms: int,
    end_ms: int,
    tz: timezone | ZoneInfo,
    direccion_filtro: str = "recibido",
) -> tuple[list[RawRecordPayload], FileAuditSummary]:
    """Extrae transacciones de Binance Pay (/sapi/v1/pay/transactions) filtrando recibidas, enviadas o ambas."""
    records: list[RawRecordPayload] = []
    seen_tx_ids: set[str] = set()
    dir_filter = direccion_filtro if direccion_filtro in ("recibido", "enviado", "ambos") else "recibido"

    try:
        # Iterar sub-ventanas de 29 días cubriendo hasta 18 meses hacia atrás sin cortes
        for w_start, w_end in split_time_windows(start_ms, end_ms, max_days=MAX_WINDOW_DAYS):
            cur_start = w_start
            cur_end = w_end

            for _ in range(100):  # Hasta 10.000 pagos por sub-ventana de 29 días
                if cur_start > cur_end:
                    break

                payload = await _signed_get(
                    client=client,
                    base_url=base_url,
                    path="/sapi/v1/pay/transactions",
                    params={
                        "startTime": cur_start,
                        "endTime": cur_end,
                        "limit": 100,
                    },
                    api_key=api_key,
                    api_secret=api_secret,
                    time_offset_ms=time_offset_ms,
                )

                if isinstance(payload, dict) and str(payload.get("code", "000000")) != "000000":
                    msg = payload.get("message") or payload.get("msg") or "Respuesta inesperada"
                    raise RuntimeError(f"Binance Pay API ({payload.get('code')}): {msg}")

                items = payload.get("data", []) if isinstance(payload, dict) else []
                if not items:
                    break

                timestamps: list[int] = []
                new_ids_in_page = 0

                for tx in items:
                    tx_id = str(tx.get("transactionId") or "")
                    tx_time = int(tx.get("transactionTime") or 0)
                    if tx_time:
                        timestamps.append(tx_time)

                    if tx_id and tx_id in seen_tx_ids:
                        continue
                    if tx_id:
                        seen_tx_ids.add(tx_id)
                        new_ids_in_page += 1

                    if not (start_ms <= tx_time <= end_ms):
                        continue

                    currency = str(tx.get("currency") or "").strip().upper()
                    if currency not in ALLOWED_COINS:
                        continue

                    try:
                        amount_dec = Decimal(str(tx.get("amount") or "0"))
                    except InvalidOperation:
                        continue

                    if amount_dec == Decimal("0"):
                        continue

                    if amount_dec > Decimal("0"):
                        tx_dir = "recibido"
                        if dir_filter == "enviado":
                            continue
                        counterparty_label = _extract_payer_label(tx)
                        abs_amount = amount_dec
                    else:
                        tx_dir = "enviado"
                        if dir_filter == "recibido":
                            continue
                        counterparty_label = _extract_receiver_label(tx)
                        abs_amount = abs(amount_dec)

                    dt_local = datetime.fromtimestamp(tx_time / 1000.0, tz=tz)
                    order_type = str(tx.get("orderType") or "PAY")
                    order_id = str(tx.get("orderId") or tx_id or "").strip()
                    short_id = order_id[-8:] if order_id else "s/id"
                    dir_tag = "Recibido" if tx_dir == "recibido" else "Enviado"

                    records.append(
                        RawRecordPayload(
                            fecha=dt_local.strftime("%Y-%m-%d"),
                            hora=dt_local.strftime("%H:%M:%S"),
                            usuario=counterparty_label,
                            monto=str(abs_amount),
                            moneda=currency,
                            estado="Completado",
                            id_orden=order_id or None,
                            origen=f"API Binance Pay {dir_tag} ({order_type} #{short_id})",
                            direccion=tx_dir,
                        )
                    )

                if len(items) < 100 or not timestamps or new_ids_in_page == 0:
                    break

                # Paginación bidireccional según orden retornado por el servidor
                if timestamps[0] >= timestamps[-1]:
                    cur_end = min(timestamps) - 1
                else:
                    cur_start = max(timestamps) + 1

        status_kind = "ok" if records else "sin_registros"
        dir_desc = {
            "recibido": "recibida(s)",
            "enviado": "enviada(s)",
            "ambos": "recibida(s)/enviada(s)",
        }[dir_filter]
        detail = (
            f"{len(records)} operación(es) {dir_desc} extraída(s) vía /sapi/v1/pay/transactions"
            if records
            else f"0 operaciones {dir_desc} USDT/USDC en Binance Pay para el rango indicado"
        )
        return records, FileAuditSummary(
            archivo="Binance API · Pay & Internas",
            extraidos=len(records),
            estado=status_kind,
            detalle=detail,
        )
    except PermissionError:
        raise
    except Exception as exc:
        return [], FileAuditSummary(
            archivo="Binance API · Pay & Internas",
            extraidos=0,
            estado="error",
            detalle=str(exc)[:240],
        )


async def fetch_spot_deposits(
    client: httpx.AsyncClient,
    base_url: str,
    api_key: str,
    api_secret: str,
    time_offset_ms: int,
    start_ms: int,
    end_ms: int,
    tz: timezone | ZoneInfo,
) -> tuple[list[RawRecordPayload], FileAuditSummary]:
    """Extrae depósitos acreditados en blockchain (/sapi/v1/capital/deposit/hisrec) en USDT/USDC."""
    records: list[RawRecordPayload] = []
    seen_dep_ids: set[str] = set()

    try:
        for w_start, w_end in split_time_windows(start_ms, end_ms, max_days=MAX_WINDOW_DAYS):
            offset = 0
            while True:
                items = await _signed_get(
                    client=client,
                    base_url=base_url,
                    path="/sapi/v1/capital/deposit/hisrec",
                    params={
                        "status": 1,
                        "startTime": w_start,
                        "endTime": w_end,
                        "offset": offset,
                        "limit": 1000,
                    },
                    api_key=api_key,
                    api_secret=api_secret,
                    time_offset_ms=time_offset_ms,
                )
                if not isinstance(items, list) or not items:
                    break

                for dep in items:
                    dep_id = str(dep.get("id") or dep.get("txId") or "")
                    if dep_id and dep_id in seen_dep_ids:
                        continue
                    if dep_id:
                        seen_dep_ids.add(dep_id)

                    if int(dep.get("status", 0)) != 1:
                        continue

                    coin = str(dep.get("coin") or "").strip().upper()
                    if coin not in ALLOWED_COINS:
                        continue

                    insert_ms = int(dep.get("insertTime") or 0)
                    if not (start_ms <= insert_ms <= end_ms):
                        continue

                    try:
                        amount_dec = Decimal(str(dep.get("amount") or "0"))
                    except InvalidOperation:
                        continue

                    if amount_dec <= Decimal("0"):
                        continue

                    dt_local = datetime.fromtimestamp(insert_ms / 1000.0, tz=tz)
                    network = str(dep.get("network") or "SPOT").strip()
                    tx_hash = str(dep.get("txId") or dep_id)
                    short_tx = tx_hash[-8:] if tx_hash else "red"

                    records.append(
                        RawRecordPayload(
                            fecha=dt_local.strftime("%Y-%m-%d"),
                            hora=dt_local.strftime("%H:%M:%S"),
                            usuario=f"Depósito {network} ({short_tx})",
                            monto=str(amount_dec),
                            moneda=coin,
                            estado="Completado",
                            id_orden=(dep_id or tx_hash or None),
                            origen=f"API Depósito {network}",
                        )
                    )

                if len(items) < 1000:
                    break
                offset += 1000

        status_kind = "ok" if records else "sin_registros"
        detail = (
            f"{len(records)} depósito(s) blockchain acreditado(s) vía /sapi/v1/capital/deposit/hisrec"
            if records
            else "0 depósitos blockchain USDT/USDC en el rango indicado"
        )
        return records, FileAuditSummary(
            archivo="Binance API · Depósitos Red",
            extraidos=len(records),
            estado=status_kind,
            detalle=detail,
        )
    except PermissionError:
        raise
    except Exception as exc:
        return [], FileAuditSummary(
            archivo="Binance API · Depósitos Red",
            extraidos=0,
            estado="error",
            detalle=str(exc)[:240],
        )


async def fetch_p2p_c2c_receptions(
    client: httpx.AsyncClient,
    base_url: str,
    api_key: str,
    api_secret: str,
    time_offset_ms: int,
    start_ms: int,
    end_ms: int,
    tz: timezone | ZoneInfo,
    direccion_filtro: str = "recibido",
) -> tuple[list[RawRecordPayload], FileAuditSummary]:
    """Extrae órdenes completadas P2P/C2C (/sapi/v1/c2c/orderMatch/listUserOrderHistory) filtrando BUY/SELL."""
    records: list[RawRecordPayload] = []
    seen_orders: set[str] = set()
    dir_filter = direccion_filtro if direccion_filtro in ("recibido", "enviado", "ambos") else "recibido"

    trade_modes: list[tuple[str, str]] = []
    if dir_filter in ("recibido", "ambos"):
        trade_modes.append(("BUY", "recibido"))
    if dir_filter in ("enviado", "ambos"):
        trade_modes.append(("SELL", "enviado"))

    try:
        for trade_type, tx_dir in trade_modes:
            for w_start, w_end in split_time_windows(start_ms, end_ms, max_days=MAX_WINDOW_DAYS):
                page = 1
                while page <= 50:
                    payload = await _signed_get(
                        client=client,
                        base_url=base_url,
                        path="/sapi/v1/c2c/orderMatch/listUserOrderHistory",
                        params={
                            "tradeType": trade_type,
                            "startTimestamp": w_start,
                            "endTimestamp": w_end,
                            "page": page,
                            "rows": 100,
                        },
                        api_key=api_key,
                        api_secret=api_secret,
                        time_offset_ms=time_offset_ms,
                    )

                    items = payload.get("data", []) if isinstance(payload, dict) else []
                    if not items:
                        break

                    for order in items:
                        order_no = str(order.get("orderNumber") or "")
                        dedup_key = f"{trade_type}:{order_no}"
                        if order_no and dedup_key in seen_orders:
                            continue
                        if order_no:
                            seen_orders.add(dedup_key)

                        status_str = str(order.get("orderStatus") or "").upper()
                        if status_str not in ("COMPLETED", "4"):
                            continue

                        asset = str(order.get("asset") or "").strip().upper()
                        if asset not in ALLOWED_COINS:
                            continue

                        create_ms = int(order.get("createTime") or 0)
                        if not (start_ms <= create_ms <= end_ms):
                            continue

                        try:
                            amount_dec = Decimal(str(order.get("amount") or "0"))
                        except InvalidOperation:
                            continue

                        if amount_dec <= Decimal("0"):
                            continue

                        dt_local = datetime.fromtimestamp(create_ms / 1000.0, tz=tz)
                        counterparty = (
                            str(order.get("counterPartNickName") or "").strip()
                            or f"P2P-{order_no[-6:]}"
                        )
                        dir_tag = "Recibido" if tx_dir == "recibido" else "Enviado"

                        records.append(
                            RawRecordPayload(
                                fecha=dt_local.strftime("%Y-%m-%d"),
                                hora=dt_local.strftime("%H:%M:%S"),
                                usuario=counterparty,
                                monto=str(amount_dec),
                                moneda=asset,
                                estado="Completado",
                                id_orden=order_no or None,
                                origen=f"API Binance P2P {dir_tag} ({trade_type} #{order_no[-8:]})",
                                direccion=tx_dir,
                            )
                        )

                    if len(items) < 100:
                        break
                    page += 1

        status_kind = "ok" if records else "sin_registros"
        dir_desc = {
            "recibido": "recibida(s) (BUY)",
            "enviado": "enviada(s) (SELL)",
            "ambos": "recibida(s)/enviada(s) (BUY+SELL)",
        }[dir_filter]
        detail = (
            f"{len(records)} orden(es) P2P/C2C {dir_desc} vía /sapi/v1/c2c/orderMatch/listUserOrderHistory"
            if records
            else f"0 órdenes P2P/C2C {dir_desc} USDT/USDC en el rango indicado"
        )
        return records, FileAuditSummary(
            archivo="Binance API · P2P / C2C",
            extraidos=len(records),
            estado=status_kind,
            detalle=detail,
        )
    except PermissionError:
        raise
    except Exception as exc:
        return [], FileAuditSummary(
            archivo="Binance API · P2P / C2C",
            extraidos=0,
            estado="error",
            detalle=str(exc)[:240],
        )


async def fetch_binance_period_transactions(
    fecha_inicio: str,
    fecha_fin: str,
    api_key: str | None = None,
    api_secret: str | None = None,
    zona_horaria: str = "America/Caracas",
    incluir_pay: bool = True,
    incluir_depositos: bool = True,
    incluir_p2p: bool = True,
    direccion_filtro: str = "recibido",
) -> tuple[list[RawRecordPayload], list[FileAuditSummary]]:
    """Conecta a la API de Binance y extrae transacciones USDT/USDC filtradas por dirección en cualquier período."""
    eff_key = (api_key or os.getenv("BINANCE_API_KEY") or "").strip()
    eff_secret = (api_secret or os.getenv("BINANCE_API_SECRET") or "").strip()

    if not eff_key or not eff_secret:
        raise PermissionError(
            "Ingresa tu BINANCE_API_KEY y BINANCE_API_SECRET (permiso de Solo Lectura) en Configurar APIs o en el archivo .env."
        )

    if not incluir_pay and not incluir_depositos and not incluir_p2p:
        raise ValueError(
            "Selecciona al menos un canal de extracción (Binance Pay, Depósitos en Red o P2P/C2C)."
        )

    dir_filter = direccion_filtro if direccion_filtro in ("recibido", "enviado", "ambos") else "recibido"
    start_ms, end_ms, tz = parse_period_bounds_ms(fecha_inicio, fecha_fin, zona_horaria)

    async with httpx.AsyncClient() as client:
        base_url, time_offset_ms, _ = await _select_working_mirror_and_offset(client)

        all_records: list[RawRecordPayload] = []
        summaries: list[FileAuditSummary] = []

        if incluir_pay:
            pay_recs, pay_sum = await fetch_binance_pay_receptions(
                client=client,
                base_url=base_url,
                api_key=eff_key,
                api_secret=eff_secret,
                time_offset_ms=time_offset_ms,
                start_ms=start_ms,
                end_ms=end_ms,
                tz=tz,
                direccion_filtro=dir_filter,
            )
            all_records.extend(pay_recs)
            summaries.append(pay_sum)

        if incluir_depositos and dir_filter in ("recibido", "ambos"):
            dep_recs, dep_sum = await fetch_spot_deposits(
                client=client,
                base_url=base_url,
                api_key=eff_key,
                api_secret=eff_secret,
                time_offset_ms=time_offset_ms,
                start_ms=start_ms,
                end_ms=end_ms,
                tz=tz,
            )
            all_records.extend(dep_recs)
            summaries.append(dep_sum)

        if incluir_p2p:
            p2p_recs, p2p_sum = await fetch_p2p_c2c_receptions(
                client=client,
                base_url=base_url,
                api_key=eff_key,
                api_secret=eff_secret,
                time_offset_ms=time_offset_ms,
                start_ms=start_ms,
                end_ms=end_ms,
                tz=tz,
                direccion_filtro=dir_filter,
            )
            all_records.extend(p2p_recs)
            summaries.append(p2p_sum)

    return all_records, summaries


def build_demo_binance_api_period(
    fecha_inicio: str,
    fecha_fin: str,
    direccion_filtro: str = "recibido",
) -> tuple[list[RawRecordPayload], list[FileAuditSummary]]:
    """
    Genera transacciones deterministas de demostración para CUALQUIER rango histórico seleccionado
    (incluyendo fechas anteriores al 29-11-26, semanas o meses atrás), claramente etiquetadas [DEMO].
    """
    d_start = datetime.strptime(fecha_inicio.strip(), "%Y-%m-%d").date()
    d_end = datetime.strptime(fecha_fin.strip(), "%Y-%m-%d").date()
    if d_start > d_end:
        raise ValueError("La fecha de inicio no puede ser mayor que la fecha fin.")

    dir_filter = direccion_filtro if direccion_filtro in ("recibido", "enviado", "ambos") else "recibido"

    # Limitar generación demo a máximo 120 días para mantener respuesta instantánea
    total_days = (d_end - d_start).days + 1
    step = max(1, total_days // 90)

    demo_merchants = [
        ("Distribuidora_Avila", "USDT", "API Binance Pay [DEMO]"),
        ("carlos_mayorista", "USDT", "API Binance Pay [DEMO]"),
        ("Inversiones_Maracaibo", "USDC", "API Binance Pay [DEMO]"),
        ("importadora_este", "USDT", "API Depósito TRX [DEMO]"),
        ("Comercial_Chacao", "USDT", "API Binance P2P [DEMO]"),
        ("Grupo_LasMercedes", "USDC", "API Binance Pay [DEMO]"),
    ]

    generated: list[RawRecordPayload] = []
    cur = d_start
    while cur <= d_end:
        iso_str = cur.strftime("%Y-%m-%d")
        seed = int(hashlib.sha256(iso_str.encode("utf-8")).hexdigest()[:8], 16)
        # 1 a 2 transacciones deterministas por jornada
        count_for_day = 1 + (seed % 2)
        for idx in range(count_for_day):
            m_name, m_coin, m_orig = demo_merchants[(seed + idx) % len(demo_merchants)]
            hour = 9 + ((seed >> (idx + 2)) % 12)
            minute = (seed >> (idx + 5)) % 60
            second = (seed >> (idx + 8)) % 60
            dollars = 450 + ((seed >> (idx * 3 + 1)) % 3800)
            cents = ((seed >> (idx + 4)) % 4) * 25
            if dir_filter == "ambos":
                tx_dir = "enviado" if (seed + idx) % 3 == 0 else "recibido"
            else:
                tx_dir = dir_filter
            generated.append(
                RawRecordPayload(
                    fecha=iso_str,
                    hora=f"{hour:02d}:{minute:02d}:{second:02d}",
                    usuario=m_name,
                    monto=f"{dollars}.{cents:02d}",
                    moneda=m_coin,
                    estado="Completado",
                    id_orden=f"2026{seed % 100000000000:011d}{idx}",
                    origen=m_orig,
                    direccion=tx_dir,
                )
            )
        cur += timedelta(days=step)

    summaries = [
        FileAuditSummary(
            archivo=f"Simulación Demo ({fecha_inicio} a {fecha_fin})",
            extraidos=len(generated),
            estado="ok" if generated else "sin_registros",
            detalle=f"Datos de prueba [DEMO] ({dir_filter}): {len(generated)} transacciones generadas en el período",
        )
    ]
    return generated, summaries
