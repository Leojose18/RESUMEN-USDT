"""Motor determinista de auditoría, desduplicación y cálculo exacto con decimal.Decimal."""

from __future__ import annotations

import csv
import hashlib
import io
import re
from collections import defaultdict
from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Iterable, Literal

from app.schemas import (
    AuditedTransaction,
    DailySummaryItem,
    DuplicateRecordInfo,
    FileAuditSummary,
    GlobalTotals,
    RawRecordPayload,
    ReconciliationResponse,
)

COMMISSION_RATE = Decimal("0.019")  # 1.90% fijo constante
TWO_PLACES = Decimal("0.01")
ZERO = Decimal("0.00")

VALID_CURRENCIES = {"USDT", "USDC"}
COMPLETED_STATES = {"completado", "completed", "exitoso", "successful", "recibido", "success"}
BLURRY_TIME_MARKERS = {"", "n/d", "nd", "n/a", "na", "null", "none", "borroso", "borrosa", "ilegible", "--:--:--"}


def quantize_money(value: Decimal) -> Decimal:
    """Redondea estrictamente a 2 decimales usando ROUND_HALF_UP."""
    return value.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def parse_decimal_input(raw: float | int | str | Decimal) -> Decimal:
    """Convierte entradas numéricas o cadenas (regionales o estándar) a Decimal cuantizado."""
    if isinstance(raw, Decimal):
        return quantize_money(raw)
    if isinstance(raw, int):
        return quantize_money(Decimal(raw))
    if isinstance(raw, float):
        return quantize_money(Decimal(str(raw)))

    text = str(raw).strip()
    if not text:
        return ZERO

    # Limpiar símbolos de moneda o espacios
    text = re.sub(r"[^\d,.\-+]", "", text)
    if not text or text in {"-", "+"}:
        return ZERO

    if "," in text and "." in text:
        if text.rfind(",") > text.rfind("."):
            # Formato regional: 24.380,99 -> 24380.99
            text = text.replace(".", "").replace(",", ".")
        else:
            # Formato anglosajón: 24,380.99 -> 24380.99
            text = text.replace(",", "")
    elif "," in text:
        # Formato decimal con coma: 500,25 -> 500.25
        parts = text.split(",")
        if len(parts) == 2 and len(parts[1]) <= 2:
            text = text.replace(",", ".")
        else:
            text = text.replace(",", "")

    try:
        return quantize_money(Decimal(text))
    except InvalidOperation as exc:
        raise ValueError(f"Monto inválido: {raw!r}") from exc


def format_regional(value: Decimal) -> str:
    """Formatea con punto (.) para miles y coma (,) para decimales (ej. 24.380,99)."""
    q = quantize_money(value)
    sign = "-" if q < ZERO else ""
    abs_q = abs(q)
    int_part, dec_part = f"{abs_q:.2f}".split(".")
    int_with_dots = f"{int(int_part):,}".replace(",", ".")
    return f"{sign}{int_with_dots},{dec_part}"


def format_csv_decimal(value: Decimal) -> str:
    """Formatea con punto (.) para decimales sin separador de miles (ej. 24380.99)."""
    q = quantize_money(value)
    return f"{q:.2f}"


def normalize_date(raw_date: str) -> str:
    """Normaliza una fecha a formato estricto YYYY-MM-DD."""
    cleaned = raw_date.strip()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", cleaned):
        return cleaned

    for fmt in ("%Y/%m/%d", "%d-%m-%Y", "%d/%m/%Y", "%d-%m-%y", "%d/%m/%y"):
        try:
            return datetime.strptime(cleaned, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue

    # Si viene MM-DD sin año, asumir año en curso
    if re.fullmatch(r"\d{2}-\d{2}", cleaned):
        year = datetime.now().year
        return f"{year}-{cleaned}"

    raise ValueError(f"Fecha con formato no reconocido: {raw_date!r}")


def date_to_ddmmaa(yyyy_mm_dd: str) -> str:
    """Convierte YYYY-MM-DD a DD-MM-AA."""
    try:
        dt = datetime.strptime(yyyy_mm_dd.strip(), "%Y-%m-%d")
        return dt.strftime("%d-%m-%y")
    except ValueError:
        cleaned = yyyy_mm_dd.strip()
        if re.fullmatch(r"\d{2}-\d{2}-\d{2}", cleaned):
            return cleaned
        return cleaned


def normalize_shipping_date(raw_shipping_date: str) -> str:
    """Normaliza la fecha de envío al formato DD-MM-AA para el cierre de WhatsApp."""
    cleaned = raw_shipping_date.strip()
    if not cleaned:
        return datetime.now().strftime("%d-%m-%y")
    if re.fullmatch(r"\d{2}-\d{2}-\d{2}", cleaned):
        return cleaned
    try:
        iso_date = normalize_date(cleaned)
        return date_to_ddmmaa(iso_date)
    except ValueError:
        return cleaned


def normalize_time(raw_time: str) -> str:
    """Normaliza la hora a HH:MM:SS o exactamente 'N/D' si está borrosa/distorsionada."""
    cleaned = raw_time.strip()
    if cleaned.lower() in BLURRY_TIME_MARKERS:
        return "N/D"

    # Si contiene marcadores de duda como '?' o '*'
    if "?" in cleaned or "*" in cleaned:
        return "N/D"

    m_hms = re.fullmatch(r"(\d{1,2}):(\d{2}):(\d{2})", cleaned)
    if m_hms:
        h, m, s = int(m_hms.group(1)), int(m_hms.group(2)), int(m_hms.group(3))
        if 0 <= h <= 23 and 0 <= m <= 59 and 0 <= s <= 59:
            return f"{h:02d}:{m:02d}:{s:02d}"
        return "N/D"

    m_hm = re.fullmatch(r"(\d{1,2}):(\d{2})", cleaned)
    if m_hm:
        h, m = int(m_hm.group(1)), int(m_hm.group(2))
        if 0 <= h <= 23 and 0 <= m <= 59:
            return f"{h:02d}:{m:02d}:00"
        return "N/D"

    return "N/D"


def sanitize_client_name(raw_client: str) -> str:
    """Limpia el nombre de cliente evitando prefijos repetidos como 'CLIENTE:'."""
    cleaned = raw_client.strip()
    cleaned = re.sub(r"^(?:cliente\s*:\s*)+", "", cleaned, flags=re.IGNORECASE).strip()
    return cleaned or "TIENDA"


def parse_commission_pct(raw_pct: str | float | Decimal | None) -> tuple[Decimal, str]:
    """Convierte un porcentaje editable (por defecto 1,90%) a tasa Decimal y etiqueta regional."""
    if raw_pct is None or str(raw_pct).strip() == "":
        return COMMISSION_RATE, "1,90%"
    try:
        pct_val = parse_decimal_input(raw_pct)
    except ValueError:
        return COMMISSION_RATE, "1,90%"
    if pct_val < ZERO or pct_val > Decimal("100.00"):
        return COMMISSION_RATE, "1,90%"
    rate = pct_val / Decimal("100")
    return rate, f"{format_regional(pct_val)}%"


def calculate_row_amounts(
    monto: Decimal,
    rate: Decimal = COMMISSION_RATE,
) -> tuple[Decimal, Decimal, Decimal]:
    """Calcula (monto, comision, neto) usando Decimal y ROUND_HALF_UP a 2 decimales."""
    monto_q = quantize_money(monto)
    comision_q = quantize_money(monto_q * rate)
    neto_q = quantize_money(monto_q - comision_q)
    return monto_q, comision_q, neto_q


def build_whatsapp_message(
    cliente_limpio: str,
    daily_items: list[DailySummaryItem],
    totales: GlobalTotals,
    fecha_envio_ddmmaa: str,
    orden_dias: Literal["desc", "asc"] = "desc",
    transactions: list[AuditedTransaction] | None = None,
    modo_whatsapp: Literal["transacciones", "diario"] = "transacciones",
) -> str:
    """Construye el texto exacto para WhatsApp listando cada transacción recibida (o agrupado por día)."""
    lines: list[str] = [
        "*Pagos enviados a Binance*",
        f"_(CLIENTE: {cliente_limpio}):_",
        "",
    ]

    if modo_whatsapp == "transacciones" and transactions is not None:
        ordered_txs = list(transactions)
        if orden_dias == "asc":
            ordered_txs.sort(key=lambda t: (t.fecha, "" if t.hora == "N/D" else t.hora))
        else:
            ordered_txs.sort(
                key=lambda t: (t.fecha, "" if t.hora == "N/D" else t.hora),
                reverse=True,
            )
        if ordered_txs:
            for tx in ordered_txs:
                lines.append(f"Dia {tx.fecha_ddmmaa}: {tx.monto_regional}")
        else:
            lines.append("Dia --: 0,00")
    else:
        ordered_days = list(daily_items)
        if orden_dias == "asc":
            ordered_days.sort(key=lambda d: d.fecha)
        else:
            ordered_days.sort(key=lambda d: d.fecha, reverse=True)

        if ordered_days:
            for day in ordered_days:
                lines.append(f"Dia {day.fecha_ddmmaa}: {day.bruto_regional}")
        else:
            lines.append("Dia --: 0,00")

    lines.extend(
        [
            "",
            f"*Total Recibido: {totales.total_recibido_regional} $*",
            "",
            f"*Se cambió {totales.tasa_comision_pct}:*",
            f"• Banesco Panama: {totales.banesco_panama_regional} $",
            f"• Zelle: {totales.zelle_regional} $",
            "",
            f"*Total enviado: {totales.total_enviado_regional} $ ({fecha_envio_ddmmaa})*",
        ]
    )
    return "\n".join(lines)


def build_csv_content(transactions: list[AuditedTransaction]) -> str:
    """Genera contenido CSV con punto decimal sin separador de miles para Excel y Google Sheets."""
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(
        [
            "Fecha",
            "Hora",
            "Usuario",
            "ID_Orden",
            "Moneda",
            "Monto_Recibido",
            "Comision_1.90%",
            "Neto_Enviar",
            "Estado",
            "Imagen_Origen",
        ]
    )
    for tx in transactions:
        writer.writerow(
            [
                tx.fecha,
                tx.hora,
                tx.usuario,
                tx.id_orden or "",
                tx.moneda,
                tx.monto_csv,
                tx.comision_csv,
                tx.neto_csv,
                tx.estado,
                tx.origen or "",
            ]
        )
    return buffer.getvalue()


def reconcile_records(
    raw_records: Iterable[RawRecordPayload],
    cliente: str = "TIENDA",
    zelle_monto: str | float | Decimal = "0",
    fecha_envio: str = "",
    orden_dias_whatsapp: Literal["desc", "asc"] = "desc",
    modo_whatsapp: Literal["transacciones", "diario"] = "transacciones",
    comision_pct: str | float | Decimal = "1,90",
    panama_monto: str | float | Decimal | None = "",
    duplicados_previos: int = 0,
    duplicados_detalle_previos: list[DuplicateRecordInfo] | None = None,
    archivos_procesados: list[FileAuditSummary] | None = None,
    extra_warnings: list[str] | None = None,
) -> ReconciliationResponse:
    """
    Ejecuta el ciclo completo de reconciliación:
    1. Validación y normalización de campos.
    2. Desduplicación estricta por clave única (fecha, hora, usuario, monto).
    3. Ordenamiento descendente por fecha y hora (más reciente arriba).
    4. Cálculos en Python con decimal.Decimal y ROUND_HALF_UP a 2 decimales.
    5. Generación de formato WhatsApp y CSV compatible con Excel/Google Sheets.
    """
    commission_rate, commission_label = parse_commission_pct(comision_pct)
    warnings: list[str] = list(extra_warnings or [])
    seen_keys: set[tuple[str, str, str, Decimal]] = set()
    duplicates_detail: list[DuplicateRecordInfo] = list(duplicados_detalle_previos or [])
    duplicates_count = int(duplicados_previos)
    non_completed_count = 0
    total_input_count = 0

    normalized_unique: list[dict] = []

    for idx, item in enumerate(raw_records, start=1):
        total_input_count += 1
        estado_norm = item.estado.strip().lower()
        if estado_norm not in COMPLETED_STATES:
            non_completed_count += 1
            warnings.append(
                f"Registro omitido por estado no completado ({item.estado!r}) de usuario {item.usuario!r}."
            )
            continue

        try:
            fecha_iso = normalize_date(item.fecha)
        except ValueError as err:
            warnings.append(f"Fila #{idx} omitida: {err}")
            continue

        hora_norm = normalize_time(item.hora)
        usuario_norm = item.usuario.strip() or "Desconocido"

        moneda_norm = item.moneda.strip().upper()
        if moneda_norm not in VALID_CURRENCIES:
            warnings.append(
                f"Fila #{idx} omitida: moneda {item.moneda!r} no permitida (solo USDT o USDC)."
            )
            continue

        try:
            monto_dec = parse_decimal_input(item.monto)
        except ValueError as err:
            warnings.append(f"Fila #{idx} omitida: {err}")
            continue

        if monto_dec <= ZERO:
            warnings.append(
                f"Fila #{idx} omitida: el monto debe ser positivo ({item.monto!r})."
            )
            continue

        unique_key = (fecha_iso, hora_norm, usuario_norm, monto_dec)
        if unique_key in seen_keys:
            duplicates_count += 1
            duplicates_detail.append(
                DuplicateRecordInfo(
                    fecha=fecha_iso,
                    hora=hora_norm,
                    usuario=usuario_norm,
                    monto_regional=format_regional(monto_dec),
                    monto_csv=format_csv_decimal(monto_dec),
                    moneda=moneda_norm,
                    origen=item.origen,
                )
            )
            continue

        seen_keys.add(unique_key)
        direccion_norm = "enviado" if str(getattr(item, "direccion", "recibido")).lower() == "enviado" else "recibido"
        raw_order_id = str(getattr(item, "id_orden", None) or "").strip() or None
        normalized_unique.append(
            {
                "fecha": fecha_iso,
                "hora": hora_norm,
                "usuario": usuario_norm,
                "monto": monto_dec,
                "moneda": moneda_norm,
                "estado": "Completado",
                "direccion": direccion_norm,
                "id_orden": raw_order_id,
                "origen": item.origen,
            }
        )

    normalized_unique.sort(
        key=lambda r: (r["fecha"], "" if r["hora"] == "N/D" else r["hora"]),
        reverse=True,
    )

    audited_transactions: list[AuditedTransaction] = []
    daily_buckets: dict[str, list[Decimal]] = defaultdict(list)

    total_recibido = ZERO
    suma_comision_filas = ZERO
    suma_neto_filas = ZERO

    for pos, rec in enumerate(normalized_unique, start=1):
        monto_q, comision_q, neto_q = calculate_row_amounts(rec["monto"], rate=commission_rate)
        total_recibido = quantize_money(total_recibido + monto_q)
        suma_comision_filas = quantize_money(suma_comision_filas + comision_q)
        suma_neto_filas = quantize_money(suma_neto_filas + neto_q)
        daily_buckets[rec["fecha"]].append(monto_q)

        raw_hash = hashlib.sha1(
            f"{rec['fecha']}|{rec['hora']}|{rec['usuario']}|{monto_q:.2f}|{pos}".encode("utf-8")
        ).hexdigest()[:10]

        audited_transactions.append(
            AuditedTransaction(
                id=raw_hash,
                id_orden=rec["id_orden"],
                fecha=rec["fecha"],
                fecha_ddmmaa=date_to_ddmmaa(rec["fecha"]),
                hora=rec["hora"],
                usuario=rec["usuario"],
                moneda=rec["moneda"],
                estado=rec["estado"],
                direccion=rec["direccion"],
                origen=rec["origen"],
                monto_csv=format_csv_decimal(monto_q),
                comision_csv=format_csv_decimal(comision_q),
                neto_csv=format_csv_decimal(neto_q),
                monto_regional=format_regional(monto_q),
                comision_regional=format_regional(comision_q),
                neto_regional=format_regional(neto_q),
            )
        )

    daily_summary: list[DailySummaryItem] = []
    for fecha_key in sorted(daily_buckets.keys(), reverse=True):
        pagos_dia = daily_buckets[fecha_key]
        bruto_dia = quantize_money(sum(pagos_dia, ZERO))
        _, comision_dia, neto_dia = calculate_row_amounts(bruto_dia, rate=commission_rate)
        daily_summary.append(
            DailySummaryItem(
                fecha=fecha_key,
                fecha_ddmmaa=date_to_ddmmaa(fecha_key),
                cantidad_pagos=len(pagos_dia),
                bruto_csv=format_csv_decimal(bruto_dia),
                comision_csv=format_csv_decimal(comision_dia),
                neto_csv=format_csv_decimal(neto_dia),
                bruto_regional=format_regional(bruto_dia),
                comision_regional=format_regional(comision_dia),
                neto_regional=format_regional(neto_dia),
            )
        )

    total_comision = quantize_money(total_recibido * commission_rate)
    total_neto = quantize_money(total_recibido - total_comision)

    try:
        zelle_dec = parse_decimal_input(zelle_monto)
    except ValueError:
        warnings.append("Monto Zelle inválido; se estableció en 0,00 $.")
        zelle_dec = ZERO

    if zelle_dec < ZERO:
        warnings.append("El monto Zelle no puede ser negativo; se estableció en 0,00 $.")
        zelle_dec = ZERO

    panama_str = "" if panama_monto is None else str(panama_monto).strip()
    if panama_str != "":
        try:
            banesco_panama = parse_decimal_input(panama_str)
            if banesco_panama < ZERO:
                banesco_panama = ZERO
        except ValueError:
            warnings.append("Monto Banesco Panamá inválido; se calculó automáticamente.")
            banesco_panama = quantize_money(total_neto - zelle_dec)
    else:
        banesco_panama = quantize_money(total_neto - zelle_dec)

    total_enviado = quantize_money(banesco_panama + zelle_dec)

    totales = GlobalTotals(
        tasa_comision_pct=commission_label,
        total_recibido_csv=format_csv_decimal(total_recibido),
        total_comision_csv=format_csv_decimal(total_comision),
        total_neto_csv=format_csv_decimal(total_neto),
        banesco_panama_csv=format_csv_decimal(banesco_panama),
        zelle_csv=format_csv_decimal(zelle_dec),
        total_enviado_csv=format_csv_decimal(total_enviado),
        total_recibido_regional=format_regional(total_recibido),
        total_comision_regional=format_regional(total_comision),
        total_neto_regional=format_regional(total_neto),
        banesco_panama_regional=format_regional(banesco_panama),
        zelle_regional=format_regional(zelle_dec),
        total_enviado_regional=format_regional(total_enviado),
        suma_comision_filas_regional=format_regional(suma_comision_filas),
        suma_neto_filas_regional=format_regional(suma_neto_filas),
    )

    cliente_limpio = sanitize_client_name(cliente)
    fecha_envio_ddmmaa = normalize_shipping_date(fecha_envio)

    whatsapp_texto = build_whatsapp_message(
        cliente_limpio=cliente_limpio,
        daily_items=daily_summary,
        totales=totales,
        fecha_envio_ddmmaa=fecha_envio_ddmmaa,
        orden_dias=orden_dias_whatsapp,
        transactions=audited_transactions,
        modo_whatsapp=modo_whatsapp,
    )
    csv_contenido = build_csv_content(audited_transactions)

    return ReconciliationResponse(
        cliente_limpio=cliente_limpio,
        fecha_envio_ddmmaa=fecha_envio_ddmmaa,
        orden_dias_whatsapp=orden_dias_whatsapp,
        modo_whatsapp=modo_whatsapp,
        total_registros_entrada=total_input_count + int(duplicados_previos),
        registros_unicos=len(audited_transactions),
        duplicados_omitidos=duplicates_count,
        no_completados_omitidos=non_completed_count,
        duplicados_detalle=duplicates_detail,
        transacciones=audited_transactions,
        resumen_diario=daily_summary,
        totales=totales,
        whatsapp_texto=whatsapp_texto,
        csv_contenido=csv_contenido,
        archivos_procesados=list(archivos_procesados or []),
        advertencias=warnings,
    )


def build_demo_batch() -> tuple[list[RawRecordPayload], list[FileAuditSummary]]:
    """
    Genera un lote demostrativo realista de capturas de Binance Pay con:
    - Múltiples días (ordenamiento descendente)
    - Registros solapados entre capturas para evidenciar la desduplicación estricta
    - Hora borrosa ("N/D")
    - Monedas USDT y USDC
    - Montos con centavos para verificar ROUND_HALF_UP exacto (ej. 24.380,99 $)
    """
    demo_records = [
        RawRecordPayload(
            fecha="2026-12-01",
            hora="18:42:15",
            usuario="Distribuidora_Avila",
            monto=5420.50,
            moneda="USDT",
            estado="Completado",
            origen="captura_lote_01.png",
        ),
        RawRecordPayload(
            fecha="2026-12-01",
            hora="15:19:04",
            usuario="carlos_mayorista",
            monto=3180.25,
            moneda="USDT",
            estado="Completado",
            origen="captura_lote_01.png",
        ),
        RawRecordPayload(
            fecha="2026-12-01",
            hora="N/D",
            usuario="Inversiones_Maracaibo",
            monto=1850.00,
            moneda="USDC",
            estado="Completado",
            origen="captura_lote_01.png",
        ),
        # Duplicado exacto por solapamiento al hacer scroll en captura_lote_02.jpg
        RawRecordPayload(
            fecha="2026-12-01",
            hora="15:19:04",
            usuario="carlos_mayorista",
            monto=3180.25,
            moneda="USDT",
            estado="Completado",
            origen="captura_lote_02.jpg",
        ),
        RawRecordPayload(
            fecha="2026-11-30",
            hora="21:08:53",
            usuario="importadora_este",
            monto=6210.24,
            moneda="USDT",
            estado="Completado",
            origen="captura_lote_02.jpg",
        ),
        RawRecordPayload(
            fecha="2026-11-30",
            hora="11:34:29",
            usuario=" Comercial_Chacao ",
            monto=2940.00,
            moneda="USDT",
            estado="Completado",
            origen="captura_lote_02.jpg",
        ),
        # Segundo duplicado exacto en captura_lote_03.png
        RawRecordPayload(
            fecha="2026-11-30",
            hora="11:34:29",
            usuario="Comercial_Chacao",
            monto=2940.0,
            moneda="USDT",
            estado="Completado",
            origen="captura_lote_03.png",
        ),
        RawRecordPayload(
            fecha="2026-11-29",
            hora="19:55:10",
            usuario="Grupo_LasMercedes",
            monto=4780.00,
            moneda="USDC",
            estado="Completado",
            origen="captura_lote_03.png",
        ),
    ]

    files_summary = [
        FileAuditSummary(archivo="captura_lote_01.png (Demo)", extraidos=3, estado="ok"),
        FileAuditSummary(
            archivo="captura_lote_02.jpg (Demo)",
            extraidos=3,
            estado="ok",
            detalle="Incluyó 1 solapamiento detectado",
        ),
        FileAuditSummary(
            archivo="captura_lote_03.png (Demo)",
            extraidos=2,
            estado="ok",
            detalle="Incluyó 1 solapamiento detectado",
        ),
    ]
    return demo_records, files_summary
