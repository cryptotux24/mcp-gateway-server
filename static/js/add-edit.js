// =========================================================================
// Add/Edit: Modal zum Anlegen und inline Edit-Formular speichern (C2-Modularisierung von app.js — reine Code-Verschiebung).
// =========================================================================

function showAddModal() {
  const prevFocus = document.activeElement;
  const m = openModal({
    title: t('upstreams.add_title'),
    bodyHtml: `
      <label for="add-name" data-i18n="upstreams.form_name">${escHtml(t('upstreams.form_name'))}</label>
      <input id="add-name" data-i18n-placeholder="upstreams.placeholder_name" placeholder="${escAttr(t('upstreams.placeholder_name'))}">
      <label for="add-transport" data-i18n="upstreams.form_transport">${escHtml(t('upstreams.form_transport'))}</label>
      <select id="add-transport">
        <option value="streamable_http">streamable_http</option>
        <option value="stdio">stdio</option>
      </select>
      <div id="add-http-fields">
        <label for="add-url" data-i18n="upstreams.form_url">${escHtml(t('upstreams.form_url'))}</label>
        <input id="add-url" placeholder="http://host:port/mcp">
      </div>
      <div id="add-stdio-fields" class="hidden">
        <label for="add-command" data-i18n="upstreams.form_command">${escHtml(t('upstreams.form_command'))}</label>
        <input id="add-command" data-i18n-placeholder="upstreams.placeholder_command" placeholder="${escAttr(t('upstreams.placeholder_command'))}">
        <label for="add-args" data-i18n="upstreams.form_args">${escHtml(t('upstreams.form_args'))}</label>
        <textarea id="add-args" rows="3" placeholder="--flag&#10;--port=1234"></textarea>
        <label for="add-env" data-i18n="upstreams.add_env_label">${escHtml(t('upstreams.add_env_label'))}</label>
        <textarea id="add-env" rows="3" placeholder="API_KEY=abc&#10;DEBUG=1"></textarea>
      </div>
      <label for="add-prefix" data-i18n="upstreams.form_prefix">${escHtml(t('upstreams.form_prefix'))}</label>
      <input id="add-prefix" data-i18n-placeholder="upstreams.add_prefix_placeholder" placeholder="${escAttr(t('upstreams.add_prefix_placeholder'))}">
      <label for="add-token" data-i18n="upstreams.form_token">${escHtml(t('upstreams.form_token'))}</label>
      <input id="add-token" type="password" data-i18n-placeholder="upstreams.placeholder_optional" placeholder="${escAttr(t('upstreams.placeholder_optional'))}">`,
    buttons: [
      { label: t('upstreams.add_btn_create'), primary: true, onClick: () => saveAdd() },
      { label: t('upstreams.add_btn_cancel'), onClick: () => closeAddModal() },
    ],
    onClose: () => { if (prevFocus && prevFocus.focus) prevFocus.focus(); },
  });
  m.overlay.id = 'add-modal';
  document.getElementById('add-transport').addEventListener('change', toggleAddTransport);
}

function closeAddModal() {
  const overlay = document.getElementById('add-modal');
  if (overlay) overlay.remove();
}

function toggleAddTransport() {
  const t = document.getElementById('add-transport').value;
  const stdio = t === 'stdio';
  document.getElementById('add-stdio-fields').classList.toggle('hidden', !stdio);
  document.getElementById('add-http-fields').classList.toggle('hidden', stdio);
}

async function saveAdd() {
  const transport = document.getElementById('add-transport').value;
  const body = {
    name: document.getElementById('add-name').value,
    transport: transport,
    tool_prefix: document.getElementById('add-prefix').value || undefined,
    token: document.getElementById('add-token').value || undefined,
  };
  if (transport === 'stdio') {
    body.command = document.getElementById('add-command').value.trim();
    if (!body.command) { notifyError(t('common.error') + ': ' + t('settings_page.command_empty')); return; }
    body.args = document.getElementById('add-args').value.split('\n').map(s => s.trim()).filter(Boolean);
    const env = {};
    for (const line of document.getElementById('add-env').value.split('\n')) {
      const s = line.trim();
      if (!s) continue;
      const idx = s.indexOf('=');
      if (idx <= 0) { notifyError(t('common.error') + ': ' + t('settings_page.env_line_format') + ': ' + s); return; }
      env[s.slice(0, idx).trim()] = s.slice(idx + 1).trim();
    }
    body.env = env;
  } else {
    body.url = document.getElementById('add-url').value || undefined;
  }
  try { await api('/api/upstreams', { method: 'POST', body: JSON.stringify(body) }); closeAddModal(); loadUpstreams(); } catch (e) { notifyError(t('common.error') + ': ' + e.message); }
}

// Edit-Formular ist inline im aufgeklappten Server-Bereich (kein Popup).
// showEditModal/closeEditModal entfallen — das Formular wird von
// buildEditFormHtml() erzeugt und über die Buttons im Panel bedient.

async function saveEdit(name) {

  const v = id => document.getElementById(id).value;
  const max = parseInt(v('edit-max'), 10), delay = parseFloat(v('edit-delay'));
  const slow = parseFloat(v('edit-slow'));
  if (Number.isNaN(max) || max < 0 || Number.isNaN(delay) || delay <= 0) {
    notifyError(t('common.error') + ': ' + t('settings_page.invalid_reconnect')); return;
  }
  if (Number.isNaN(slow) || slow < 5 || slow > 3600) {
    notifyError(t('common.error') + ': ' + t('settings_page.slow_retry_range')); return;
  }
  const newName = v('edit-name').trim();
  if (!newName) { notifyError(t('common.error') + ': ' + t('settings_page.name_empty')); return; }
  if (!/^[A-Za-z0-9_-]{1,64}$/.test(newName)) {
    notifyError(t('common.error') + ': ' + t('settings_page.name_invalid')); return;
  }
  const body = {
    tool_prefix: v('edit-prefix'),
    reconnect: v('edit-reconnect') === 'true',
    reconnect_max_attempts: parseInt(v('edit-max'), 10),
    reconnect_base_delay: parseFloat(v('edit-delay')),
    reconnect_slow_delay: slow,
  };
  // Namen mitsenden, wenn er sich geändert hat (Backend zieht Referenzen mit)
  if (newName !== name) body.new_name = newName;
  // URL senden, wenn sie sich geändert hat (nur bei streamable_http)
  if (currentEdit.transport === 'streamable_http' && v('edit-url') !== (currentEdit.url || '')) body.url = v('edit-url');
  // stdio-Felder senden, wenn sie sich geändert haben
  if (currentEdit.transport === 'stdio') {
    const cmd = v('edit-command').trim();
    if (!cmd) { notifyError(t('common.error') + ': ' + t('settings_page.command_empty')); return; }
    if (cmd !== (currentEdit.command || '')) body.command = cmd;
    const args = v('edit-args').split('\n').map(s => s.trim()).filter(Boolean);
    if (JSON.stringify(args) !== JSON.stringify(currentEdit.args || [])) body.args = args;
    
    // Env-Variablen: env_set und env_delete senden
    const envList = document.getElementById('edit-env-list');
    if (envList) {
      const envSet = {};
      const envDelete = [];
      const unchanged = new Set();
      const currentKeys = new Set(currentEdit.env_keys || []);
      
      for (const row of envList.querySelectorAll('.env-row')) {
        const keyInput = row.querySelector('.env-key');
        const valueInput = row.querySelector('.env-value');
        if (keyInput && valueInput) {
          const key = keyInput.value.trim();
          const value = valueInput.value;
          if (key) {
            // Validiere Key-Format
            if (!/^[A-Z][A-Z0-9_]{0,63}$/.test(key)) {
              notifyError(t('common.error') + ': ' + t('settings_page.env_name_uppercase'));
              return;
            }
            const stored = row.dataset.stored;
            if (stored && row.dataset.touched !== '1') {
              // Unverändert: nicht mitschicken. Umbenannt: alten Wert mitnehmen.
              if (key === stored) unchanged.add(key);
              else envSet[key] = await _storedEnvValue(stored);
            } else {
              envSet[key] = value;
            }
          }
        }
      }
      
      // Finde gelöschte Variablen (in currentEdit.env_keys, aber nicht in envSet)
      for (const key of currentKeys) {
        if (!(key in envSet) && !unchanged.has(key)) {
          envDelete.push(key);
        }
      }
      
      if (Object.keys(envSet).length > 0) body.env_set = envSet;
      if (envDelete.length > 0) body.env_delete = envDelete;
    }
  }
  // Git Repo senden, wenn es sich geändert hat
  if (v('edit-git-repo') !== (currentEdit.git_repo || '')) body.git_repo = v('edit-git-repo');
  // transport wird nicht gesendet (Backend sperrt die Änderung)
  // Token nur senden, wenn es eingegeben wurde oder explizit gelöscht werden soll
  if (v('edit-token')) body.token = v('edit-token');

  try {
    await api(`/api/upstreams/${enc(name)}`, { method: 'PUT', body: JSON.stringify(body) });
    // Bei Umbenennung: aufgeklappten Server mitführen
    if (body.new_name && _expandedServer === name) _expandedServer = body.new_name;
    loadUpstreams();
  } catch (e) { notifyError(t('common.error') + ': ' + e.message); }
}

// Hinweis: _expandedServer bleibt nach Umbenennen gültig, da der Name im
// Baum aus den geladenen Upstreams kommt (kein stale State).

