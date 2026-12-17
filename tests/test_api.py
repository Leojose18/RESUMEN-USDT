"""Pruebas de integración de endpoints FastAPI, verificación de APIs y consultas históricas de Binance."""

import io
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient
from PIL import Image

from app.binance_api import sign_query_params, split_time_windows
from app.main import app
from app.schemas import FileAuditSummary, RawRecordPayload, SingleApiStatus

client = TestClient(app)


def _make_png_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (64, 64), color=(255, 255, 255)).save(buf, format="PNG")
    return buf.getvalue()


def test_index_and_config_new_branding():
    res_home = client.get("/")
    assert res_home.status_code == 200
    assert "RECONCILIADOR USDT BINANCE" in res_home.text

    res_cfg = client.get("/api/config")
    assert res_cfg.status_code == 200
    cfg = res_cfg.json()
    assert cfg["app_name"] == "RECONCILIADOR USDT BINANCE"
    assert cfg["commission_rate"] == "1,90%"


def test_binance_hmac_signing_and_29day_window_splitting():
    signed = sign_query_params({"timestamp": 1700000000000, "recvWindow": 60000}, "secret123")
    assert "timestamp=1700000000000" in signed
    assert "&signature=" in signed

    # Un período de 180 días (6 meses) se divide en 7 sub-ventanas continuas de 29 días sin huecos
    day_ms = 24 * 60 * 60 * 1000
    windows = split_time_windows(0, 180 * day_ms, max_days=29)
    assert len(windows) == 7
    assert windows[0][0] == 0
    assert windows[-1][1] == 180 * day_ms
    for i in range(len(windows) - 1):
        assert windows[i][1] + 1 == windows[i + 1][0]


def test_historical_dates_before_29_11_26():
    """Verifica que rangos anteriores al 29-11-26 (ej. octubre y principios de noviembre) devuelvan registros."""
    res = client.post(
        "/api/binance/demo-sync",
        json={
            "fecha_inicio": "2026-10-15",
            "fecha_fin": "2026-11-20",
            "cliente": "TIENDA HISTORIAL",
            "zelle_monto": "0",
            "fecha_envio": "2026-12-02",
        },
    )
    assert res.status_code == 200
    data = res.json()
    assert data["registros_unicos"] > 30
    fechas = {tx["fecha"] for tx in data["transacciones"]}
    assert "2026-10-15" in fechas
    assert "2026-11-20" in fechas


@patch("app.main.verify_gemini_connection", new_callable=AsyncMock)
@patch("app.main.verify_binance_connection", new_callable=AsyncMock)
def test_verify_apis_endpoint(mock_ver_bin, mock_ver_gem):
    mock_ver_bin.return_value = SingleApiStatus(
        configurada=True,
        conectada=True,
        latencia_ms=85,
        detalle="Conectada correctamente a https://api.binance.com",
    )
    mock_ver_gem.return_value = SingleApiStatus(
        configurada=False,
        conectada=False,
        detalle="Sin clave configurada",
    )
    res = client.post(
        "/api/verify-apis",
        json={"binance_api_key": "k", "binance_api_secret": "s"},
    )
    assert res.status_code == 200
    payload = res.json()
    assert payload["binance"]["conectada"] is True
    assert payload["gemini"]["conectada"] is False


@patch("app.main.fetch_binance_period_transactions", new_callable=AsyncMock)
def test_binance_live_sync_endpoint_mocked(mock_binance):
    mock_binance.return_value = (
        [
            RawRecordPayload(
                fecha="2026-10-10",
                hora="10:30:00",
                usuario="Pagador_Octubre",
                monto="1500.00",
                moneda="USDT",
                estado="Completado",
                origen="API Binance Pay (PAY #1001)",
            ),
            RawRecordPayload(
                fecha="2026-11-05",
                hora="16:45:10",
                usuario="Depósito TRX (ab12cd34)",
                monto="900.00",
                moneda="USDC",
                estado="Completado",
                origen="API Depósito TRX",
            ),
        ],
        [
            FileAuditSummary(archivo="Binance API · Pay & Internas", extraidos=1, estado="ok"),
            FileAuditSummary(archivo="Binance API · Depósitos Red", extraidos=1, estado="ok"),
        ],
    )

    res = client.post(
        "/api/binance/sync",
        json={
            "binance_api_key": "k_test",
            "binance_api_secret": "s_test",
            "fecha_inicio": "2026-10-01",
            "fecha_fin": "2026-11-28",
            "zona_horaria": "America/Caracas",
            "incluir_pay": True,
            "incluir_depositos": True,
            "incluir_p2p": True,
            "cliente": "TIENDA",
            "zelle_monto": "0",
            "fecha_envio": "2026-12-02",
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["registros_unicos"] == 2
    assert body["totales"]["total_recibido_regional"] == "2.400,00"
    assert body["totales"]["total_comision_regional"] == "45,60"
    assert body["totales"]["total_neto_regional"] == "2.354,40"


def test_demo_and_csv_export():
    res_demo = client.post(
        "/api/demo",
        data={
            "cliente": "SUCURSAL NORTE",
            "zelle_monto": "1.000,00",
            "fecha_envio": "2026-12-01",
            "orden_dias_whatsapp": "desc",
        },
    )
    assert res_demo.status_code == 200
    body = res_demo.json()
    assert body["duplicados_omitidos"] == 2
    assert body["registros_unicos"] == 6
    assert body["totales"]["total_recibido_regional"] == "24.380,99"
    assert body["totales"]["total_comision_regional"] == "463,24"
    assert body["totales"]["total_neto_regional"] == "23.917,75"


@patch("app.main.extract_batch_images", new_callable=AsyncMock)
def test_reconcile_batch_upload_mocked_gemini(mock_extract):
    mock_extract.return_value = (
        [
            RawRecordPayload(
                fecha="2026-12-01",
                hora="14:10:00",
                usuario="user_test",
                monto=500.0,
                moneda="USDT",
                estado="Completado",
                origen="img1.png",
            ),
            RawRecordPayload(
                fecha="2026-12-01",
                hora="14:10:00",
                usuario="user_test",
                monto=500.0,
                moneda="USDT",
                estado="Completado",
                origen="img2.jpg",
            ),
        ],
        [
            FileAuditSummary(archivo="img1.png", extraidos=1, estado="ok"),
            FileAuditSummary(archivo="img2.jpg", extraidos=1, estado="ok"),
        ],
    )

    png_bytes = _make_png_bytes()
    res = client.post(
        "/api/reconcile",
        files=[
            ("files", ("img1.png", png_bytes, "image/png")),
            ("files", ("img2.jpg", png_bytes, "image/jpeg")),
        ],
        data={"api_key": "fake-key", "cliente": "TIENDA"},
    )
    assert res.status_code == 200
    payload = res.json()
    assert payload["registros_unicos"] == 1
    assert payload["duplicados_omitidos"] == 1


def test_export_binance_style_pdf():
    """Verifica que /api/export-pdf genere un PDF válido con el formato Binance Pay."""
    records = [
        {"fecha": "2026-12-02", "hora": "16:02:08", "usuario": "aaldamaj", "monto": "32.5", "moneda": "USDT", "estado": "Completado"},
        {"fecha": "2026-12-02", "hora": "15:04:54", "usuario": "aaldamaj", "monto": "146.25", "moneda": "USDT", "estado": "Completado"},
        {"fecha": "2026-12-02", "hora": "13:48:50", "usuario": "User-6e6e5", "monto": "578.5", "moneda": "USDT", "estado": "Completado"},
        {"fecha": "2026-12-02", "hora": "13:12:41", "usuario": "User-49556", "monto": "159.25", "moneda": "USDT", "estado": "Completado"},
        {"fecha": "2026-12-02", "hora": "12:16:21", "usuario": "User-bcda6", "monto": "351", "moneda": "USDT", "estado": "Completado"},
        {"fecha": "2026-12-02", "hora": "10:55:32", "usuario": "User-7444e", "monto": "310", "moneda": "USDT", "estado": "Completado"},
        {"fecha": "2026-12-02", "hora": "10:34:03", "usuario": "User-7444e", "monto": "79.3", "moneda": "USDT", "estado": "Completado"},
        {"fecha": "2026-12-02", "hora": "10:15:00", "usuario": "User-7444e", "monto": "111.8", "moneda": "USDT", "estado": "Completado"},
    ]
    res = client.post(
        "/api/export-pdf",
        json={
            "registros": records,
            "cliente": "TIENDA",
            "zelle_monto": "0",
            "fecha_envio": "2026-12-02",
            "fecha_inicio": "2026-12-02",
            "fecha_fin": "2026-12-02",
        },
    )
    assert res.status_code == 200
    assert res.headers["content-type"] == "application/pdf"
    assert res.content.startswith(b"%PDF-")
    assert len(res.content) > 1500


def test_direction_filter_and_custom_params_api():
    """Verifica direccion_filtro='enviado', comisión editable y Panamá/Zelle en endpoints API."""
    res = client.post(
        "/api/binance/demo-sync",
        json={
            "fecha_inicio": "2026-11-25",
            "fecha_fin": "2026-11-27",
            "direccion_filtro": "enviado",
            "comision_pct": "2,00",
            "panama_monto": "100,00",
            "zelle_monto": "50,00",
            "cliente": "TIENDA",
            "fecha_envio": "2026-12-02",
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["registros_unicos"] > 0
    assert all(tx["direccion"] == "enviado" for tx in body["transacciones"])
    assert all(tx.get("id_orden") for tx in body["transacciones"])
    assert "ID_Orden" in body["csv_contenido"]
    assert body["totales"]["tasa_comision_pct"] == "2,00%"
    assert body["totales"]["banesco_panama_regional"] == "100,00"
    assert body["totales"]["zelle_regional"] == "50,00"
    assert body["totales"]["total_enviado_regional"] == "150,00"

