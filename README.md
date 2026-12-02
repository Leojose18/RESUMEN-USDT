# RECONCILIADOR USDT BINANCE

Aplicación web completa en **Python (FastAPI) + HTML5/CSS/JS** para auditar, desduplicar y consolidar recepciones de **USDT y USDC** combinando **conexión directa a la API oficial de Binance por período seleccionado** y **carga de lotes de capturas/facturas con IA**, ejecutando todos los cálculos con precisión matemática exacta (`decimal.Decimal` + `ROUND_HALF_UP`).

## Fuentes de Extracción Soportadas

1. **Conexión Directa a la API de Binance (por Rango de Fechas):**
   - Autenticación oficial firmada con `HMAC-SHA256` usando `BINANCE_API_KEY` y `BINANCE_API_SECRET` (requiere únicamente permiso seguro de **Solo Lectura / Enable Reading**).
   - Extrae automáticamente todas las transacciones entrantes del período seleccionado (`Fecha Desde` -> `Fecha Hasta`) con división automática en ventanas `< 90 días` y paginación completa:
     - **Binance Pay y Transferencias Internas:** `GET /sapi/v1/pay/transactions` (ingresos `amount > 0` en `USDT` / `USDC`).
     - **Depósitos en Red Blockchain (`TRC20`, `BEP20`, `ERC20`, etc.):** `GET /sapi/v1/capital/deposit/hisrec` (`status = 1` acreditados en `USDT` / `USDC`).
2. **Carga de Lotes de Capturas / Facturas (`.jpg`, `.png` con Gemini API):**
   - Drag & Drop simultáneo con esquema JSON estricto (`fecha`, `hora` o `"N/D"` si es ilegible, `usuario`, `monto`, `moneda`, `estado`).
3. **Acumulación y Desduplicación Cruzada:**
   - Permite combinar extracciones de API + capturas adjuntas en una misma auditoría, purgando cualquier registro repetido mediante la clave única `(fecha, hora, usuario, monto)`.

## Reglas Matemáticas y Formatos

- **Precisión exacta (0% sumas con IA):** `decimal.Decimal` con `ROUND_HALF_UP` a 2 decimales y comisión fija constante del `1,90%` (`0.019`).
- **Ordenamiento:** Descendente por `fecha` y `hora` (más reciente arriba).
- **Formato Regional (Interfaz y WhatsApp):** Punto (`.`) para miles y coma (`,`) para decimales (`24.380,99`).
- **Formato CSV (Excel y Google Sheets):** Punto (`.`) para decimales sin separador de miles (`24380.99`).

## Ejecución Rápida

### En Windows (un clic)
Ejecuta `iniciar_windows.bat` (crea el entorno virtual, instala dependencias y abre el navegador automáticamente).

### En Linux / macOS / Terminal
```bash
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

## Pruebas Automatizadas

```bash
pytest -v
```
