"""Servicio de extracción multimodal con Google Gemini API para capturas de Binance Pay."""

from __future__ import annotations

import asyncio
import io
import json
import os
from datetime import datetime
from typing import Sequence

from google import genai
from google.genai import types
from PIL import Image, UnidentifiedImageError

from app.schemas import FileAuditSummary, GeminiExtractedItem, RawRecordPayload

DEFAULT_GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
MAX_CONCURRENT_REQUESTS = 4

MIME_BY_FORMAT = {
    "JPEG": "image/jpeg",
    "JPG": "image/jpeg",
    "PNG": "image/png",
    "WEBP": "image/webp",
}


def build_extraction_prompt() -> str:
    """Construye el prompt de auditoría visual estricta para capturas de Binance Pay."""
    current_year = datetime.now().year
    return f"""Eres un auditor financiero experto en comprobantes y listas de historial de recepciones de Binance Pay.
Analiza esta imagen y devuelve EXCLUSIVAMENTE una lista JSON estricta con cada pago RECIBIDO válido visible.

REGLAS ESTRICTAS DE EXTRACCIÓN:
1. Campos obligatorios por cada registro en la lista JSON:
   - "fecha": formato estricto "YYYY-MM-DD". Si la captura de Binance omite el año por ser del año en curso (ej. "11-30"), usa el año {current_year}.
   - "hora": formato 24 horas "HH:MM:SS". Si la captura muestra claramente solo horas y minutos legibles ("HH:MM"), usa "HH:MM:00". SI LA HORA ESTÁ BORROSA, PIXELADA, TACHADA, RECORTADA O DISTORSIONADA, coloca exactamente "N/D" (NUNCA adivines dígitos borrosos).
   - "usuario": nombre de usuario, apodo o identificador del remitente exactamente como aparece en la fila o comprobante.
   - "monto": número flotante positivo (float) del pago recibido. Distingue con precisión separadores de miles y decimales según el idioma de la captura (ej. "+1.250,50 USDT" -> 1250.5 | "+1,250.50 USDT" -> 1250.5). NO sumes montos ni calcules comisiones.
   - "moneda": estrictamente "USDT" o "USDC".
   - "estado": estrictamente "Completado" para recepciones exitosas/completadas ("Completado", "Completed", "Successful", "Exitoso", o recepciones entrantes positivas "+" confirmadas en el historial de Binance Pay).

2. EXCLUSIONES OBLIGATORIAS:
   - IGNORA por completo marcas de agua, logotipos superpuestos, encabezados de la aplicación, reloj/batería de la barra superior del teléfono y pies de página.
   - IGNORA zonas borradas, tachadas con pincel/marcador, censuradas o recortadas de forma incompleta.
   - IGNORA pagos enviados/salientes (montos con signo negativo "-"), transferencias fallidas, canceladas o en proceso/pendientes.
   - Si en la imagen no existe ninguna recepción completada en USDT o USDC, devuelve una lista vacía [].
"""


def validate_and_detect_mime(image_bytes: bytes, filename: str) -> tuple[bytes, str]:
    """Verifica que los bytes correspondan a una imagen válida y detecta su MIME real."""
    if not image_bytes:
        raise ValueError(f"El archivo '{filename}' está vacío.")

    try:
        with Image.open(io.BytesIO(image_bytes)) as img:
            img.verify()
        with Image.open(io.BytesIO(image_bytes)) as img2:
            fmt = (img2.format or "").upper()
            if fmt in MIME_BY_FORMAT:
                return image_bytes, MIME_BY_FORMAT[fmt]
            # Convertir formatos inusuales a PNG en memoria
            out = io.BytesIO()
            img2.convert("RGB").save(out, format="PNG")
            return out.getvalue(), "image/png"
    except UnidentifiedImageError as exc:
        raise ValueError(
            f"El archivo '{filename}' no es una imagen válida (.jpg o .png)."
        ) from exc


def _parse_gemini_json(raw_text: str) -> list[dict]:
    """Parsea de forma segura el texto JSON retornado por Gemini."""
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        cleaned = "\n".join(lines).strip()

    if not cleaned:
        return []

    parsed = json.loads(cleaned)
    if isinstance(parsed, list):
        return parsed
    if isinstance(parsed, dict):
        for key in ("registros", "items", "transacciones", "data", "results"):
            if isinstance(parsed.get(key), list):
                return parsed[key]
    return []


async def extract_single_image(
    client: genai.Client,
    model_name: str,
    filename: str,
    image_bytes: bytes,
    semaphore: asyncio.Semaphore,
) -> tuple[list[RawRecordPayload], FileAuditSummary]:
    """Extrae los registros de una única imagen usando Gemini con esquema JSON estricto."""
    async with semaphore:
        try:
            clean_bytes, mime_type = validate_and_detect_mime(image_bytes, filename)
        except ValueError as err:
            return [], FileAuditSummary(
                archivo=filename,
                extraidos=0,
                estado="error",
                detalle=str(err),
            )

        try:
            response = await client.aio.models.generate_content(
                model=model_name,
                contents=[
                    types.Part.from_bytes(data=clean_bytes, mime_type=mime_type),
                    build_extraction_prompt(),
                ],
                config=types.GenerateContentConfig(
                    temperature=0.0,
                    response_mime_type="application/json",
                    response_schema=list[GeminiExtractedItem],
                ),
            )
            raw_text = response.text or "[]"
            items_data = _parse_gemini_json(raw_text)

            extracted_records: list[RawRecordPayload] = []
            for entry in items_data:
                if not isinstance(entry, dict):
                    continue
                validated = GeminiExtractedItem.model_validate(entry)
                extracted_records.append(
                    RawRecordPayload(
                        fecha=validated.fecha,
                        hora=validated.hora,
                        usuario=validated.usuario,
                        monto=validated.monto,
                        moneda=validated.moneda,
                        estado=validated.estado,
                        id_orden=validated.id_orden,
                        origen=filename,
                    )
                )

            if not extracted_records:
                return [], FileAuditSummary(
                    archivo=filename,
                    extraidos=0,
                    estado="sin_registros",
                    detalle="No se detectaron recepciones completadas de USDT/USDC.",
                )

            return extracted_records, FileAuditSummary(
                archivo=filename,
                extraidos=len(extracted_records),
                estado="ok",
            )
        except Exception as exc:
            err_msg = str(exc)
            if "API_KEY_INVALID" in err_msg or "401" in err_msg or "API key not valid" in err_msg:
                raise PermissionError(
                    "La clave GEMINI_API_KEY proporcionada no es válida. Verifícala e intenta nuevamente."
                ) from exc
            return [], FileAuditSummary(
                archivo=filename,
                extraidos=0,
                estado="error",
                detalle=f"Error al procesar imagen con Gemini: {err_msg[:220]}",
            )


async def extract_batch_images(
    files_payload: Sequence[tuple[str, bytes]],
    api_key: str | None = None,
    model_name: str | None = None,
) -> tuple[list[RawRecordPayload], list[FileAuditSummary]]:
    """Procesa concurrentemente un lote de capturas (.jpg, .png) mediante Gemini API."""
    effective_key = (api_key or os.getenv("GEMINI_API_KEY") or "").strip()
    if not effective_key:
        raise PermissionError(
            "No se encontró GEMINI_API_KEY. Ingresa tu API Key de Gemini en el panel superior o configúrala en el archivo .env."
        )

    effective_model = (model_name or DEFAULT_GEMINI_MODEL).strip() or "gemini-2.5-flash"
    client = genai.Client(api_key=effective_key)
    semaphore = asyncio.Semaphore(MAX_CONCURRENT_REQUESTS)

    tasks = [
        extract_single_image(
            client=client,
            model_name=effective_model,
            filename=fname,
            image_bytes=fbytes,
            semaphore=semaphore,
        )
        for fname, fbytes in files_payload
    ]

    results = await asyncio.gather(*tasks)

    all_records: list[RawRecordPayload] = []
    summaries: list[FileAuditSummary] = []
    for recs, summary in results:
        all_records.extend(recs)
        summaries.append(summary)

    return all_records, summaries


async def verify_gemini_connection(
    api_key: str | None = None,
    model_name: str | None = None,
) -> dict:
    """Verifica en vivo la validez de GEMINI_API_KEY consultando el modelo seleccionado."""
    import time as _time
    from app.schemas import SingleApiStatus

    effective_key = (api_key or os.getenv("GEMINI_API_KEY") or "").strip()
    effective_model = (model_name or DEFAULT_GEMINI_MODEL).strip() or "gemini-2.5-flash"

    if not effective_key:
        return SingleApiStatus(
            configurada=False,
            conectada=False,
            detalle="Sin clave configurada (ingresa GEMINI_API_KEY si deseas procesar capturas con IA).",
        )

    try:
        t0 = _time.perf_counter()
        client = genai.Client(api_key=effective_key)
        model_info = await client.aio.models.get(model=effective_model)
        latency_ms = int((_time.perf_counter() - t0) * 1000)
        resolved_name = getattr(model_info, "name", effective_model)
        return SingleApiStatus(
            configurada=True,
            conectada=True,
            latencia_ms=latency_ms,
            detalle=f"Conectada correctamente a Google Gemini ({resolved_name} · {latency_ms} ms).",
        )
    except Exception as exc:
        return SingleApiStatus(
            configurada=True,
            conectada=False,
            detalle=f"Error de autenticación con Gemini API: {str(exc)[:200]}",
        )
