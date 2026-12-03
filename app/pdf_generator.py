"""Generador de reportes PDF con diseño idéntico al historial de Binance Pay (Activos / Pay)."""

from __future__ import annotations

import io
from decimal import Decimal
from reportlab.lib.colors import HexColor
from reportlab.pdfgen import canvas

from app.schemas import ReconciliationResponse

# Paleta oficial Binance Pay Dark Mode
BG_DARK = HexColor("#181C23")
CARD_BG = HexColor("#1E2329")
BORDER_SUBTLE = HexColor("#262C36")
TEXT_PRIMARY = HexColor("#EAECEF")
TEXT_SECONDARY = HexColor("#B7BDC6")
TEXT_MUTED = HexColor("#848E9C")
GREEN_BINANCE = HexColor("#0ECB81")

PAGE_W = 430.0
PAGE_H = 780.0
MARGIN_X = 24.0


def format_binance_amount(monto_csv: str) -> str:
    """Formatea montos al estilo exacto de Binance Pay (ej. 32.50 -> 32.5, 351.00 -> 351, 146.25 -> 146.25)."""
    try:
        dec = Decimal(monto_csv)
        normalized = f"{dec.normalize():f}"
        if "." in normalized:
            normalized = normalized.rstrip("0").rstrip(".")
        return normalized
    except Exception:
        return monto_csv


def _draw_page_background_and_header(
    c: canvas.Canvas,
    periodo_texto: str,
    page_num: int,
    total_pages: int,
) -> float:
    """Dibuja fondo oscuro Binance Pay, encabezado Activos/Pay, filtro Recibido y período."""
    c.setFillColor(BG_DARK)
    c.rect(0, 0, PAGE_W, PAGE_H, stroke=0, fill=1)

    # Flecha izquierda "←"
    arrow_y = PAGE_H - 34
    c.setStrokeColor(TEXT_PRIMARY)
    c.setLineWidth(1.8)
    c.line(MARGIN_X + 2, arrow_y, MARGIN_X + 16, arrow_y)
    c.line(MARGIN_X + 2, arrow_y, MARGIN_X + 8, arrow_y + 5.5)
    c.line(MARGIN_X + 2, arrow_y, MARGIN_X + 8, arrow_y - 5.5)

    # Título centrado: Activos ▾ / Pay
    c.setFillColor(TEXT_PRIMARY)
    c.setFont("Helvetica-Bold", 15)
    c.drawCentredString(PAGE_W / 2 - 4, PAGE_H - 38, "Activos")

    # Triángulo pequeño ▾ al lado de Activos
    tri_x = PAGE_W / 2 + 28
    tri_y = PAGE_H - 32
    p = c.beginPath()
    p.moveTo(tri_x, tri_y)
    p.lineTo(tri_x + 6, tri_y)
    p.lineTo(tri_x + 3, tri_y - 4)
    p.close()
    c.setFillColor(TEXT_PRIMARY)
    c.drawPath(p, stroke=0, fill=1)

    c.setFillColor(TEXT_SECONDARY)
    c.setFont("Helvetica", 10.5)
    c.drawCentredString(PAGE_W / 2, PAGE_H - 54, "Pay")

    # Fila de filtro: Recibido ▾  |  Período  |  Icono calendario
    filter_y = PAGE_H - 86
    c.setFillColor(TEXT_PRIMARY)
    c.setFont("Helvetica-Bold", 10.5)
    c.drawString(MARGIN_X, filter_y, "Recibido")

    # Triángulo ▾ junto a Recibido
    r_tri_x = MARGIN_X + 51
    r_tri_y = filter_y + 4.5
    rp = c.beginPath()
    rp.moveTo(r_tri_x, r_tri_y)
    rp.lineTo(r_tri_x + 5.5, r_tri_y)
    rp.lineTo(r_tri_x + 2.75, r_tri_y - 3.8)
    rp.close()
    c.setFillColor(TEXT_MUTED)
    c.drawPath(rp, stroke=0, fill=1)

    # Período consultado + icono calendario a la derecha
    cal_x = PAGE_W - MARGIN_X - 18
    cal_y = filter_y - 2
    c.setStrokeColor(TEXT_SECONDARY)
    c.setLineWidth(1.2)
    c.roundRect(cal_x, cal_y, 16, 14, 2, stroke=1, fill=0)
    c.line(cal_x, cal_y + 9.5, cal_x + 16, cal_y + 9.5)
    c.line(cal_x + 4.5, cal_y + 13.5, cal_x + 4.5, cal_y + 16)
    c.line(cal_x + 11.5, cal_y + 13.5, cal_x + 11.5, cal_y + 16)

    c.setFillColor(TEXT_MUTED)
    c.setFont("Helvetica", 8.8)
    c.drawRightString(cal_x - 8, filter_y + 1, periodo_texto)

    # Línea divisora sutil
    div_y = filter_y - 14
    c.setStrokeColor(BORDER_SUBTLE)
    c.setLineWidth(0.8)
    c.line(MARGIN_X, div_y, PAGE_W - MARGIN_X, div_y)

    # Pie de página discreto
    c.setFillColor(TEXT_MUTED)
    c.setFont("Helvetica", 7.8)
    c.drawString(MARGIN_X, 18, "RECONCILIADOR USDT BINANCE · Auditoría Exacta 1,90%")
    c.drawRightString(PAGE_W - MARGIN_X, 18, f"Página {page_num} de {total_pages}")

    return div_y - 22


def generate_binance_style_pdf(
    result: ReconciliationResponse,
    fecha_inicio: str = "",
    fecha_fin: str = "",
) -> bytes:
    """Genera un PDF multipágina con estética fiel a Binance Pay y resumen del período consultado."""
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(PAGE_W, PAGE_H))
    c.setTitle(f"RECONCILIADOR USDT BINANCE - {result.cliente_limpio}")

    txs = result.transacciones
    if fecha_inicio and fecha_fin:
        periodo_texto = f"Período: {fecha_inicio} al {fecha_fin}"
    elif txs:
        f_min = min(t.fecha for t in txs)
        f_max = max(t.fecha for t in txs)
        periodo_texto = f"Período: {f_min} al {f_max}"
    else:
        periodo_texto = f"Fecha: {result.fecha_envio_ddmmaa}"

    row_height = 60.0
    summary_height = 122.0
    max_rows_regular = 10
    max_rows_with_summary = 8

    # Planificar paginación para evitar cortes de filas o del cuadro de resumen
    pages: list[list] = []
    if not txs:
        pages.append([])
    else:
        idx = 0
        while idx < len(txs):
            remaining = len(txs) - idx
            if remaining <= max_rows_with_summary:
                pages.append(txs[idx:])
                break
            elif remaining <= max_rows_regular:
                pages.append(txs[idx:])
                pages.append([])  # Página dedicada para el resumen
                break
            else:
                pages.append(txs[idx : idx + max_rows_regular])
                idx += max_rows_regular

    total_pages = len(pages)

    for page_idx, page_txs in enumerate(pages, start=1):
        cursor_y = _draw_page_background_and_header(
            c=c,
            periodo_texto=periodo_texto,
            page_num=page_idx,
            total_pages=total_pages,
        )

        if not page_txs and not txs:
            c.setFillColor(TEXT_MUTED)
            c.setFont("Helvetica", 11)
            c.drawCentredString(PAGE_W / 2, cursor_y - 40, "Sin recepciones registradas en el período.")
        else:
            for tx in page_txs:
                # Izquierda: Recepción/Envío - {usuario} y Fecha + Hora
                is_sent = getattr(tx, "direccion", "recibido") == "enviado"
                prefix = "Envío" if is_sent else "Recepción"
                label = f"{prefix} - {tx.usuario}"
                if len(label) > 30:
                    label = label[:29] + "…"
                c.setFillColor(TEXT_PRIMARY)
                c.setFont("Helvetica-Bold", 12.5)
                c.drawString(MARGIN_X, cursor_y, label)

                c.setFillColor(TEXT_MUTED)
                c.setFont("Helvetica", 9.5)
                c.drawString(MARGIN_X, cursor_y - 18, f"{tx.fecha} {tx.hora}")

                # Derecha: +{monto} o -{monto} {moneda} y Completado
                amt_clean = format_binance_amount(tx.monto_csv)
                c.setFillColor(HexColor("#F6465D") if is_sent else GREEN_BINANCE)
                c.setFont("Helvetica-Bold", 12.5)
                sign_char = "-" if is_sent else "+"
                c.drawRightString(PAGE_W - MARGIN_X, cursor_y, f"{sign_char}{amt_clean} {tx.moneda}")

                c.setFillColor(TEXT_MUTED)
                c.setFont("Helvetica", 9.5)
                c.drawRightString(PAGE_W - MARGIN_X, cursor_y - 18, tx.estado)

                # Separador sutil entre filas
                sep_y = cursor_y - 34
                c.setStrokeColor(BORDER_SUBTLE)
                c.setLineWidth(0.5)
                c.line(MARGIN_X, sep_y, PAGE_W - MARGIN_X, sep_y)

                cursor_y -= row_height

        # Cuadro de consolidación al cierre de la última página
        if page_idx == total_pages:
            box_y = max(42.0, cursor_y - summary_height + 16)
            c.setFillColor(CARD_BG)
            c.setStrokeColor(BORDER_SUBTLE)
            c.setLineWidth(1)
            c.roundRect(MARGIN_X, box_y, PAGE_W - 2 * MARGIN_X, summary_height - 10, 8, stroke=1, fill=1)

            ty = box_y + summary_height - 30
            c.setFillColor(TEXT_PRIMARY)
            c.setFont("Helvetica-Bold", 10)
            c.drawString(MARGIN_X + 12, ty, f"RESUMEN CONSOLIDADO · CLIENTE: {result.cliente_limpio}")

            c.setFillColor(TEXT_MUTED)
            c.setFont("Helvetica", 8.5)
            c.drawRightString(PAGE_W - MARGIN_X - 12, ty, f"{result.registros_unicos} pagos · {result.duplicados_omitidos} dup.")

            ty -= 19
            c.setFillColor(TEXT_SECONDARY)
            c.setFont("Helvetica", 9.5)
            c.drawString(MARGIN_X + 12, ty, "Total Recibido (Bruto):")
            c.setFillColor(TEXT_PRIMARY)
            c.setFont("Helvetica-Bold", 10)
            c.drawRightString(PAGE_W - MARGIN_X - 12, ty, f"{result.totales.total_recibido_regional} $")

            ty -= 17
            c.setFillColor(TEXT_SECONDARY)
            c.setFont("Helvetica", 9.5)
            c.drawString(MARGIN_X + 12, ty, f"Comisión ({result.totales.tasa_comision_pct}):")
            c.drawRightString(PAGE_W - MARGIN_X - 12, ty, f"-{result.totales.total_comision_regional} $")

            ty -= 17
            c.drawString(MARGIN_X + 12, ty, f"Banesco Panamá: {result.totales.banesco_panama_regional} $   |   Zelle: {result.totales.zelle_regional} $")

            ty -= 20
            c.setFillColor(GREEN_BINANCE)
            c.setFont("Helvetica-Bold", 11)
            c.drawString(MARGIN_X + 12, ty, f"Total Enviado ({result.fecha_envio_ddmmaa}):")
            c.drawRightString(PAGE_W - MARGIN_X - 12, ty, f"{result.totales.total_enviado_regional} $")

        c.showPage()

    c.save()
    return buf.getvalue()
