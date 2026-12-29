// =========================================================================
// Agent-LLM-Profile: LLM-Profile-Liste, Inline-Edit, 2-Schritt-Modal
// (T8-Aufteilung von agent-llm.js — reine Code-Verschiebung).
// =========================================================================
function renderLlmProfiles() {
  const list = document.getElementById('llm-profile-list');
  if (!list) return;
  list.innerHTML = '';
  if (!_llmProfiles.length) {
    list.innerHTML = `<p class="small-text">${escHtml(t('settings_page.no_llm_profiles'))}</p>`;
    return;
  }
  _llmProfiles.forEach(p => {
    const card = document.createElement('div');
    card.className = 'tool-card';
    card.innerHTML = `
      <span class="tool-icon">${iconSvg('i-settings')}</span>
      <span class="tool-name"></span>
      <label class="switch" data-i18n-title="upstreams.enable_disable" title="${escHtml(t('upstreams.enable_disable'))}">
        <input type="checkbox" class="llm-enabled-toggle" ${p.enabled ? 'checked' : ''} data-i18n-aria="upstreams.enable_aria" data-i18n-aria-name="${escAttr(p.name)}" aria-label="${escAttr(t('upstreams.enable_aria').replace('{name}', p.name))}">
        <span class="switch-slider"></span>
      </label>
      <button class="icon-btn llm-test-btn" title="${escHtml(t('settings_page.llm_profile_test'))}">
        ${iconSvg('i-refresh')}
      </button>
      <button class="icon-btn llm-delete-btn" title="${escHtml(t('settings_page.llm_profile_delete'))}">
        ${iconSvg('i-trash')}
      </button>
    `;
    card.querySelector('.tool-name').textContent = p.name;
    const toggle = card.querySelector('.llm-enabled-toggle');
    // Barrierefreiheit (Q5): zugänglicher Name mit Profilnamen.
    toggle.setAttribute('aria-label', t('upstreams.enable_aria').replace('{name}', p.name));
    toggle.addEventListener('click', async (e) => {
      e.stopPropagation();
      try {
        await api(`/api/agent/llm-profiles/${p.id}`, { method: 'PUT', body: JSON.stringify({ enabled: toggle.checked }) });
        loadAgentSettings();
      } catch (err) { notifyError(t('common.error') + ': ' + err.message); }
    });
    // Barrierefreiheit (Q5): aria-labels für die Icon-Buttons.
    card.querySelector('.llm-test-btn').setAttribute('aria-label', p.name + ' ' + t('settings_page.llm_profile_test'));
    card.querySelector('.llm-delete-btn').setAttribute('aria-label', p.name + ' ' + t('settings_page.llm_profile_delete'));
    card.querySelector('.llm-test-btn').addEventListener('click', async (e) => {
      e.stopPropagation();
      try {
        const res = await api(`/api/agent/llm-profiles/${p.id}/test`, { method: 'POST' });
        const steps = res.steps || [];
        const ok = steps.every(s => s.ok);
        showToast(ok ? '✓ Verbindung ok' : '✗ ' + steps.map(s => s.name + ': ' + s.detail).join('; '), !ok);
      } catch (err) { notifyError(t('common.error') + ': ' + err.message); }
    });
    // Aufklappen: Klick auf die Box klappt das Formular auf/zu
    // (wie Server-Box). Speichern-Icon im Header.
    // Barrierefreiheit (Q5): Card ist bedienbar (tabindex + Enter/Space),
    // aber NICHT role="button", da sie interaktive Kinder hat (axe: nested-interactive).
    card.setAttribute('tabindex', '0');
    card.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' || e.key === ' ' || e.key === 'Spacebar') {
        e.preventDefault();
        toggleLlmProfileForm(p, card);
      }
    });
    card.addEventListener('click', () => {
      toggleLlmProfileForm(p, card);
    });
    card.querySelector('.llm-delete-btn').addEventListener('click', async (e) => {
      e.stopPropagation();
      const ok = await showConfirm(t('settings_page.llm_delete_confirm').replace('{name}', p.name));
      if (!ok) return;
      try {
        await api(`/api/agent/llm-profiles/${p.id}`, { method: 'DELETE' });
        loadAgentSettings();
      } catch (err) { notifyError(t('common.error') + ': ' + err.message); }
    });
    list.appendChild(card);
  });
}

// Aufgeklapptes LLM-Profil: Formular inline unter der Karte
// (wie Server-Box). Edit-Button klappt auf/zu; Speichern-Icon im
// Header der Karte. Nur ein Profil kann aufgeklappt sein.
let _expandedLlm = null;
function toggleLlmProfileForm(p, card) {
  const list = document.getElementById('llm-profile-list');
  if (!list) return;
  // Alle aufgeklappten Formulare entfernen (auch das Speichern-Icon,
  // sonst verdoppelt es sich beim erneuten Aufklappen)
  list.querySelectorAll('.llm-edit-panel').forEach(el => el.remove());
  list.querySelectorAll('.tool-card.expanded').forEach(el => {
    el.classList.remove('expanded');
    el.querySelectorAll('.icon-btn.llm-save-icon').forEach(b => b.remove());
  });
  if (_expandedLlm === p.id) { _expandedLlm = null; return; }
  _expandedLlm = p.id;
  card.classList.add('expanded');
  const wrap = document.createElement('div');
  wrap.className = 'table-wrap detail-panel llm-edit-panel';
  // Barrierefreiheit (Q5): scrollbare Region per Tastatur erreichbar.
  wrap.setAttribute('tabindex', '0');
  wrap.innerHTML = buildLlmProfileFormHtml(p);
  // Speichern-Icon im Header der Karte (mit Klasse für Cleanup)
  const saveIcon = document.createElement('button');
  saveIcon.className = 'icon-btn llm-save-icon';
  saveIcon.title = t('settings_page.save');
  saveIcon.setAttribute('aria-label', t('settings_page.save'));
  saveIcon.setAttribute('data-i18n-aria', 'settings_page.save');
  saveIcon.innerHTML = iconSvg('i-save');
  saveIcon.addEventListener('click', (e) => {
    e.stopPropagation();
    saveLlmProfileForm(p, wrap);
  });
  card.appendChild(saveIcon);
  // Klicks im Formular dürfen die Karte nicht zuklappen
  wrap.addEventListener('click', (e) => e.stopPropagation());
  card.after(wrap);
}

// Inline-Edit-Formular für ein LLM-Profil (wie Server-Box).
function buildLlmProfileFormHtml(p) {
  return `
    <form class="llm-edit-form" id="llm-edit-form" autocomplete="off">
      <div class="form-row">
        <label for="llm-edit-name" data-i18n="upstreams.form_name">${escHtml(t('upstreams.form_name'))}</label>
        <input id="llm-edit-name" value="${escAttr(p.name)}" data-i18n-placeholder="settings_page.llm_placeholder_name" placeholder="${escAttr(t('settings_page.llm_placeholder_name'))}">
      </div>
      <div class="form-row">
        <label for="llm-edit-base-url" data-i18n="settings_page.llm_form_base_url">${escHtml(t('settings_page.llm_form_base_url'))}</label>
        <input id="llm-edit-base-url" value="${escAttr(p.base_url)}" placeholder="http://host:port">
      </div>
      <div class="form-row">
        <label for="llm-edit-model" data-i18n="settings_page.llm_form_model">${escHtml(t('settings_page.llm_form_model'))}</label>
        <input id="llm-edit-model" value="${escAttr(p.model)}" data-i18n-placeholder="settings_page.llm_placeholder_model" placeholder="${escAttr(t('settings_page.llm_placeholder_model'))}">
      </div>
      <div class="form-row">
        <label for="llm-edit-api-key" data-i18n="settings_page.llm_form_api_key">${escHtml(t('settings_page.llm_form_api_key'))}</label>
        <input id="llm-edit-api-key" type="password" value="" data-i18n-placeholder="${p.api_key_set ? 'upstreams.token_set' : 'upstreams.placeholder_optional'}" placeholder="${escAttr(p.api_key_set ? t('upstreams.token_set') : t('upstreams.placeholder_optional'))}">
      </div>
      <div class="form-row">
        <label for="llm-edit-timeout" data-i18n="settings_page.llm_form_timeout">${escHtml(t('settings_page.llm_form_timeout'))}</label>
        <input id="llm-edit-timeout" type="number" min="10" max="3600" value="${p.request_timeout ?? 600}">
      </div>
      <div class="form-row">
        <label for="llm-edit-temperature">Temperature:</label>
        <input id="llm-edit-temperature" type="number" min="0" max="2" step="0.05" value="${p.temperature ?? 0.7}">
      </div>
      <div class="form-row">
        <label for="llm-edit-top-p">Top-P:</label>
        <input id="llm-edit-top-p" type="number" min="0" max="1" step="0.05" value="${p.top_p ?? 0.8}">
      </div>
      <div class="form-row">
        <label for="llm-edit-top-k">Top-K:</label>
        <input id="llm-edit-top-k" type="number" min="0" max="200" value="${p.top_k ?? 20}">
      </div>
      <div class="form-row">
        <label for="llm-edit-min-p">Min-P:</label>
        <input id="llm-edit-min-p" type="number" min="0" max="1" step="0.05" value="${p.min_p ?? 0.0}">
      </div>
      <div class="form-row">
        <label for="llm-edit-presence-penalty">Presence-Penalty:</label>
        <input id="llm-edit-presence-penalty" type="number" min="-2" max="2" step="0.1" value="${p.presence_penalty ?? 1.5}">
      </div>
      <hr class="card-divider">
      <h4 class="subheading" data-i18n="settings_page.llm_section_support">${escHtml(t('settings_page.llm_section_support'))}</h4>
      <div class="form-row">
        <label for="llm-edit-support-max-steps" data-i18n="settings_page.llm_max_steps">${escHtml(t('settings_page.llm_max_steps'))}</label>
        <input id="llm-edit-support-max-steps" type="number" min="1" max="30" value="${p.support_max_steps ?? 10}">
      </div>
      <div class="form-row">
        <label for="llm-edit-support-max-tokens" data-i18n="settings_page.llm_max_tokens">${escHtml(t('settings_page.llm_max_tokens'))}</label>
        <input id="llm-edit-support-max-tokens" type="number" min="256" max="32768" value="${p.support_max_tokens ?? 4096}">
      </div>
      <div class="form-row">
        <label for="llm-edit-support-total-timeout" data-i18n="settings_page.llm_total_timeout">${escHtml(t('settings_page.llm_total_timeout'))}</label>
        <input id="llm-edit-support-total-timeout" type="number" min="10" max="1800" value="${p.support_total_timeout ?? 120}">
      </div>
      <label class="checkbox-label">
        <input type="checkbox" id="llm-edit-support-thinking" ${p.support_thinking ? 'checked' : ''}> <span data-i18n="settings_page.llm_thinking">${escHtml(t('settings_page.llm_thinking'))}</span>
      </label>
      <hr class="card-divider">
      <h4 class="subheading" data-i18n="settings_page.llm_section_optimizer">${escHtml(t('settings_page.llm_section_optimizer'))}</h4>
      <div class="form-row">
        <label for="llm-edit-optimizer-max-tokens" data-i18n="settings_page.llm_max_tokens">${escHtml(t('settings_page.llm_max_tokens'))}</label>
        <input id="llm-edit-optimizer-max-tokens" type="number" min="1024" max="131072" value="${p.optimizer_max_tokens ?? 32768}">
      </div>
      <label class="checkbox-label">
        <input type="checkbox" id="llm-edit-optimizer-thinking" ${p.optimizer_thinking ? 'checked' : ''}> <span data-i18n="settings_page.llm_thinking">${escHtml(t('settings_page.llm_thinking'))}</span>
      </label>
    </form>
  `;
}

// Speichern des Inline-Formulars (PUT /api/agent/llm-profiles/{id}).
async function saveLlmProfileForm(p, wrap) {
  const v = (id) => wrap.querySelector('#' + id);
  const payload = {
    name: v('llm-edit-name').value.trim(),
    base_url: v('llm-edit-base-url').value.trim(),
    model: v('llm-edit-model').value.trim(),
    request_timeout: parseInt(v('llm-edit-timeout').value, 10) || 600,
    temperature: parseFloat(v('llm-edit-temperature').value) || 0.7,
    top_p: parseFloat(v('llm-edit-top-p').value) || 0.8,
    top_k: parseInt(v('llm-edit-top-k').value, 10) || 20,
    min_p: parseFloat(v('llm-edit-min-p').value) || 0.0,
    presence_penalty: parseFloat(v('llm-edit-presence-penalty').value) || 1.5,
    support_max_steps: parseInt(v('llm-edit-support-max-steps').value, 10) || 10,
    support_max_tokens: parseInt(v('llm-edit-support-max-tokens').value, 10) || 4096,
    support_total_timeout: parseInt(v('llm-edit-support-total-timeout').value, 10) || 120,
    support_thinking: v('llm-edit-support-thinking').checked,
    optimizer_max_tokens: parseInt(v('llm-edit-optimizer-max-tokens').value, 10) || 32768,
    optimizer_thinking: v('llm-edit-optimizer-thinking').checked,
  };
  const key = v('llm-edit-api-key').value;
  if (key) payload.api_key = key;
  if (!payload.name) { notifyError(t('common.enter_name')); return; }
  if (!payload.model) { notifyError(t('common.enter_model')); return; }
  try {
    await api(`/api/agent/llm-profiles/${p.id}`, { method: 'PUT', body: JSON.stringify(payload) });
    notify('✓ ' + t('profiles.saved'));
    loadAgentSettings();
  } catch (e) { notifyError(t('common.error') + ': ' + e.message); }
}

// 2-Schritt-Prozess fuer LLM-Profile:
// Schritt 1: URL + optional Key -> Server-Test -> Modelle auflisten
// Schritt 2: Name, Modell (aus Server-Ergebnis vorbefüllt), Timeout
function showLlmProfileModal(profile) {
  const isNew = !profile;
  // Schritt-1-Zustand (bei Bearbeiten vorbefüllt)
  let step1 = {
    base_url: profile ? profile.base_url : '',
    api_key: '',
  };
  let probeResult = null; // {ok, models, detail}

  // Schritt 1: Server-Verbindung
  const m1 = openModal({
    title: t('settings_page.llm_profile_step1_title'),
    bodyHtml: `
      <label for="llm-p-url">${escHtml(t('settings_page.llm_profile_base_url'))}:</label>
      <input id="llm-p-url" type="text" value="${escHtml(step1.base_url)}" placeholder="http://host:8080">
      <label for="llm-p-key">${escHtml(t('settings_page.llm_profile_api_key'))} (optional):</label>
      <input id="llm-p-key" type="password" placeholder="${profile && profile.api_key_set ? '•••••••• (leer = unveraendert)' : ''}">
      <div id="llm-probe-result" class="hint-text"></div>
    `,
    buttons: [
      { label: t('settings_page.llm_profile_probe'), primary: true, onClick: async () => {
        const url = m1.dialog.querySelector('#llm-p-url').value.trim();
        const key = m1.dialog.querySelector('#llm-p-key').value;
        const resultEl = m1.dialog.querySelector('#llm-probe-result');
        if (!url) { resultEl.textContent = t('settings_page.llm_profile_probe_fail'); return; }
        resultEl.textContent = '…';
        try {
          const res = await api('/api/agent/llm-probe', {
            method: 'POST', body: JSON.stringify({ base_url: url, api_key: key }),
          });
          probeResult = res;
          step1.base_url = url;
          step1.api_key = key;
          if (res.ok) {
            resultEl.textContent = t('settings_page.llm_profile_probe_ok') + ' — ' + res.detail;
          } else {
            resultEl.textContent = t('settings_page.llm_profile_probe_fail') + ' — ' + res.detail;
          }
        } catch (e) {
          resultEl.textContent = t('settings_page.llm_profile_probe_fail') + ' — ' + e.message;
        }
      }},
      { label: t('settings_page.llm_profile_next'), primary: true, onClick: () => {
        const url = m1.dialog.querySelector('#llm-p-url').value.trim();
        if (!url) { notifyError(t('common.enter_address')); return; }
        step1.base_url = url;
        step1.api_key = m1.dialog.querySelector('#llm-p-key').value;
        m1.close(true);
        showLlmProfileStep2(profile, step1, probeResult);
      }},
      { label: t('settings_page.llm_profile_cancel'), onClick: () => m1.close(false) },
    ],
  });
}

// Schritt 2: Name, Modell (vorbefüllt aus Server-Ergebnis), Timeout,
// Verbindung + Antwortverhalten (pro Server, vorbefüllt aus Server-Defaults)
function showLlmProfileStep2(profile, step1, probeResult) {
  const models = (probeResult && probeResult.models) || [];
  const defaults = (probeResult && probeResult.defaults) || {};
  const currentModel = profile ? profile.model : (models[0] || '');
  // Defaults: Profil-Werte > Server-Defaults > Schema-Defaults
  const def = (key, fallback) => {
    if (profile && profile[key] != null) return profile[key];
    if (defaults[key] != null) return defaults[key];
    return fallback;
  };
  const m2 = openModal({
    title: t('settings_page.llm_profile_step2_title'),
    bodyHtml: `
      <label for="llm-p-name">${escHtml(t('settings_page.llm_profile_name'))}:</label>
      <input id="llm-p-name" type="text" value="${profile ? escHtml(profile.name) : ''}">
      <label for="llm-p-model">${escHtml(t('settings_page.llm_profile_model'))}:</label>
      ${models.length ? `
        <select id="llm-p-model">
          ${models.map(m => `<option value="${escHtml(m)}" ${m === currentModel ? 'selected' : ''}>${escHtml(m)}</option>`).join('')}
        </select>
      ` : `
        <input id="llm-p-model" type="text" value="${escHtml(currentModel)}" placeholder="${escHtml(t('settings_page.llm_profile_models'))}">
      `}
      <label for="llm-p-timeout">${escHtml(t('settings_page.llm_profile_timeout'))}:</label>
      <input id="llm-p-timeout" type="number" min="10" max="3600" value="${profile ? profile.request_timeout : 600}">
      <hr class="card-divider">
      <h4 class="subheading">${escHtml(t('settings_page.llm_profile_generation'))}</h4>
      <label for="llm-p-temperature">${escHtml(t('settings_page.llm_profile_temperature'))}:</label>
      <input id="llm-p-temperature" type="number" min="0" max="2" step="0.05" value="${def('temperature', 0.7)}">
      <label for="llm-p-top-p">${escHtml(t('settings_page.llm_profile_top_p'))}:</label>
      <input id="llm-p-top-p" type="number" min="0" max="1" step="0.05" value="${def('top_p', 0.8)}">
      <label for="llm-p-top-k">${escHtml(t('settings_page.llm_profile_top_k'))}:</label>
      <input id="llm-p-top-k" type="number" min="0" max="200" value="${def('top_k', 20)}">
      <label for="llm-p-min-p">${escHtml(t('settings_page.llm_profile_min_p'))}:</label>
      <input id="llm-p-min-p" type="number" min="0" max="1" step="0.05" value="${def('min_p', 0.0)}">
      <label for="llm-p-presence-penalty">${escHtml(t('settings_page.llm_profile_presence_penalty'))}:</label>
      <input id="llm-p-presence-penalty" type="number" min="-2" max="2" step="0.1" value="${def('presence_penalty', 1.5)}">
      <hr class="card-divider">
      <h4 class="subheading">${escHtml(t('settings_page.llm_profile_section_support'))}</h4>
      <label for="llm-p-support-max-steps">${escHtml(t('settings_page.llm_profile_support_max_steps'))}:</label>
      <input id="llm-p-support-max-steps" type="number" min="1" max="30" value="${def('support_max_steps', 10)}">
      <p class="hint-text">${escHtml(t('settings_page.llm_profile_support_max_steps_hint'))}</p>
      <label for="llm-p-support-max-tokens">${escHtml(t('settings_page.llm_profile_support_max_tokens'))}:</label>
      <input id="llm-p-support-max-tokens" type="number" min="256" max="32768" value="${def('support_max_tokens', 4096)}">
      <p class="hint-text">${escHtml(t('settings_page.llm_profile_support_max_tokens_hint'))}</p>
      <label for="llm-p-support-total-timeout">${escHtml(t('settings_page.llm_profile_support_total_timeout'))}:</label>
      <input id="llm-p-support-total-timeout" type="number" min="10" max="1800" value="${def('support_total_timeout', 120)}">
      <p class="hint-text">${escHtml(t('settings_page.llm_profile_support_total_timeout_hint'))}</p>
      <label class="checkbox-label" for="llm-p-support-thinking">${escHtml(t('settings_page.llm_profile_support_thinking'))}</label>
      <input id="llm-p-support-thinking" type="checkbox" ${def('support_thinking', false) ? 'checked' : ''}>
      <p class="hint-text">${escHtml(t('settings_page.llm_profile_support_thinking_hint'))}</p>
      <hr class="card-divider">
      <h4 class="subheading">${escHtml(t('settings_page.llm_profile_section_optimizer'))}</h4>
      <label for="llm-p-optimizer-max-tokens">${escHtml(t('settings_page.llm_profile_optimizer_max_tokens'))}:</label>
      <input id="llm-p-optimizer-max-tokens" type="number" min="1024" max="131072" value="${def('optimizer_max_tokens', 32768)}">
      <p class="hint-text">${escHtml(t('settings_page.llm_profile_optimizer_max_tokens_hint'))}</p>
      <label class="checkbox-label" for="llm-p-optimizer-thinking">${escHtml(t('settings_page.llm_profile_optimizer_thinking'))}</label>
      <input id="llm-p-optimizer-thinking" type="checkbox" ${def('optimizer_thinking', true) ? 'checked' : ''}>
      <p class="hint-text">${escHtml(t('settings_page.llm_profile_optimizer_thinking_hint'))}</p>
    `,
    buttons: [
      { label: t('settings_page.llm_profile_save'), primary: true, onClick: async () => {
        const payload = {
          name: m2.dialog.querySelector('#llm-p-name').value.trim(),
          base_url: step1.base_url,
          model: m2.dialog.querySelector('#llm-p-model').value.trim(),
          request_timeout: parseInt(m2.dialog.querySelector('#llm-p-timeout').value, 10) || 600,
          temperature: parseFloat(m2.dialog.querySelector('#llm-p-temperature').value) || 0.7,
          top_p: parseFloat(m2.dialog.querySelector('#llm-p-top-p').value) || 0.8,
          top_k: parseInt(m2.dialog.querySelector('#llm-p-top-k').value, 10) || 20,
          min_p: parseFloat(m2.dialog.querySelector('#llm-p-min-p').value) || 0.0,
          presence_penalty: parseFloat(m2.dialog.querySelector('#llm-p-presence-penalty').value) || 1.5,
          support_max_steps: parseInt(m2.dialog.querySelector('#llm-p-support-max-steps').value, 10) || 10,
          support_max_tokens: parseInt(m2.dialog.querySelector('#llm-p-support-max-tokens').value, 10) || 4096,
          support_total_timeout: parseInt(m2.dialog.querySelector('#llm-p-support-total-timeout').value, 10) || 120,
          support_thinking: m2.dialog.querySelector('#llm-p-support-thinking').checked,
          optimizer_max_tokens: parseInt(m2.dialog.querySelector('#llm-p-optimizer-max-tokens').value, 10) || 32768,
          optimizer_thinking: m2.dialog.querySelector('#llm-p-optimizer-thinking').checked,
        };
        if (step1.api_key) payload.api_key = step1.api_key;
        if (!payload.name) { notifyError(t('common.enter_name')); return; }
        if (!payload.model) { notifyError(t('common.enter_model')); return; }
        try {
          if (profile) {
            await api(`/api/agent/llm-profiles/${profile.id}`, { method: 'PUT', body: JSON.stringify(payload) });
          } else {
            await api('/api/agent/llm-profiles', { method: 'POST', body: JSON.stringify(payload) });
          }
          m2.close(true);
          loadAgentSettings();
          notify('✓ ' + t('profiles.saved'));
        } catch (e) { notifyError(t('common.error') + ': ' + e.message); }
      }},
      { label: t('settings_page.llm_profile_back'), onClick: () => {
        m2.close(false);
        showLlmProfileModal(profile);
      }},
      { label: t('settings_page.llm_profile_cancel'), onClick: () => m2.close(false) },
    ],
  });
}
