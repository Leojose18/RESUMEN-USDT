"""Aplicación FastAPI principal para RECONCILIADOR USDT BINANCE."""

from __future__ import annotations

import json
import os
from datetime import datetime, timedelta
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles

from app.binance_api import (
    build_demo_binance_api_period,
    fetch_binance_period_transactions,
    verify_binance_connection,
)
from app.extractor import (
    DEFAULT_GEMINI_MODEL,
    extract_batch_images,
    verify_gemini_connection,
)
from app.pdf_generator import generate_binance_style_pdf
from app.reconciler import build_demo_batch, reconcile_records
from app.schemas import (
    ApiVerifyRequest,
    ApiVerifyResponse,
    BinanceSyncRequest,
    DuplicateRecordInfo,
    FileAuditSummary,
    RawRecordPayload,
    RecalculateRequest,
    ReconciliationResponse,
)

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"

ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}

app = FastAPI(
    title="RECONCILIADOR USDT BINANCE",
    description=(
        "Auditoría y consolidación de recepciones USDT/USDC mediante conexión directa a la API de Binance "
        "por período seleccionado y/o carga de capturas con IA (precisión Decimal ROUND_HALF_UP)."
    ),
    version="2.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def allow_private_network_access(request, call_next):
    """Permite que Chrome conecte desde GitHub Pages (HTTPS) hacia 127.0.0.1:8000 (PNA)."""
    if request.method == "OPTIONS" and request.headers.get("access-control-request-private-network") == "true":
        return Response(
            status_code=204,
            headers={
                "Access-Control-Allow-Origin": "*",
                "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
                "Access-Control-Allow-Headers": "*",
                "Access-Control-Allow-Private-Network": "true",
            },
        )
    response = await call_next(request)
    response.headers["Access-Control-Allow-Private-Network"] = "true"
    return response


app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/", include_in_schema=False)
async def serve_index() -> FileResponse:
    """Sirve la interfaz web principal."""
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/config")
async def get_config() -> dict:
    """Retorna configuración inicial del servidor sin exponer claves sensibles."""
    now = datetime.now()
    thirty_days_ago = now - timedelta(days=30)
    env_gemini = (os.getenv("GEMINI_API_KEY") or "").strip()
    env_b_key = (os.getenv("BINANCE_API_KEY") or "").strip()
    env_b_sec = (os.getenv("BINANCE_API_SECRET") or "").strip()

    return {
        "app_name": "RECONCILIADOR USDT BINANCE",
        "has_env_api_key": bool(env_gemini),
        "has_env_binance_keys": bool(env_b_key and env_b_sec),
        "default_model": DEFAULT_GEMINI_MODEL,
        "commission_rate": "1,90%",
        "default_start_iso": thirty_days_ago.strftime("%Y-%m-%d"),
        "today_iso": now.strftime("%Y-%m-%d"),
        "today_ddmmaa": now.strftime("%d-%m-%y"),
    }


@app.post("/api/verify-apis", response_model=ApiVerifyResponse)
async def verify_apis_endpoint(payload: ApiVerifyRequest) -> ApiVerifyResponse:
    """Ejecuta diagnóstico en vivo de conectividad y permisos contra Binance SAPI y Gemini API."""
    binance_status = await verify_binance_connection(
        api_key=payload.binance_api_key,
        api_secret=payload.binance_api_secret,
    )
    gemini_status = await verify_gemini_connection(
        api_key=payload.gemini_api_key,
        model_name=payload.gemini_model,
    )
    return ApiVerifyResponse(binance=binance_status, gemini=gemini_status)


@app.post("/api/binance/sync", response_model=ReconciliationResponse)
async def sync_binance_period_endpoint(payload: BinanceSyncRequest) -> ReconciliationResponse:
    """Conecta a la API oficial de Binance y extrae transacciones recibidas/enviadas en el período."""
    try:
        api_records, api_summaries = await fetch_binance_period_transactions(
            fecha_inicio=payload.fecha_inicio,
            fecha_fin=payload.fecha_fin,
            api_key=payload.binance_api_key,
            api_secret=payload.binance_api_secret,
            zona_horaria=payload.zona_horaria,
            incluir_pay=payload.incluir_pay,
            incluir_depositos=payload.incluir_depositos,
            incluir_p2p=payload.incluir_p2p,
            direccion_filtro=payload.direccion_filtro,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ConnectionError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Error al consultar la API de Binance: {exc}",
        ) from exc

    combined_records = list(payload.registros_existentes) + api_records
    combined_summaries = list(payload.archivos_previos) + api_summaries

    return reconcile_records(
        raw_records=combined_records,
        cliente=payload.cliente,
        zelle_monto=payload.zelle_monto,
        panama_monto=payload.panama_monto,
        comision_pct=payload.comision_pct,
        fecha_envio=payload.fecha_envio,
        orden_dias_whatsapp=payload.orden_dias_whatsapp,
        modo_whatsapp=payload.modo_whatsapp,
        duplicados_previos=payload.duplicados_previos,
        duplicados_detalle_previos=payload.duplicados_detalle_previos,
        archivos_procesados=combined_summaries,
    )


@app.post("/api/binance/demo-sync", response_model=ReconciliationResponse)
async def demo_sync_binance_period_endpoint(payload: BinanceSyncRequest) -> ReconciliationResponse:
    """Simula la consulta por rango de fechas en la API de Binance para cualquier fecha histórica."""
    try:
        demo_records, demo_summaries = build_demo_binance_api_period(
            fecha_inicio=payload.fecha_inicio,
            fecha_fin=payload.fecha_fin,
            direccion_filtro=payload.direccion_filtro,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    combined_records = list(payload.registros_existentes) + demo_records
    combined_summaries = list(payload.archivos_previos) + demo_summaries

    return reconcile_records(
        raw_records=combined_records,
        cliente=payload.cliente,
        zelle_monto=payload.zelle_monto,
        panama_monto=payload.panama_monto,
        comision_pct=payload.comision_pct,
        fecha_envio=payload.fecha_envio,
        orden_dias_whatsapp=payload.orden_dias_whatsapp,
        modo_whatsapp=payload.modo_whatsapp,
        duplicados_previos=payload.duplicados_previos,
        duplicados_detalle_previos=payload.duplicados_detalle_previos,
        archivos_procesados=combined_summaries,
    )


@app.post("/api/reconcile", response_model=ReconciliationResponse)
async def reconcile_uploads(
    files: list[UploadFile] = File(...),
    api_key: str = Form(""),
    model: str = Form(DEFAULT_GEMINI_MODEL),
    cliente: str = Form("TIENDA"),
    zelle_monto: str = Form("0"),
    panama_monto: str = Form(""),
    comision_pct: str = Form("1,90"),
    fecha_envio: str = Form(""),
    orden_dias_whatsapp: Literal["desc", "asc"] = Form("desc"),
    modo_whatsapp: Literal["transacciones", "diario"] = Form("transacciones"),
    registros_existentes_json: str = Form("[]"),
    archivos_previos_json: str = Form("[]"),
    duplicados_previos: int = Form(0),
    duplicados_detalle_previos_json: str = Form("[]"),
) -> ReconciliationResponse:
    """Extrae datos de un lote de imágenes con Gemini API y ejecuta la reconciliación en Python."""
    if not files:
        raise HTTPException(
            status_code=400,
            detail="Debes adjuntar al menos una captura o comprobante (.jpg o .png).",
        )

    files_payload: list[tuple[str, bytes]] = []
    skipped_warnings: list[str] = []

    for upload in files:
        fname = upload.filename or "captura.png"
        ext = Path(fname).suffix.lower()
        if ext and ext not in ALLOWED_EXTENSIONS:
            skipped_warnings.append(
                f"Archivo '{fname}' ignorado: formato no permitido (solo .jpg o .png)."
            )
            continue
        content = await upload.read()
        files_payload.append((fname, content))

    if not files_payload:
        raise HTTPException(
            status_code=400,
            detail="Ninguno de los archivos seleccionados es una imagen válida (.jpg, .png).",
        )

    try:
        existing_records = [
            RawRecordPayload.model_validate(item)
            for item in json.loads(registros_existentes_json or "[]")
        ]
        prev_files = [
            FileAuditSummary.model_validate(item)
            for item in json.loads(archivos_previos_json or "[]")
        ]
        prev_dup_details = [
            DuplicateRecordInfo.model_validate(item)
            for item in json.loads(duplicados_detalle_previos_json or "[]")
        ]
    except Exception as exc:
        raise HTTPException(
            status_code=400,
            detail=f"Datos previos de sesión malformados: {exc}",
        ) from exc

    try:
        extracted_records, batch_summaries = await extract_batch_images(
            files_payload=files_payload,
            api_key=api_key,
            model_name=model,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Fallo en la comunicación con Gemini API: {exc}",
        ) from exc

    combined_records = existing_records + extracted_records
    combined_summaries = prev_files + batch_summaries

    return reconcile_records(
        raw_records=combined_records,
        cliente=cliente,
        zelle_monto=zelle_monto,
        panama_monto=panama_monto,
        comision_pct=comision_pct,
        fecha_envio=fecha_envio,
        orden_dias_whatsapp=orden_dias_whatsapp,
        modo_whatsapp=modo_whatsapp,
        duplicados_previos=duplicados_previos,
        duplicados_detalle_previos=prev_dup_details,
        archivos_procesados=combined_summaries,
        extra_warnings=skipped_warnings,
    )


@app.post("/api/recalculate", response_model=ReconciliationResponse)
async def recalculate_endpoint(payload: RecalculateRequest) -> ReconciliationResponse:
    """Recalcula totales, comisión editable, formato WhatsApp y CSV usando solo Python Decimal."""
    return reconcile_records(
        raw_records=payload.registros,
        cliente=payload.cliente,
        zelle_monto=payload.zelle_monto,
        panama_monto=payload.panama_monto,
        comision_pct=payload.comision_pct,
        fecha_envio=payload.fecha_envio,
        orden_dias_whatsapp=payload.orden_dias_whatsapp,
        modo_whatsapp=payload.modo_whatsapp,
        duplicados_previos=payload.duplicados_previos,
        duplicados_detalle_previos=payload.duplicados_detalle_previos,
        archivos_procesados=payload.archivos_procesados,
    )


@app.post("/api/demo", response_model=ReconciliationResponse)
async def load_demo_endpoint(
    cliente: str = Form("TIENDA"),
    zelle_monto: str = Form("0"),
    panama_monto: str = Form(""),
    comision_pct: str = Form("1,90"),
    fecha_envio: str = Form(""),
    orden_dias_whatsapp: Literal["desc", "asc"] = Form("desc"),
    modo_whatsapp: Literal["transacciones", "diario"] = Form("transacciones"),
) -> ReconciliationResponse:
    """Carga un lote demostrativo realista para validar todas las reglas de negocio."""
    demo_records, demo_files = build_demo_batch()
    return reconcile_records(
        raw_records=demo_records,
        cliente=cliente,
        zelle_monto=zelle_monto,
        panama_monto=panama_monto,
        comision_pct=comision_pct,
        fecha_envio=fecha_envio,
        orden_dias_whatsapp=orden_dias_whatsapp,
        modo_whatsapp=modo_whatsapp,
        archivos_procesados=demo_files,
    )


@app.post("/api/export-csv")
async def export_csv_endpoint(payload: RecalculateRequest) -> Response:
    """Genera y descarga el archivo CSV con punto decimal sin separador de miles."""
    result = reconcile_records(
        raw_records=payload.registros,
        cliente=payload.cliente,
        zelle_monto=payload.zelle_monto,
        panama_monto=payload.panama_monto,
        comision_pct=payload.comision_pct,
        fecha_envio=payload.fecha_envio,
        orden_dias_whatsapp=payload.orden_dias_whatsapp,
        modo_whatsapp=payload.modo_whatsapp,
    )
    safe_client = "".join(
        ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in result.cliente_limpio
    ).strip("_") or "TIENDA"
    stamp = datetime.now().strftime("%Y%m%d_%H%M")
    filename = f"reconciliador_usdt_binance_{safe_client}_{stamp}.csv"

    csv_bytes = ("\ufeff" + result.csv_contenido).encode("utf-8")
    return Response(
        content=csv_bytes,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
        },
    )


@app.post("/api/export-pdf")
async def export_pdf_endpoint(payload: RecalculateRequest) -> Response:
    """Genera y descarga el reporte PDF con formato visual idéntico al historial de Binance Pay."""
    result = reconcile_records(
        raw_records=payload.registros,
        cliente=payload.cliente,
        zelle_monto=payload.zelle_monto,
        panama_monto=payload.panama_monto,
        comision_pct=payload.comision_pct,
        fecha_envio=payload.fecha_envio,
        orden_dias_whatsapp=payload.orden_dias_whatsapp,
        modo_whatsapp=payload.modo_whatsapp,
        duplicados_previos=payload.duplicados_previos,
    )
    pdf_bytes = generate_binance_style_pdf(
        result=result,
        fecha_inicio=payload.fecha_inicio,
        fecha_fin=payload.fecha_fin,
    )
    safe_client = "".join(
        ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in result.cliente_limpio
    ).strip("_") or "TIENDA"
    stamp = datetime.now().strftime("%Y%m%d_%H%M")
    filename = f"Binance_Pay_Recibido_{safe_client}_{stamp}.pdf"

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
        },
    )
