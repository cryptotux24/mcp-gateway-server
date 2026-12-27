// =========================================================================
// Logs: Audit-Log mit Filtern und Pagination (System -> Logs) (C2-Modularisierung von app.js — reine Code-Verschiebung).
// =========================================================================
// =========================================================================
// Log-Seite (Phase 4): Audit-Log mit Filtern und Pagination
// =========================================================================
let _logSearch = '';
let _logLevel = '';
let _logServer = '';
let _logPage = 1;
let _logPerPage = 25;
// Aufgeklappter Log-Eintrag (Schlüssel ts + tool) für Detail-Panel
let _expandedLog = null;

async function loadLogs() {
  try {
    const params = new URLSearchParams();
    params.set('limit', _logPerPage);
    params.set('offset', (_logPage - 1) * _logPerPage);
    if (_logLevel) params.set('level', _logLevel);
    if (_logSearch) params.set('query', _logSearch);
    const resp = await fetch('/api/audit?' + params.toString());
    if (!resp.ok) throw new Error('Audit-API fehlgeschlagen');
    const data = await resp.json();
    // System → Logs zeigt nur System-Logs (kind != 'tool_call'),
    // keine Tool-Aufrufe. Altzeilen ohne 'kind' gelten als tool_call
    // (siehe gateway.py: entry.get("kind", "tool_call")).
    data.entries = (data.entries || []).filter(e => e.kind && e.kind !== 'tool_call');
    data.total = data.entries.length;
    renderLogs(data);
  } catch (e) {
    console.error('loadLogs fehlgeschlagen:', e.message);
  }
}

function renderLogs(data) {
  const tbody = document.getElementById('system-log-tbody');
  if (tbody) {
    tbody.innerHTML = '';
    data.entries.forEach(e => {
      const key = e.ts + ':' + (e.tool || e.error || '');
      const expanded = _expandedLog === key;
      const tr = document.createElement('tr');
      tr.className = 'log-row';
      tr.setAttribute('aria-expanded', expanded ? 'true' : 'false');
      const ts = new Date(e.ts * 1000);
      const timeStr = ts.toLocaleTimeString();
      const level = _entryLevel(e);
      const levelClass = level === 'info' ? 'log-info' : (level === 'warn' ? 'log-warn' : 'log-error');
      const msg = e.tool || e.error || '—';
      tr.innerHTML = `
        <td class="log-time"></td>
        <td><span class="log-level ${levelClass}"></span></td>
        <td class="log-server"></td>
        <td class="log-msg"><span class="log-icon">${iconSvg('i-log')}</span><span class="log-msg-text"></span></td>
      `;
      tr.querySelector('.log-time').textContent = timeStr;
      tr.querySelector('.log-level').textContent = level.toUpperCase();
      tr.querySelector('.log-server').textContent = e.upstream || '—';
      tr.querySelector('.log-msg-text').textContent = msg;
      // Ganze Zeile anklickbar (wie Server-Karten): Klick klappt Details auf
      tr.addEventListener('click', () => {
        _expandedLog = expanded ? null : key;
        renderLogs(data);
      });
      tbody.appendChild(tr);
      if (expanded) {
        // Detail-Zeile über die ganze Breite: fm/args, upstream, profile, error
        const detailTr = document.createElement('tr');
        detailTr.className = 'log-detail-row';
        const detailTd = document.createElement('td');
        detailTd.colSpan = 4;
        let argsStr = '—';
        if (e.args && Object.keys(e.args).length) {
          try { argsStr = JSON.stringify(e.args); } catch { argsStr = String(e.args); }
        }
        detailTd.innerHTML = `
          <div class="log-detail-panel">
            <div class="log-detail-field"><strong>${escHtml(t('settings_page.log_time'))}</strong> ${escHtml(ts.toLocaleString())}</div>
            <div class="log-detail-field"><strong>${escHtml(t('settings_page.log_upstream'))}</strong> ${escHtml(e.upstream || '—')}</div>
            <div class="log-detail-field"><strong>${escHtml(t('settings_page.log_tool'))}</strong> ${escHtml(e.tool || '—')}</div>
            <div class="log-detail-field"><strong>${escHtml(t('settings_page.log_type'))}</strong> ${escHtml(e.kind || '—')}</div>
            ${e.profile ? `<div class="log-detail-field"><strong>${escHtml(t('settings_page.log_profile'))}</strong> ${escHtml(e.profile)}</div>` : ''}
            <div class="log-detail-field"><strong>${escHtml(t('settings_page.log_arguments'))}</strong> ${escHtml(argsStr)}</div>
            ${e.error ? `<div class="log-detail-field log-error-field"><strong>${escHtml(t('settings_page.log_error'))}</strong> ${escHtml(e.error)}</div>` : ''}
          </div>
        `;
        detailTr.appendChild(detailTd);
        tbody.appendChild(detailTr);
      }
    });
  }
  // Pagination
  const pagContainer = document.getElementById('system-log-pagination');
  if (pagContainer) {
    renderPagination(pagContainer, data.total, _logPage, _logPerPage, (p) => {
      _logPage = p;
      loadLogs();
    }, (n) => {
      _logPerPage = n;
      _logPage = 1;
      loadLogs();
    });
  }
}

function _entryLevel(entry) {
  if (entry.ok) return 'info';
  const err = String(entry.error || '').toLowerCase();
  if (err.includes('timeout') || err.includes('warn')) return 'warn';
  return 'error';
}

// Log-Filter-Listener (System → Logs)
const systemLogSearchInput = document.getElementById('system-log-search');
if (systemLogSearchInput) {
  systemLogSearchInput.addEventListener('input', (e) => {
    _logSearch = e.target.value;
    _logPage = 1;
    loadLogs();
  });
}
const systemLogLevelFilter = document.getElementById('system-log-level-filter');
if (systemLogLevelFilter) {
  systemLogLevelFilter.addEventListener('change', (e) => {
    _logLevel = e.target.value;
    _logPage = 1;
    loadLogs();
  });
}

// Tab-Wiederherstellung am Ende (nach allen Initialisierungen).
