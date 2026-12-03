"""Pruebas unitarias exhaustivas de reglas de negocio y precisión Decimal."""

from decimal import Decimal

from app.reconciler import (
    calculate_row_amounts,
    format_csv_decimal,
    format_regional,
    parse_decimal_input,
    reconcile_records,
)
from app.schemas import RawRecordPayload


def test_round_half_up_exactness():
    """Verifica que 15.00 * 0.019 = 0.285 redondee a 0.29 (ROUND_HALF_UP, no ROUND_HALF_EVEN)."""
    monto, comision, neto = calculate_row_amounts(Decimal("15.00"))
    assert monto == Decimal("15.00")
    assert comision == Decimal("0.29")
    assert neto == Decimal("14.71")

    # Caso de referencia del requerimiento: 24380.99 * 0.019 = 463.23881 -> 463.24
    monto2, comision2, neto2 = calculate_row_amounts(Decimal("24380.99"))
    assert comision2 == Decimal("463.24")
    assert neto2 == Decimal("23917.75")


def test_regional_and_csv_formatting():
    """Verifica formato regional (24.380,99) y formato CSV (24380.99)."""
    val = Decimal("24380.99")
    assert format_regional(val) == "24.380,99"
    assert format_csv_decimal(val) == "24380.99"

    big = Decimal("1250430.05")
    assert format_regional(big) == "1.250.430,05"
    assert format_csv_decimal(big) == "1250430.05"


def test_strict_deduplication_and_counter():
    """Purga registros repetidos por clave única (fecha, hora, usuario, monto)."""
    records = [
        RawRecordPayload(
            fecha="2026-12-01",
            hora="10:15:30",
            usuario="cliente_alfa",
            monto=100.0,
            moneda="USDT",
            estado="Completado",
        ),
        # Duplicado exacto (monto float 100 vs 100.00 y espacios alrededor del usuario)
        RawRecordPayload(
            fecha="2026-12-01",
            hora="10:15:30",
            usuario=" cliente_alfa ",
            monto="100,00",
            moneda="USDT",
            estado="Completado",
        ),
        # Mismo usuario y monto pero distinta hora -> NO es duplicado
        RawRecordPayload(
            fecha="2026-12-01",
            hora="10:16:00",
            usuario="cliente_alfa",
            monto=100.0,
            moneda="USDC",
            estado="Completado",
        ),
    ]

    result = reconcile_records(records, cliente="TIENDA", fecha_envio="2026-12-01")
    assert result.registros_unicos == 2
    assert result.duplicados_omitidos == 1
    assert result.totales.total_recibido_regional == "200,00"
    assert result.totales.total_comision_regional == "3,80"
    assert result.totales.total_neto_regional == "196,20"


def test_descending_sort_with_blurry_nd_time():
    """Ordena descendente por fecha y hora colocando N/D debajo de horas válidas del mismo día."""
    records = [
        RawRecordPayload(fecha="2026-11-29", hora="22:00:00", usuario="u1", monto=50, moneda="USDT", estado="Completado"),
        RawRecordPayload(fecha="2026-12-01", hora="N/D", usuario="u_borroso", monto=75, moneda="USDT", estado="Completado"),
        RawRecordPayload(fecha="2026-12-01", hora="08:30:00", usuario="u_temprano", monto=100, moneda="USDT", estado="Completado"),
        RawRecordPayload(fecha="2026-12-01", hora="21:45:12", usuario="u_reciente", monto=200, moneda="USDC", estado="Completado"),
    ]

    result = reconcile_records(records, fecha_envio="01-12-26")
    ordered_users = [tx.usuario for tx in result.transacciones]
    assert ordered_users == ["u_reciente", "u_temprano", "u_borroso", "u1"]


def test_whatsapp_template_exact_structure():
    """Valida que la plantilla de WhatsApp cumpla exactamente el formato requerido."""
    records = [
        RawRecordPayload(fecha="2026-11-30", hora="12:00:00", usuario="a", monto=10000.00, moneda="USDT", estado="Completado"),
        RawRecordPayload(fecha="2026-12-01", hora="16:20:00", usuario="b", monto=14380.99, moneda="USDT", estado="Completado"),
    ]

    result = reconcile_records(
        records,
        cliente="TIENDA",
        zelle_monto="0",
        fecha_envio="2026-12-01",
        orden_dias_whatsapp="desc",
    )

    expected = (
        "*Pagos enviados a Binance*\n"
        "_(CLIENTE: TIENDA):_\n"
        "\n"
        "Dia 01-12-26: 14.380,99\n"
        "Dia 30-11-26: 10.000,00\n"
        "\n"
        "*Total Recibido: 24.380,99 $*\n"
        "\n"
        "*Se cambió 1,90%:*\n"
        "• Banesco Panama: 23.917,75 $\n"
        "• Zelle: 0,00 $\n"
        "\n"
        "*Total enviado: 23.917,75 $ (01-12-26)*"
    )
    assert result.whatsapp_texto == expected


def test_parse_decimal_variants():
    """Soporta entradas regionales y anglosajonas sin perder precisión."""
    assert parse_decimal_input("24.380,99") == Decimal("24380.99")
    assert parse_decimal_input("24,380.99") == Decimal("24380.99")
    assert parse_decimal_input("500,5") == Decimal("500.50")
    assert parse_decimal_input(125.1) == Decimal("125.10")


def test_whatsapp_individual_transactions_default():
    """Verifica que por defecto WhatsApp liste cada transacción recibida individualmente (como el ejemplo del cliente)."""
    records = [
        RawRecordPayload(fecha="2026-11-23", hora="16:00:00", usuario="u1", monto=370.00, moneda="USDT", estado="Completado"),
        RawRecordPayload(fecha="2026-11-23", hora="15:30:00", usuario="u2", monto=9.75, moneda="USDT", estado="Completado"),
        RawRecordPayload(fecha="2026-11-22", hora="18:10:00", usuario="u3", monto=515.85, moneda="USDT", estado="Completado"),
        RawRecordPayload(fecha="2026-11-22", hora="11:05:00", usuario="u4", monto=20.00, moneda="USDT", estado="Completado"),
    ]
    result = reconcile_records(
        records,
        cliente="TIENDA",
        zelle_monto="0",
        fecha_envio="2026-11-23",
    )
    assert "Dia 23-11-26: 370,00\nDia 23-11-26: 9,75\nDia 22-11-26: 515,85\nDia 22-11-26: 20,00" in result.whatsapp_texto

    # Y con modo_whatsapp='diario' agrupa por día
    result_daily = reconcile_records(
        records,
        cliente="TIENDA",
        zelle_monto="0",
        fecha_envio="2026-11-23",
        modo_whatsapp="diario",
    )
    assert "Dia 23-11-26: 379,75\nDia 22-11-26: 535,85" in result_daily.whatsapp_texto
