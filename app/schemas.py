"""Esquemas Pydantic para validación estricta de extracción IA, Binance API, diagnóstico y respuestas."""

from __future__ import annotations

from typing import Literal, Optional
from pydantic import BaseModel, Field


class GeminiExtractedItem(BaseModel):
    """Esquema JSON estricto que Gemini debe retornar por cada recepción de Binance Pay."""

    fecha: str = Field(
        ...,
        description="Fecha de la transacción en formato estricto YYYY-MM-DD.",
    )
    hora: str = Field(
        ...,
        description='Hora en formato 24h HH:MM:SS, o exactamente "N/D" si está borrosa, distorsionada o ilegible.',
    )
    usuario: str = Field(
        ...,
        description="Nombre de usuario, alias o identificador del remitente del pago.",
    )
    monto: float = Field(
        ...,
        description="Monto numérico positivo recibido en la transacción.",
    )
    moneda: Literal["USDT", "USDC"] = Field(
        ...,
        description="Moneda de la recepción: estrictamente USDT o USDC.",
    )
    estado: str = Field(
        ...,
        description='Estado de la recepción, normalizado a "Completado" para pagos recibidos exitosos.',
    )
    id_orden: Optional[str] = Field(
        default=None,
        description="ID de orden o transacción de Binance si es visible en la imagen.",
    )


class RawRecordPayload(BaseModel):
    """Registro recibido desde Binance API, extracción IA o tabla editable para recálculo en Python."""

    fecha: str
    hora: str
    usuario: str
    monto: float | str
    moneda: str = "USDT"
    estado: str = "Completado"
    direccion: Literal["recibido", "enviado"] = "recibido"
    id_orden: Optional[str] = None
    origen: Optional[str] = None


class FileAuditSummary(BaseModel):
    """Resumen de auditoría por archivo o canal de API procesado."""

    archivo: str
    extraidos: int
    estado: Literal["ok", "sin_registros", "error"] = "ok"
    detalle: Optional[str] = None


class DuplicateRecordInfo(BaseModel):
    """Detalle de un registro duplicado detectado y omitido."""

    fecha: str
    hora: str
    usuario: str
    monto_regional: str
    monto_csv: str
    moneda: str
    origen: Optional[str] = None


class AuditedTransaction(BaseModel):
    """Transacción única auditada con cálculos exactos en Decimal (ROUND_HALF_UP)."""

    id: str
    id_orden: Optional[str] = None
    fecha: str
    fecha_ddmmaa: str
    hora: str
    usuario: str
    moneda: str
    estado: str
    direccion: Literal["recibido", "enviado"] = "recibido"
    origen: Optional[str] = None
    monto_csv: str
    comision_csv: str
    neto_csv: str
    monto_regional: str
    comision_regional: str
    neto_regional: str


class DailySummaryItem(BaseModel):
    """Consolidado diario para la vista de reporte y el formato WhatsApp."""

    fecha: str
    fecha_ddmmaa: str
    cantidad_pagos: int
    bruto_csv: str
    comision_csv: str
    neto_csv: str
    bruto_regional: str
    comision_regional: str
    neto_regional: str


class GlobalTotals(BaseModel):
    """Totales globales calculados exclusivamente con decimal.Decimal y ROUND_HALF_UP."""

    tasa_comision_pct: str = "1,90%"
    total_recibido_csv: str
    total_comision_csv: str
    total_neto_csv: str
    banesco_panama_csv: str
    zelle_csv: str
    total_enviado_csv: str
    total_recibido_regional: str
    total_comision_regional: str
    total_neto_regional: str
    banesco_panama_regional: str
    zelle_regional: str
    total_enviado_regional: str
    suma_comision_filas_regional: str
    suma_neto_filas_regional: str


class ApiVerifyRequest(BaseModel):
    """Solicitud de verificación en vivo de conectividad y permisos de Binance API y Gemini API."""

    binance_api_key: str = ""
    binance_api_secret: str = ""
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"


class SingleApiStatus(BaseModel):
    """Resultado de diagnóstico de una API individual."""

    configurada: bool
    conectada: bool
    latencia_ms: Optional[int] = None
    detalle: str


class ApiVerifyResponse(BaseModel):
    """Respuesta consolidada del diagnóstico real de APIs."""

    binance: SingleApiStatus
    gemini: SingleApiStatus


class BinanceSyncRequest(BaseModel):
    """Solicitud para extraer transacciones directamente desde la API oficial de Binance por período."""

    binance_api_key: str = ""
    binance_api_secret: str = ""
    fecha_inicio: str
    fecha_fin: str
    zona_horaria: str = "America/Caracas"
    direccion_filtro: Literal["recibido", "enviado", "ambos"] = "recibido"
    incluir_pay: bool = True
    incluir_depositos: bool = True
    incluir_p2p: bool = True
    cliente: str = "TIENDA"
    comision_pct: str = "1,90"
    panama_monto: str = ""
    zelle_monto: str = "0"
    fecha_envio: str = ""
    orden_dias_whatsapp: Literal["desc", "asc"] = "desc"
    modo_whatsapp: Literal["transacciones", "diario"] = "transacciones"
    registros_existentes: list[RawRecordPayload] = Field(default_factory=list)
    archivos_previos: list[FileAuditSummary] = Field(default_factory=list)
    duplicados_previos: int = 0
    duplicados_detalle_previos: list[DuplicateRecordInfo] = Field(default_factory=list)


class RecalculateRequest(BaseModel):
    """Solicitud de recálculo matemático puro en Python sin invocar IA ni APIs externas."""

    registros: list[RawRecordPayload] = Field(default_factory=list)
    cliente: str = "TIENDA"
    comision_pct: str = "1,90"
    panama_monto: str = ""
    zelle_monto: str = "0"
    fecha_envio: str = ""
    fecha_inicio: str = ""
    fecha_fin: str = ""
    orden_dias_whatsapp: Literal["desc", "asc"] = "desc"
    modo_whatsapp: Literal["transacciones", "diario"] = "transacciones"
    duplicados_previos: int = 0
    duplicados_detalle_previos: list[DuplicateRecordInfo] = Field(default_factory=list)
    archivos_procesados: list[FileAuditSummary] = Field(default_factory=list)


class ReconciliationResponse(BaseModel):
    """Respuesta integral del motor de reconciliación."""

    cliente_limpio: str
    fecha_envio_ddmmaa: str
    orden_dias_whatsapp: Literal["desc", "asc"]
    modo_whatsapp: Literal["transacciones", "diario"] = "transacciones"
    total_registros_entrada: int
    registros_unicos: int
    duplicados_omitidos: int
    no_completados_omitidos: int
    duplicados_detalle: list[DuplicateRecordInfo]
    transacciones: list[AuditedTransaction]
    resumen_diario: list[DailySummaryItem]
    totales: GlobalTotals
    whatsapp_texto: str
    csv_contenido: str
    archivos_procesados: list[FileAuditSummary]
    advertencias: list[str] = Field(default_factory=list)
