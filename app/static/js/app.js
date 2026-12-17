/* ==========================================================================
   RECONCILIADOR USDT BINANCE
   Lógica de Interfaz · API de Binance por Período + Capturas IA
   100% Cálculo Python Decimal (ROUND_HALF_UP) en Backend
   ========================================================================== */

(() => {
  'use strict';

  const STORAGE_GEMINI_KEY = 'reconciliador_gemini_api_key';
  const STORAGE_GEMINI_MODEL = 'reconciliador_gemini_model';
  const STORAGE_BINANCE_KEY = 'reconciliador_binance_api_key';
  const STORAGE_BINANCE_SECRET = 'reconciliador_binance_api_secret';

  const state = {
    hasEnvGeminiKey: false,
    hasEnvBinanceKeys: false,
    sourceMode: 'binance', // 'binance' | 'captures'
    queuedFiles: [],
    hasData: false,
    activeTab: 'whatsapp',
    lastResponse: null,
    excludedRecords: [],
    filterQuery: '',
    recalcTimer: null,
  };

  // Referencias al DOM
  const el = {
    btnToggleApi: document.getElementById('btn-toggle-api'),
    apiStatusDot: document.getElementById('api-status-dot'),
    apiStatusText: document.getElementById('api-status-text'),
    apiDrawer: document.getElementById('api-config-drawer'),
    inputBinanceKey: document.getElementById('input-binance-key'),
    inputBinanceSecret: document.getElementById('input-binance-secret'),
    binanceEnvHint: document.getElementById('binance-env-hint'),
    inputApiKey: document.getElementById('input-api-key'),
    selectModel: document.getElementById('select-gemini-model'),
    btnSaveApiKey: document.getElementById('btn-save-api-key'),
    apiEnvHint: document.getElementById('api-env-hint'),
    apiVerifyResults: document.getElementById('api-verify-results'),

    btnLoadDemo: document.getElementById('btn-load-demo'),
    btnEmptyDemo: document.getElementById('btn-empty-demo'),
    btnResetSession: document.getElementById('btn-reset-session'),

    sourceModeBadge: document.getElementById('source-mode-badge'),
    btnModeBinance: document.getElementById('btn-mode-binance'),
    btnModeCaptures: document.getElementById('btn-mode-captures'),
    sourcePaneBinance: document.getElementById('source-pane-binance'),
    sourcePaneCaptures: document.getElementById('source-pane-captures'),

    presetButtons: Array.from(document.querySelectorAll('[data-preset]')),
    inputPeriodStart: document.getElementById('input-period-start'),
    inputPeriodEnd: document.getElementById('input-period-end'),
    selectTimezone: document.getElementById('select-timezone'),
    selectDireccionFiltro: document.getElementById('select-direccion-filtro'),
    checkBinancePay: document.getElementById('check-binance-pay'),
    checkBinanceDeposits: document.getElementById('check-binance-deposits'),
    checkBinanceP2p: document.getElementById('check-binance-p2p'),
    btnSyncBinance: document.getElementById('btn-sync-binance'),
    syncBinanceSpinner: document.getElementById('sync-binance-spinner'),
    syncBinanceLabel: document.getElementById('sync-binance-label'),
    btnDemoBinancePeriod: document.getElementById('btn-demo-binance-period'),

    dropzone: document.getElementById('dropzone-area'),
    inputFileBatch: document.getElementById('input-file-batch'),
    queueBadge: document.getElementById('queue-badge'),
    queueContainer: document.getElementById('queue-container'),
    queueSummaryLabel: document.getElementById('queue-summary-label'),
    fileQueueList: document.getElementById('file-queue-list'),
    btnClearQueue: document.getElementById('btn-clear-queue'),
    checkAppendBatch: document.getElementById('check-append-batch'),
    btnProcessBatch: document.getElementById('btn-process-batch'),
    processSpinner: document.getElementById('process-btn-spinner'),
    processLabel: document.getElementById('process-btn-label'),

    badgeComisionRate: document.getElementById('badge-comision-rate'),
    inputCliente: document.getElementById('input-cliente'),
    inputComisionPct: document.getElementById('input-comision-pct'),
    inputPanama: document.getElementById('input-panama'),
    inputZelle: document.getElementById('input-zelle'),
    inputFechaEnvio: document.getElementById('input-fecha-envio'),
    selectOrdenDias: document.getElementById('select-orden-dias'),
    selectModoWhatsapp: document.getElementById('select-modo-whatsapp'),

    alertBanner: document.getElementById('alert-banner'),
    alertContent: document.getElementById('alert-banner-content'),
    btnCloseAlert: document.getElementById('btn-close-alert'),

    kpiTotalRecibido: document.getElementById('kpi-total-recibido'),
    kpiSubRecibido: document.getElementById('kpi-sub-recibido'),
    kpiLabelComision: document.getElementById('kpi-label-comision'),
    kpiTotalComision: document.getElementById('kpi-total-comision'),
    kpiTotalNeto: document.getElementById('kpi-total-neto'),
    kpiSubNeto: document.getElementById('kpi-sub-neto'),
    kpiTileDuplicados: document.getElementById('kpi-tile-duplicados'),
    kpiDuplicados: document.getElementById('kpi-duplicados'),
    kpiSubDuplicados: document.getElementById('kpi-sub-duplicados'),

    tabButtons: Array.from(document.querySelectorAll('.tab-btn')),
    emptyWorkspace: document.getElementById('empty-workspace-state'),
    paneWhatsapp: document.getElementById('tab-pane-whatsapp'),
    paneAuditoria: document.getElementById('tab-pane-auditoria'),
    paneCsv: document.getElementById('tab-pane-csv'),
    pillTxCount: document.getElementById('pill-tx-count'),
    btnExportPdfTop: document.getElementById('btn-export-pdf-top'),
    btnExportCsvTop: document.getElementById('btn-export-csv-top'),

    textareaWhatsapp: document.getElementById('textarea-whatsapp'),
    btnCopyWhatsapp: document.getElementById('btn-copy-whatsapp'),
    copyWhatsappLabel: document.getElementById('copy-whatsapp-label'),
    waRenderedPreview: document.getElementById('wa-rendered-preview'),
    waPreviewDate: document.getElementById('wa-preview-date'),
    miniRecibido: document.getElementById('mini-recibido'),
    miniLabelComision: document.getElementById('mini-label-comision'),
    miniComision: document.getElementById('mini-comision'),
    miniBanesco: document.getElementById('mini-banesco'),
    miniZelle: document.getElementById('mini-zelle'),
    miniEnviado: document.getElementById('mini-enviado'),

    daysCountLabel: document.getElementById('days-count-label'),
    thDailyComision: document.getElementById('th-daily-comision'),
    tbodyDaily: document.getElementById('tbody-daily-summary'),
    inputFilterTable: document.getElementById('input-filter-table'),
    btnToggleManualRow: document.getElementById('btn-toggle-manual-row'),
    formManualRow: document.getElementById('form-manual-row'),
    manualFecha: document.getElementById('manual-fecha'),
    manualHora: document.getElementById('manual-hora'),
    manualUsuario: document.getElementById('manual-usuario'),
    manualMonto: document.getElementById('manual-monto'),
    manualMoneda: document.getElementById('manual-moneda'),
    thTxComision: document.getElementById('th-tx-comision'),
    tbodyTransactions: document.getElementById('tbody-transactions'),
    tfootTransactions: document.getElementById('tfoot-transactions'),
    excludedSection: document.getElementById('excluded-audit-section'),
    tbodyExcluded: document.getElementById('tbody-excluded'),
    btnRestoreAllExcluded: document.getElementById('btn-restore-all-excluded'),
    duplicatesSection: document.getElementById('duplicates-audit-section'),
    tbodyDuplicates: document.getElementById('tbody-duplicates'),

    preCsvPreview: document.getElementById('pre-csv-preview'),
    btnCopyCsv: document.getElementById('btn-copy-csv'),
    btnDownloadCsvPane: document.getElementById('btn-download-csv-pane'),
    tbodyFilesLog: document.getElementById('tbody-files-log'),
  };

  function escapeHtml(str) {
    return String(str ?? '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function formatBytes(bytes) {
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
    return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
  }

  function formatIsoDate(dt) {
    const y = dt.getFullYear();
    const m = String(dt.getMonth() + 1).padStart(2, '0');
    const d = String(dt.getDate()).padStart(2, '0');
    return `${y}-${m}-${d}`;
  }

  function applyPeriodPreset(preset) {
    const now = new Date();
    const endIso = formatIsoDate(now);
    let startDt = new Date(now);

    if (preset === 'today') {
      startDt = new Date(now);
    } else if (preset === '7d') {
      startDt.setDate(now.getDate() - 7);
    } else if (preset === '15d') {
      startDt.setDate(now.getDate() - 15);
    } else if (preset === '30d') {
      startDt.setDate(now.getDate() - 30);
    } else if (preset === '90d') {
      startDt.setDate(now.getDate() - 90);
    } else if (preset === 'month') {
      startDt = new Date(now.getFullYear(), now.getMonth(), 1);
    }

    el.inputPeriodStart.value = formatIsoDate(startDt);
    el.inputPeriodEnd.value = endIso;
  }

  function renderWhatsAppFormattedHtml(rawText) {
    const safe = escapeHtml(rawText);
    return safe
      .replace(/\*([^*\n]+)\*/g, '<strong>$1</strong>')
      .replace(/_([^_\n]+)_/g, '<em>$1</em>');
  }

  function showAlert(message, isError = false) {
    el.alertContent.innerHTML = escapeHtml(message).replace(/\n/g, '<br>');
    el.alertBanner.classList.toggle('error', Boolean(isError));
    el.alertBanner.hidden = false;
  }

  function hideAlert() {
    el.alertBanner.hidden = true;
  }

  function getStoredCreds() {
    return {
      geminiKey: (sessionStorage.getItem(STORAGE_GEMINI_KEY) || '').trim(),
      binanceKey: (sessionStorage.getItem(STORAGE_BINANCE_KEY) || '').trim(),
      binanceSecret: (sessionStorage.getItem(STORAGE_BINANCE_SECRET) || '').trim(),
    };
  }

  function updateApiBadge(verifiedData = null) {
    if (verifiedData) {
      const bOk = verifiedData.binance?.conectada;
      const gOk = verifiedData.gemini?.conectada;
      el.apiStatusDot.classList.toggle('ready', Boolean(bOk || gOk));
      if (bOk && gOk) {
        el.apiStatusText.textContent = 'Binance + Gemini Conectadas ✓';
      } else if (bOk) {
        el.apiStatusText.textContent = 'Binance Conectada ✓';
      } else if (gOk) {
        el.apiStatusText.textContent = 'Gemini Conectada ✓ (Binance desconectada)';
      } else {
        el.apiStatusText.textContent = 'Error de Conexión API (Revisar)';
      }
      return;
    }

    const creds = getStoredCreds();
    const hasAny = Boolean((creds.binanceKey && creds.binanceSecret) || state.hasEnvBinanceKeys || creds.geminiKey || state.hasEnvGeminiKey);
    el.apiStatusDot.classList.remove('ready');
    el.apiStatusText.textContent = hasAny
      ? 'Verificar Conexión de APIs'
      : 'Configurar APIs (Binance / Gemini)';
  }

  async function verifyApisLive() {
    const creds = getStoredCreds();
    el.btnSaveApiKey.disabled = true;
    el.btnSaveApiKey.textContent = 'Verificando...';
    el.apiVerifyResults.hidden = false;
    el.apiVerifyResults.innerHTML = '<span class="field-hint">Probando conexión real contra Binance SAPI y Google Gemini...</span>';

    try {
      const res = await fetch('/api/verify-apis', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          binance_api_key: el.inputBinanceKey.value.trim() || creds.binanceKey,
          binance_api_secret: el.inputBinanceSecret.value.trim() || creds.binanceSecret,
          gemini_api_key: el.inputApiKey.value.trim() || creds.geminiKey,
          gemini_model: el.selectModel.value || 'gemini-2.5-flash',
        }),
      });
      const diag = await res.json();
      updateApiBadge(diag);

      const renderRow = (title, item) => {
        const badge = item.conectada
          ? '<span class="badge badge-ok">CONECTADA</span>'
          : '<span class="badge badge-nd">NO CONECTADA</span>';
        return `<div style="display:flex;align-items:center;gap:0.6rem;padding:0.35rem 0;font-size:0.8rem;">
          ${badge} <strong>${escapeHtml(title)}:</strong> <span>${escapeHtml(item.detalle)}</span>
        </div>`;
      };

      el.apiVerifyResults.innerHTML = `
        <div style="padding:0.65rem 0.9rem;border:1px solid var(--border-subtle);border-radius:var(--radius-sm);background:var(--bg-surface);">
          ${renderRow('Binance API', diag.binance)}
          ${renderRow('Gemini IA', diag.gemini)}
        </div>
      `;
    } catch (err) {
      el.apiVerifyResults.innerHTML = `<span class="field-hint" style="color:var(--danger-ink);">No se pudo contactar al backend para verificar APIs: ${escapeHtml(err.message)}</span>`;
    } finally {
      el.btnSaveApiKey.disabled = false;
      el.btnSaveApiKey.textContent = 'Guardar y Verificar';
    }
  }

  function switchSourceMode(mode) {
    state.sourceMode = mode;
    const isBinance = mode === 'binance';
    el.btnModeBinance.classList.toggle('active', isBinance);
    el.btnModeCaptures.classList.toggle('active', !isBinance);
    el.sourcePaneBinance.hidden = !isBinance;
    el.sourcePaneCaptures.hidden = isBinance;
    el.sourceModeBadge.textContent = isBinance ? 'API Binance' : 'Capturas IA';
  }

  async function initConfig() {
    const creds = getStoredCreds();
    const savedModel = sessionStorage.getItem(STORAGE_GEMINI_MODEL);
    if (creds.geminiKey) el.inputApiKey.value = creds.geminiKey;
    if (creds.binanceKey) el.inputBinanceKey.value = creds.binanceKey;
    if (creds.binanceSecret) el.inputBinanceSecret.value = creds.binanceSecret;
    if (savedModel) el.selectModel.value = savedModel;

    applyPeriodPreset('30d');

    try {
      const res = await fetch('/api/config');
      if (res.ok) {
        const cfg = await res.json();
        state.hasEnvGeminiKey = Boolean(cfg.has_env_api_key);
        state.hasEnvBinanceKeys = Boolean(cfg.has_env_binance_keys);

        if (!savedModel && cfg.default_model) {
          el.selectModel.value = cfg.default_model;
        }
        if (cfg.today_iso) {
          el.inputFechaEnvio.value = cfg.today_iso;
          el.manualFecha.value = cfg.today_iso;
          el.inputPeriodEnd.value = cfg.today_iso;
        }
        if (cfg.default_start_iso) {
          el.inputPeriodStart.value = cfg.default_start_iso;
        }
        if (state.hasEnvBinanceKeys) {
          el.binanceEnvHint.textContent = 'BINANCE_API_KEY y SECRET detectadas en .env del servidor.';
        }
        if (state.hasEnvGeminiKey) {
          el.apiEnvHint.textContent = 'GEMINI_API_KEY detectada en .env del servidor.';
        }
      }
    } catch (_) {
      const todayIso = new Date().toISOString().slice(0, 10);
      el.inputFechaEnvio.value = todayIso;
      el.manualFecha.value = todayIso;
    }
    updateApiBadge();
    if (state.hasEnvBinanceKeys || state.hasEnvGeminiKey || (creds.binanceKey && creds.binanceSecret) || creds.geminiKey) {
      verifyApisLive();
    }
  }

  /* ==========================================================================
     Conexión con API de Binance por Período
     ========================================================================== */

  function setBinanceSyncBusy(busy) {
    el.btnSyncBinance.disabled = busy;
    el.syncBinanceSpinner.hidden = !busy;
    el.syncBinanceLabel.textContent = busy
      ? 'Consultando API de Binance...'
      : 'Extraer Período Real desde Binance API';
  }

  function buildBinanceRequestPayload() {
    const creds = getStoredCreds();
    const append = el.checkAppendBatch.checked && state.lastResponse;
    return {
      binance_api_key: (el.inputBinanceKey.value || creds.binanceKey).trim(),
      binance_api_secret: (el.inputBinanceSecret.value || creds.binanceSecret).trim(),
      fecha_inicio: el.inputPeriodStart.value,
      fecha_fin: el.inputPeriodEnd.value,
      zona_horaria: el.selectTimezone.value || 'America/Caracas',
      incluir_pay: Boolean(el.checkBinancePay.checked),
      incluir_depositos: Boolean(el.checkBinanceDeposits.checked),
      incluir_p2p: Boolean(el.checkBinanceP2p ? el.checkBinanceP2p.checked : true),
      direccion_filtro: (el.selectDireccionFiltro && el.selectDireccionFiltro.value) || 'recibido',
      cliente: el.inputCliente.value || 'TIENDA',
      zelle_monto: el.inputZelle.value || '0',
      panama_monto: (el.inputPanama && el.inputPanama.value.trim()) || '',
      comision_pct: (el.inputComisionPct && el.inputComisionPct.value.trim()) || '1,90',
      fecha_envio: el.inputFechaEnvio.value || '',
      orden_dias_whatsapp: el.selectOrdenDias.value || 'desc',
      modo_whatsapp: (el.selectModoWhatsapp && el.selectModoWhatsapp.value) || 'transacciones',
      registros_existentes: append ? extractRawRecordsFromResponse(state.lastResponse) : [],
      archivos_previos: append ? state.lastResponse.archivos_procesados || [] : [],
      duplicados_previos: append ? state.lastResponse.duplicados_omitidos || 0 : 0,
      duplicados_detalle_previos: append ? state.lastResponse.duplicados_detalle || [] : [],
    };
  }

  async function syncFromBinanceApi() {
    const reqBody = buildBinanceRequestPayload();
    if (!reqBody.fecha_inicio || !reqBody.fecha_fin) {
      showAlert('Selecciona la Fecha Desde y Fecha Hasta del período a consultar.', true);
      return;
    }

    if ((!reqBody.binance_api_key || !reqBody.binance_api_secret) && !state.hasEnvBinanceKeys) {
      el.apiDrawer.hidden = false;
      el.inputBinanceKey.focus();
      showAlert(
        'Configura tu BINANCE_API_KEY y BINANCE_API_SECRET arriba para extraer en vivo de tu cuenta Binance, o pulsa "Probar Extracción de Período (Demo)".',
        true
      );
      return;
    }

    hideAlert();
    setBinanceSyncBusy(true);
    try {
      const res = await fetch('/api/binance/sync', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(reqBody),
      });
      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.detail || 'Error al sincronizar con la API de Binance.');
      }
      renderReconciliationResult(data);
    } catch (err) {
      showAlert(err.message || 'Fallo al conectar con la API de Binance.', true);
    } finally {
      setBinanceSyncBusy(false);
    }
  }

  async function syncDemoBinancePeriod() {
    hideAlert();
    const reqBody = buildBinanceRequestPayload();
    try {
      const res = await fetch('/api/binance/demo-sync', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(reqBody),
      });
      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.detail || 'No se pudo ejecutar la simulación de período.');
      }
      renderReconciliationResult(data);
    } catch (err) {
      showAlert(err.message, true);
    }
  }

  /* ==========================================================================
     Gestión de Cola de Archivos (Drag & Drop)
     ========================================================================== */

  function addFilesToQueue(fileList) {
    const allowedMime = new Set(['image/jpeg', 'image/png', 'image/webp']);
    const allowedExt = /\.(jpe?g|png|webp)$/i;
    let rejected = 0;

    Array.from(fileList || []).forEach((file) => {
      if (!allowedMime.has(file.type) && !allowedExt.test(file.name)) {
        rejected += 1;
        return;
      }
      const sig = `${file.name}__${file.size}__${file.lastModified}`;
      const alreadyQueued = state.queuedFiles.some((item) => item.id === sig);
      if (!alreadyQueued) {
        state.queuedFiles.push({
          id: sig,
          file,
          thumbUrl: URL.createObjectURL(file),
        });
      }
    });

    if (rejected > 0) {
      showAlert(
        `Se omitieron ${rejected} archivo(s) con formato no soportado. Usa imágenes .jpg o .png.`,
        false
      );
    }
    renderFileQueue();
  }

  function removeQueuedFile(id) {
    const idx = state.queuedFiles.findIndex((item) => item.id === id);
    if (idx !== -1) {
      URL.revokeObjectURL(state.queuedFiles[idx].thumbUrl);
      state.queuedFiles.splice(idx, 1);
      renderFileQueue();
    }
  }

  function clearFileQueue() {
    state.queuedFiles.forEach((item) => URL.revokeObjectURL(item.thumbUrl));
    state.queuedFiles = [];
    el.inputFileBatch.value = '';
    renderFileQueue();
  }

  function renderFileQueue() {
    const count = state.queuedFiles.length;
    el.queueBadge.textContent = count === 1 ? '1 imagen' : `${count} imágenes`;
    el.queueContainer.hidden = count === 0;
    el.btnProcessBatch.disabled = count === 0;
    el.queueSummaryLabel.textContent = `${count} captura(s) lista(s)`;

    el.fileQueueList.innerHTML = state.queuedFiles
      .map(
        (item) => `
        <li class="file-queue-item">
          <img src="${escapeHtml(item.thumbUrl)}" alt="" class="file-thumb" />
          <div class="file-meta">
            <span class="file-name" title="${escapeHtml(item.file.name)}">${escapeHtml(item.file.name)}</span>
            <span class="file-size">${formatBytes(item.file.size)}</span>
          </div>
          <button
            type="button"
            class="file-remove-btn"
            data-remove-id="${escapeHtml(item.id)}"
            title="Quitar de la cola"
            aria-label="Quitar ${escapeHtml(item.file.name)}"
          >✕</button>
        </li>
      `
      )
      .join('');
  }

  /* ==========================================================================
     Pestañas y Renderizado de Resultados
     ========================================================================== */

  function switchTab(tabName) {
    state.activeTab = tabName;
    el.tabButtons.forEach((btn) => {
      const isMatch = btn.dataset.tab === tabName;
      btn.classList.toggle('active', isMatch);
      btn.setAttribute('aria-selected', isMatch ? 'true' : 'false');
    });

    if (!state.hasData) {
      el.emptyWorkspace.hidden = false;
      el.paneWhatsapp.hidden = true;
      el.paneAuditoria.hidden = true;
      el.paneCsv.hidden = true;
      return;
    }

    el.emptyWorkspace.hidden = true;
    el.paneWhatsapp.hidden = tabName !== 'whatsapp';
    el.paneAuditoria.hidden = tabName !== 'auditoria';
    el.paneCsv.hidden = tabName !== 'csv';
  }

  function extractRawRecordsFromResponse(resp) {
    if (!resp || !Array.isArray(resp.transacciones)) return [];
    return resp.transacciones.map((tx) => ({
      fecha: tx.fecha,
      hora: tx.hora,
      usuario: tx.usuario,
      monto: tx.monto_csv,
      moneda: tx.moneda,
      estado: tx.estado,
      id_orden: tx.id_orden || null,
      origen: tx.origen || null,
      direccion: tx.direccion || 'recibido',
    }));
  }

  function renderReconciliationResult(data) {
    state.lastResponse = data;
    state.hasData = true;

    const rateLabel = data.totales.tasa_comision_pct || '1,90%';
    if (el.badgeComisionRate) el.badgeComisionRate.textContent = rateLabel;
    if (el.kpiLabelComision) el.kpiLabelComision.textContent = `Total Comisión ${rateLabel}`;
    if (el.miniLabelComision) el.miniLabelComision.textContent = `Comisión aplicada (${rateLabel}):`;
    if (el.thDailyComision) el.thDailyComision.textContent = `Comisión ${rateLabel}`;
    if (el.thTxComision) el.thTxComision.textContent = `Comisión ${rateLabel}`;

    el.kpiTotalRecibido.textContent = `${data.totales.total_recibido_regional} $`;
    el.kpiSubRecibido.textContent = `${data.registros_unicos} pago(s) único(s) · ${data.resumen_diario.length} día(s)`;

    el.kpiTotalComision.textContent = `${data.totales.total_comision_regional} $`;
    el.kpiTotalNeto.textContent = `${data.totales.total_enviado_regional} $`;
    el.kpiSubNeto.textContent = `Panamá: ${data.totales.banesco_panama_regional} $ · Zelle: ${data.totales.zelle_regional} $`;

    el.kpiDuplicados.textContent = String(data.duplicados_omitidos);
    el.kpiTileDuplicados.classList.toggle('has-duplicates', data.duplicados_omitidos > 0);
    el.kpiSubDuplicados.textContent =
      data.duplicados_omitidos > 0
        ? `${data.duplicados_omitidos} registro(s) repetido(s) purgado(s)`
        : 'Sin duplicados detectados';

    el.pillTxCount.textContent = String(data.registros_unicos);
    el.btnExportCsvTop.disabled = data.registros_unicos === 0;
    if (el.btnExportPdfTop) el.btnExportPdfTop.disabled = data.registros_unicos === 0;

    // Pestaña 1: Formato WhatsApp
    el.textareaWhatsapp.value = data.whatsapp_texto;
    el.waRenderedPreview.innerHTML = renderWhatsAppFormattedHtml(data.whatsapp_texto);
    el.waPreviewDate.textContent = `Envío ${data.fecha_envio_ddmmaa}`;
    el.miniRecibido.textContent = `${data.totales.total_recibido_regional} $`;
    el.miniComision.textContent = `-${data.totales.total_comision_regional} $`;
    el.miniBanesco.textContent = `${data.totales.banesco_panama_regional} $`;
    el.miniZelle.textContent = `${data.totales.zelle_regional} $`;
    el.miniEnviado.textContent = `${data.totales.total_enviado_regional} $`;

    // Pestaña 2: Consolidado Diario
    el.daysCountLabel.textContent = `${data.resumen_diario.length} jornada(s) consolidada(s)`;
    if (data.resumen_diario.length === 0) {
      el.tbodyDaily.innerHTML = `<tr><td colspan="6" class="text-center">No hay jornadas registradas en este período.</td></tr>`;
    } else {
      el.tbodyDaily.innerHTML = data.resumen_diario
        .map(
          (d) => `
          <tr>
            <td class="mono"><strong>Dia ${escapeHtml(d.fecha_ddmmaa)}</strong></td>
            <td class="mono">${escapeHtml(d.fecha)}</td>
            <td class="text-center mono">${d.cantidad_pagos}</td>
            <td class="text-right num-tabular"><strong>${escapeHtml(d.bruto_regional)} $</strong></td>
            <td class="text-right num-tabular">${escapeHtml(d.comision_regional)} $</td>
            <td class="text-right num-tabular">${escapeHtml(d.neto_regional)} $</td>
          </tr>
        `
        )
        .join('');
    }

    renderTransactionsTable();
    renderExcludedTable();

    // Duplicados Omitidos
    if (data.duplicados_detalle && data.duplicados_detalle.length > 0) {
      el.duplicatesSection.hidden = false;
      el.tbodyDuplicates.innerHTML = data.duplicados_detalle
        .map(
          (dup) => `
          <tr>
            <td class="mono">${escapeHtml(dup.fecha)}</td>
            <td class="mono">${escapeHtml(dup.hora)}</td>
            <td>${escapeHtml(dup.usuario)}</td>
            <td><span class="badge ${dup.moneda === 'USDC' ? 'badge-usdc' : 'badge-usdt'}">${escapeHtml(dup.moneda)}</span></td>
            <td class="text-right num-tabular">${escapeHtml(dup.monto_regional)} $</td>
            <td><span class="origin-tag" title="${escapeHtml(dup.origen || '')}">${escapeHtml(dup.origen || 'Lote')}</span></td>
          </tr>
        `
        )
        .join('');
    } else {
      el.duplicatesSection.hidden = true;
      el.tbodyDuplicates.innerHTML = '';
    }

    // Pestaña 3: CSV y trazabilidad
    el.preCsvPreview.textContent = data.csv_contenido;
    if (data.archivos_procesados && data.archivos_procesados.length > 0) {
      el.tbodyFilesLog.innerHTML = data.archivos_procesados
        .map((f) => {
          let stateBadge = '<span class="badge badge-ok">OK</span>';
          if (f.estado === 'error') {
            stateBadge = '<span class="badge badge-nd">Error</span>';
          } else if (f.estado === 'sin_registros') {
            stateBadge = '<span class="badge badge-nd">0 registros</span>';
          }
          return `
            <tr>
              <td class="mono">${escapeHtml(f.archivo)}</td>
              <td class="text-center mono">${f.extraidos}</td>
              <td>${stateBadge}</td>
              <td>${escapeHtml(f.detalle || 'Verificado')}</td>
            </tr>
          `;
        })
        .join('');
    } else {
      el.tbodyFilesLog.innerHTML = `<tr><td colspan="4" class="text-center">Sin fuentes registradas.</td></tr>`;
    }

    if (data.advertencias && data.advertencias.length > 0) {
      showAlert(data.advertencias.join('\n'), false);
    }

    switchTab(state.activeTab);
  }

  function renderExcludedTable() {
    if (!el.excludedSection || !el.tbodyExcluded) return;
    if (!state.excludedRecords.length) {
      el.excludedSection.hidden = true;
      el.tbodyExcluded.innerHTML = '';
      return;
    }
    el.excludedSection.hidden = false;
    el.tbodyExcluded.innerHTML = state.excludedRecords
      .map(
        (rec, idx) => `
        <tr>
          <td class="text-center">
            <button
              type="button"
              class="btn btn-secondary"
              style="padding:0.2rem 0.55rem;font-size:0.73rem;"
              data-restore-idx="${idx}"
              title="Restaurar esta transacción al reporte"
            >↩ Restaurar</button>
          </td>
          <td class="mono">${escapeHtml(rec.fecha)}</td>
          <td><strong>${escapeHtml(rec.usuario)}</strong></td>
          <td class="mono" style="font-size:0.76rem;user-select:all;">${rec.id_orden ? escapeHtml(rec.id_orden) : '<span class="badge badge-nd">N/D</span>'}</td>
          <td class="text-right num-tabular">${escapeHtml(rec.monto)} $</td>
          <td><span class="badge ${rec.moneda === 'USDC' ? 'badge-usdc' : 'badge-usdt'}">${escapeHtml(rec.moneda)}</span></td>
          <td><span class="origin-tag">${escapeHtml(rec.origen || 'Manual')}</span></td>
        </tr>
      `
      )
      .join('');
  }

  function renderTransactionsTable() {
    const data = state.lastResponse;
    if (!data) return;

    const query = state.filterQuery.trim().toLowerCase();
    const filtered = data.transacciones.filter((tx) => {
      if (!query) return true;
      const haystack = `${tx.fecha} ${tx.fecha_ddmmaa} ${tx.hora} ${tx.usuario} ${tx.id_orden || ''} ${tx.moneda} ${tx.direccion || 'recibido'} ${tx.monto_regional} ${tx.monto_csv} ${tx.origen || ''}`.toLowerCase();
      return haystack.includes(query);
    });

    if (filtered.length === 0) {
      el.tbodyTransactions.innerHTML = `
        <tr>
          <td colspan="11" class="text-center">No hay transacciones que coincidan con el filtro actual.</td>
        </tr>
      `;
    } else {
      el.tbodyTransactions.innerHTML = filtered
        .map((tx) => {
          const horaCell =
            tx.hora === 'N/D'
              ? '<span class="badge badge-nd" title="Hora borrosa o distorsionada">N/D</span>'
              : `<span class="mono">${escapeHtml(tx.hora)}</span>`;
          const orderIdCell = tx.id_orden
            ? `<span class="mono" style="font-size:0.77rem;user-select:all;white-space:nowrap;" title="ID de Orden: ${escapeHtml(tx.id_orden)}">${escapeHtml(tx.id_orden)}</span>`
            : '<span class="badge badge-nd">N/D</span>';
          const coinClass = tx.moneda === 'USDC' ? 'badge-usdc' : 'badge-usdt';
          const isSent = tx.direccion === 'enviado';
          const dirBadge = isSent
            ? '<span class="badge badge-nd" style="margin-left:0.35rem;font-size:0.65rem;">Enviado</span>'
            : '<span class="badge badge-ok" style="margin-left:0.35rem;font-size:0.65rem;">Recibido</span>';
          const amountPrefix = isSent ? '-' : '';
          return `
            <tr>
              <td class="text-center">
                <button
                  type="button"
                  class="btn btn-secondary"
                  style="padding:0.22rem 0.55rem;font-size:0.74rem;font-weight:600;color:var(--danger-ink);border-color:var(--danger-border);background:var(--danger-bg);white-space:nowrap;"
                  data-delete-tx="${escapeHtml(tx.id)}"
                  title="Excluir esta transacción del resumen, WhatsApp, CSV y PDF"
                  aria-label="Excluir transacción de ${escapeHtml(tx.usuario)}"
                >✕ Excluir</button>
              </td>
              <td class="mono">${escapeHtml(tx.fecha)}</td>
              <td><strong>${escapeHtml(tx.usuario)}</strong>${dirBadge}</td>
              <td>${orderIdCell}</td>
              <td class="text-right num-tabular"><strong>${amountPrefix}${escapeHtml(tx.monto_regional)} $</strong></td>
              <td class="text-right num-tabular">${escapeHtml(tx.comision_regional)} $</td>
              <td class="text-right num-tabular">${escapeHtml(tx.neto_regional)} $</td>
              <td>${horaCell}</td>
              <td><span class="badge ${coinClass}">${escapeHtml(tx.moneda)}</span></td>
              <td><span class="badge badge-ok">${escapeHtml(tx.estado)}</span></td>
              <td><span class="origin-tag" title="${escapeHtml(tx.origen || '')}">${escapeHtml(tx.origen || 'Manual')}</span></td>
            </tr>
          `;
        })
        .join('');
    }

    el.tfootTransactions.innerHTML = `
      <tr>
        <td colspan="4">TOTALES CONSOLIDADOS (${data.registros_unicos} registros únicos)</td>
        <td class="text-right num-tabular">${escapeHtml(data.totales.total_recibido_regional)} $</td>
        <td class="text-right num-tabular">${escapeHtml(data.totales.total_comision_regional)} $</td>
        <td class="text-right num-tabular">${escapeHtml(data.totales.total_neto_regional)} $</td>
        <td colspan="4"></td>
      </tr>
    `;
  }

  /* ==========================================================================
     Carga de Capturas con Gemini IA y Recálculo
     ========================================================================== */

  function setProcessingState(busy, customText = '') {
    el.btnProcessBatch.disabled = busy || state.queuedFiles.length === 0;
    el.processSpinner.hidden = !busy;
    el.processLabel.textContent = busy
      ? customText || 'Extrayendo con Gemini IA...'
      : 'Auditar Capturas con IA';
  }

  async function processQueuedBatch() {
    if (state.queuedFiles.length === 0) return;

    const creds = getStoredCreds();
    const apiKey = (el.inputApiKey.value || creds.geminiKey).trim();
    if (!apiKey && !state.hasEnvGeminiKey) {
      el.apiDrawer.hidden = false;
      el.inputApiKey.focus();
      showAlert(
        'Ingresa tu GEMINI_API_KEY arriba para extraer capturas/facturas con IA.',
        true
      );
      return;
    }

    hideAlert();
    setProcessingState(true, `Procesando ${state.queuedFiles.length} captura(s)...`);

    const formData = new FormData();
    state.queuedFiles.forEach((item) => {
      formData.append('files', item.file, item.file.name);
    });
    formData.append('api_key', apiKey);
    formData.append('model', el.selectModel.value);
    formData.append('cliente', el.inputCliente.value || 'TIENDA');
    formData.append('zelle_monto', el.inputZelle.value || '0');
    formData.append('panama_monto', (el.inputPanama && el.inputPanama.value.trim()) || '');
    formData.append('comision_pct', (el.inputComisionPct && el.inputComisionPct.value.trim()) || '1,90');
    formData.append('fecha_envio', el.inputFechaEnvio.value || '');
    formData.append('orden_dias_whatsapp', el.selectOrdenDias.value || 'desc');
    formData.append('modo_whatsapp', (el.selectModoWhatsapp && el.selectModoWhatsapp.value) || 'transacciones');

    if (el.checkAppendBatch.checked && state.lastResponse) {
      formData.append(
        'registros_existentes_json',
        JSON.stringify(extractRawRecordsFromResponse(state.lastResponse))
      );
      formData.append(
        'archivos_previos_json',
        JSON.stringify(state.lastResponse.archivos_procesados || [])
      );
      formData.append(
        'duplicados_previos',
        String(state.lastResponse.duplicados_omitidos || 0)
      );
      formData.append(
        'duplicados_detalle_previos_json',
        JSON.stringify(state.lastResponse.duplicados_detalle || [])
      );
    }

    try {
      const res = await fetch('/api/reconcile', {
        method: 'POST',
        body: formData,
      });
      const payload = await res.json();
      if (!res.ok) {
        throw new Error(payload.detail || 'No se pudo procesar el lote de imágenes.');
      }
      clearFileQueue();
      renderReconciliationResult(payload);
      if (payload.registros_unicos > 0) {
        downloadPdfFile();
      }
    } catch (err) {
      showAlert(err.message || 'Error inesperado al auditar las capturas.', true);
    } finally {
      setProcessingState(false);
    }
  }

  async function triggerRecalculation(customRecords = null) {
    if (!state.hasData || !state.lastResponse) return;

    const records = customRecords ?? extractRawRecordsFromResponse(state.lastResponse);
    const body = {
      registros: records,
      cliente: el.inputCliente.value || 'TIENDA',
      zelle_monto: el.inputZelle.value || '0',
      panama_monto: (el.inputPanama && el.inputPanama.value.trim()) || '',
      comision_pct: (el.inputComisionPct && el.inputComisionPct.value.trim()) || '1,90',
      fecha_envio: el.inputFechaEnvio.value || '',
      orden_dias_whatsapp: el.selectOrdenDias.value || 'desc',
      modo_whatsapp: (el.selectModoWhatsapp && el.selectModoWhatsapp.value) || 'transacciones',
      duplicados_previos: state.lastResponse.duplicados_omitidos || 0,
      duplicados_detalle_previos: state.lastResponse.duplicados_detalle || [],
      archivos_procesados: state.lastResponse.archivos_procesados || [],
    };

    try {
      const res = await fetch('/api/recalculate', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      });
      if (!res.ok) {
        const errPayload = await res.json();
        throw new Error(errPayload.detail || 'Error al recalcular totales.');
      }
      const updated = await res.json();
      renderReconciliationResult(updated);
    } catch (err) {
      showAlert(err.message, true);
    }
  }

  function scheduleRecalculation() {
    if (!state.hasData) return;
    clearTimeout(state.recalcTimer);
    state.recalcTimer = setTimeout(() => {
      triggerRecalculation();
    }, 220);
  }

  async function loadDemoBatch() {
    hideAlert();
    state.excludedRecords = [];
    const formData = new FormData();
    formData.append('cliente', el.inputCliente.value || 'TIENDA');
    formData.append('zelle_monto', el.inputZelle.value || '0');
    formData.append('panama_monto', (el.inputPanama && el.inputPanama.value.trim()) || '');
    formData.append('comision_pct', (el.inputComisionPct && el.inputComisionPct.value.trim()) || '1,90');
    formData.append('fecha_envio', el.inputFechaEnvio.value || '');
    formData.append('orden_dias_whatsapp', el.selectOrdenDias.value || 'desc');
    formData.append('modo_whatsapp', (el.selectModoWhatsapp && el.selectModoWhatsapp.value) || 'transacciones');

    try {
      const res = await fetch('/api/demo', {
        method: 'POST',
        body: formData,
      });
      const payload = await res.json();
      if (!res.ok) {
        throw new Error(payload.detail || 'No se pudo cargar el lote demo.');
      }
      renderReconciliationResult(payload);
    } catch (err) {
      showAlert(err.message, true);
    }
  }

  async function downloadCsvFile() {
    if (!state.lastResponse) return;

    const body = {
      registros: extractRawRecordsFromResponse(state.lastResponse),
      cliente: el.inputCliente.value || 'TIENDA',
      zelle_monto: el.inputZelle.value || '0',
      panama_monto: (el.inputPanama && el.inputPanama.value.trim()) || '',
      comision_pct: (el.inputComisionPct && el.inputComisionPct.value.trim()) || '1,90',
      fecha_envio: el.inputFechaEnvio.value || '',
      orden_dias_whatsapp: el.selectOrdenDias.value || 'desc',
      modo_whatsapp: (el.selectModoWhatsapp && el.selectModoWhatsapp.value) || 'transacciones',
    };

    try {
      const res = await fetch('/api/export-csv', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      });
      if (!res.ok) throw new Error('Error al exportar CSV.');
      const blob = await res.blob();
      const disposition = res.headers.get('Content-Disposition') || '';
      const match = disposition.match(/filename="([^"]+)"/);
      const filename = match ? match[1] : 'reconciliador_usdt_binance.csv';

      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      showAlert(err.message, true);
    }
  }

  async function downloadPdfFile() {
    if (!state.lastResponse) return;
    const body = {
      registros: extractRawRecordsFromResponse(state.lastResponse),
      cliente: el.inputCliente.value || 'TIENDA',
      zelle_monto: el.inputZelle.value || '0',
      panama_monto: (el.inputPanama && el.inputPanama.value.trim()) || '',
      comision_pct: (el.inputComisionPct && el.inputComisionPct.value.trim()) || '1,90',
      fecha_envio: el.inputFechaEnvio.value || '',
      fecha_inicio: el.inputPeriodStart.value || '',
      fecha_fin: el.inputPeriodEnd.value || '',
      orden_dias_whatsapp: el.selectOrdenDias.value || 'desc',
      modo_whatsapp: (el.selectModoWhatsapp && el.selectModoWhatsapp.value) || 'transacciones',
      duplicados_previos: state.lastResponse.duplicados_omitidos || 0,
    };

    try {
      const res = await fetch('/api/export-pdf', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      });
      if (!res.ok) throw new Error('Error al generar el reporte PDF.');
      const blob = await res.blob();
      const disposition = res.headers.get('Content-Disposition') || '';
      const match = disposition.match(/filename="([^"]+)"/);
      const filename = match ? match[1] : 'Binance_Pay_Recibido.pdf';

      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      showAlert(err.message, true);
    }
  }

  async function copyTextWithFeedback(text, labelEl, defaultLabel) {
    try {
      if (navigator.clipboard && navigator.clipboard.writeText) {
        await navigator.clipboard.writeText(text);
      } else {
        const tmp = document.createElement('textarea');
        tmp.value = text;
        document.body.appendChild(tmp);
        tmp.select();
        document.execCommand('copy');
        tmp.remove();
      }
      labelEl.textContent = '¡Copiado!';
      setTimeout(() => {
        labelEl.textContent = defaultLabel;
      }, 1800);
    } catch (_) {
      showAlert('No se pudo copiar automáticamente; selecciona el texto manualmente.', false);
    }
  }

  function resetAllSession() {
    clearFileQueue();
    hideAlert();
    state.hasData = false;
    state.lastResponse = null;
    state.excludedRecords = [];
    state.filterQuery = '';
    el.inputFilterTable.value = '';
    if (el.inputComisionPct) el.inputComisionPct.value = '1,90';
    if (el.inputPanama) el.inputPanama.value = '';
    if (el.inputZelle) el.inputZelle.value = '0,00';
    if (el.badgeComisionRate) el.badgeComisionRate.textContent = '1,90%';
    if (el.kpiLabelComision) el.kpiLabelComision.textContent = 'Total Comisión 1,90%';
    if (el.miniLabelComision) el.miniLabelComision.textContent = 'Comisión aplicada (1,90%):';
    if (el.thDailyComision) el.thDailyComision.textContent = 'Comisión 1,90%';
    if (el.thTxComision) el.thTxComision.textContent = 'Comisión 1,90%';

    el.kpiTotalRecibido.textContent = '0,00 $';
    el.kpiSubRecibido.textContent = '0 pagos válidos';
    el.kpiTotalComision.textContent = '0,00 $';
    el.kpiTotalNeto.textContent = '0,00 $';
    el.kpiSubNeto.textContent = 'Panamá: 0,00 $ · Zelle: 0,00 $';
    el.kpiDuplicados.textContent = '0';
    el.kpiTileDuplicados.classList.remove('has-duplicates');
    el.kpiSubDuplicados.textContent = 'Clave (fecha, hora, usuario, monto)';
    el.pillTxCount.textContent = '0';
    el.btnExportCsvTop.disabled = true;
    if (el.btnExportPdfTop) el.btnExportPdfTop.disabled = true;
    renderExcludedTable();

    switchTab('whatsapp');
  }

  /* ==========================================================================
     Registro de Eventos
     ========================================================================== */

  el.btnToggleApi.addEventListener('click', () => {
    el.apiDrawer.hidden = !el.apiDrawer.hidden;
    if (!el.apiDrawer.hidden) {
      el.inputBinanceKey.focus();
    }
  });

  el.btnSaveApiKey.addEventListener('click', async () => {
    const bKey = el.inputBinanceKey.value.trim();
    const bSec = el.inputBinanceSecret.value.trim();
    const gKey = el.inputApiKey.value.trim();

    if (bKey) sessionStorage.setItem(STORAGE_BINANCE_KEY, bKey);
    else sessionStorage.removeItem(STORAGE_BINANCE_KEY);

    if (bSec) sessionStorage.setItem(STORAGE_BINANCE_SECRET, bSec);
    else sessionStorage.removeItem(STORAGE_BINANCE_SECRET);

    if (gKey) sessionStorage.setItem(STORAGE_GEMINI_KEY, gKey);
    else sessionStorage.removeItem(STORAGE_GEMINI_KEY);

    sessionStorage.setItem(STORAGE_GEMINI_MODEL, el.selectModel.value);
    await verifyApisLive();
  });

  el.btnModeBinance.addEventListener('click', () => switchSourceMode('binance'));
  el.btnModeCaptures.addEventListener('click', () => switchSourceMode('captures'));

  el.presetButtons.forEach((btn) => {
    btn.addEventListener('click', () => applyPeriodPreset(btn.dataset.preset));
  });

  el.btnSyncBinance.addEventListener('click', syncFromBinanceApi);
  el.btnDemoBinancePeriod.addEventListener('click', syncDemoBinancePeriod);

  el.btnLoadDemo.addEventListener('click', loadDemoBatch);
  el.btnEmptyDemo.addEventListener('click', loadDemoBatch);
  el.btnResetSession.addEventListener('click', resetAllSession);
  el.btnCloseAlert.addEventListener('click', hideAlert);

  // Drag & Drop y selección múltiple
  el.dropzone.addEventListener('click', () => el.inputFileBatch.click());
  el.dropzone.addEventListener('keydown', (ev) => {
    if (ev.key === 'Enter' || ev.key === ' ') {
      ev.preventDefault();
      el.inputFileBatch.click();
    }
  });

  el.inputFileBatch.addEventListener('change', (ev) => {
    if (ev.target.files && ev.target.files.length > 0) {
      addFilesToQueue(ev.target.files);
      el.inputFileBatch.value = '';
    }
  });

  ['dragenter', 'dragover'].forEach((evtName) => {
    el.dropzone.addEventListener(evtName, (ev) => {
      ev.preventDefault();
      ev.stopPropagation();
      el.dropzone.classList.add('drag-active');
    });
  });

  ['dragleave', 'drop'].forEach((evtName) => {
    el.dropzone.addEventListener(evtName, (ev) => {
      ev.preventDefault();
      ev.stopPropagation();
      el.dropzone.classList.remove('drag-active');
    });
  });

  el.dropzone.addEventListener('drop', (ev) => {
    if (ev.dataTransfer && ev.dataTransfer.files && ev.dataTransfer.files.length > 0) {
      addFilesToQueue(ev.dataTransfer.files);
    }
  });

  el.fileQueueList.addEventListener('click', (ev) => {
    const btn = ev.target.closest('[data-remove-id]');
    if (btn) {
      removeQueuedFile(btn.dataset.removeId);
    }
  });

  el.btnClearQueue.addEventListener('click', clearFileQueue);
  el.btnProcessBatch.addEventListener('click', processQueuedBatch);

  // Parámetros con recálculo inmediato en Python
  el.inputCliente.addEventListener('input', scheduleRecalculation);
  if (el.inputComisionPct) el.inputComisionPct.addEventListener('input', scheduleRecalculation);
  if (el.inputPanama) el.inputPanama.addEventListener('input', scheduleRecalculation);
  el.inputZelle.addEventListener('input', scheduleRecalculation);
  el.inputFechaEnvio.addEventListener('change', scheduleRecalculation);
  el.selectOrdenDias.addEventListener('change', scheduleRecalculation);
  if (el.selectModoWhatsapp) el.selectModoWhatsapp.addEventListener('change', scheduleRecalculation);

  // Pestañas
  el.tabButtons.forEach((btn) => {
    btn.addEventListener('click', () => switchTab(btn.dataset.tab));
  });

  // Botones de copia y descarga
  el.btnCopyWhatsapp.addEventListener('click', () => {
    copyTextWithFeedback(el.textareaWhatsapp.value, el.copyWhatsappLabel, 'Copiar');
  });

  el.btnCopyCsv.addEventListener('click', () => {
    copyTextWithFeedback(el.preCsvPreview.textContent, el.btnCopyCsv, 'Copiar CSV');
  });

  if (el.btnExportPdfTop) el.btnExportPdfTop.addEventListener('click', downloadPdfFile);
  el.btnExportCsvTop.addEventListener('click', downloadCsvFile);
  el.btnDownloadCsvPane.addEventListener('click', downloadCsvFile);

  // Filtro y edición en Tabla de Auditoría
  el.inputFilterTable.addEventListener('input', (ev) => {
    state.filterQuery = ev.target.value || '';
    renderTransactionsTable();
  });

  el.tbodyTransactions.addEventListener('click', (ev) => {
    const btn = ev.target.closest('[data-delete-tx]');
    if (!btn || !state.lastResponse) return;
    const targetId = btn.dataset.deleteTx;
    const targetTx = state.lastResponse.transacciones.find((tx) => tx.id === targetId);
    if (targetTx) {
      state.excludedRecords.push({
        fecha: targetTx.fecha,
        hora: targetTx.hora,
        usuario: targetTx.usuario,
        monto: targetTx.monto_csv,
        moneda: targetTx.moneda,
        estado: targetTx.estado,
        id_orden: targetTx.id_orden || null,
        origen: targetTx.origen || null,
        direccion: targetTx.direccion || 'recibido',
      });
    }
    const remaining = state.lastResponse.transacciones
      .filter((tx) => tx.id !== targetId)
      .map((tx) => ({
        fecha: tx.fecha,
        hora: tx.hora,
        usuario: tx.usuario,
        monto: tx.monto_csv,
        moneda: tx.moneda,
        estado: tx.estado,
        id_orden: tx.id_orden || null,
        origen: tx.origen || null,
        direccion: tx.direccion || 'recibido',
      }));
    triggerRecalculation(remaining);
  });

  if (el.tbodyExcluded) {
    el.tbodyExcluded.addEventListener('click', (ev) => {
      const btn = ev.target.closest('[data-restore-idx]');
      if (!btn || !state.lastResponse) return;
      const idx = Number(btn.dataset.restoreIdx);
      if (Number.isNaN(idx) || idx < 0 || idx >= state.excludedRecords.length) return;
      const [restored] = state.excludedRecords.splice(idx, 1);
      const current = extractRawRecordsFromResponse(state.lastResponse);
      triggerRecalculation([...current, restored]);
    });
  }

  if (el.btnRestoreAllExcluded) {
    el.btnRestoreAllExcluded.addEventListener('click', () => {
      if (!state.lastResponse || !state.excludedRecords.length) return;
      const toRestore = state.excludedRecords.splice(0, state.excludedRecords.length);
      const current = extractRawRecordsFromResponse(state.lastResponse);
      triggerRecalculation([...current, ...toRestore]);
    });
  }

  el.btnToggleManualRow.addEventListener('click', () => {
    el.formManualRow.hidden = !el.formManualRow.hidden;
    if (!el.formManualRow.hidden) {
      el.manualUsuario.focus();
    }
  });

  el.formManualRow.addEventListener('submit', (ev) => {
    ev.preventDefault();
    const newRecord = {
      fecha: el.manualFecha.value,
      hora: el.manualHora.value || 'N/D',
      usuario: el.manualUsuario.value.trim(),
      monto: el.manualMonto.value.trim(),
      moneda: el.manualMoneda.value,
      estado: 'Completado',
      origen: 'Ingreso Manual',
      direccion: 'recibido',
    };

    const baseRecords = state.lastResponse
      ? extractRawRecordsFromResponse(state.lastResponse)
      : [];
    state.hasData = true;
    if (!state.lastResponse) {
      state.lastResponse = {
        duplicados_omitidos: 0,
        duplicados_detalle: [],
        archivos_procesados: [],
      };
    }
    el.manualUsuario.value = '';
    el.manualMonto.value = '';
    el.formManualRow.hidden = true;
    triggerRecalculation([...baseRecords, newRecord]);
  });

  // Inicialización
  initConfig();
  switchSourceMode('binance');
  switchTab('whatsapp');
})();
