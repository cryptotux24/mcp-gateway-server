// =========================================================================
// Agent/LLM: Assistent-Formular, LLM-Profile, Skills, Agent-Settings (C2-Modularisierung von app.js — reine Code-Verschiebung).
// =========================================================================

// System → Assistent: Support-Formular + Hinweis ohne LLM-Profil
function renderSystemAssistentForm() {
  const container = document.getElementById('system-assistent-form');
  if (!container) return;
  container.innerHTML = '';
  // Support-Felder aus dem Schema (Gruppe "support")
  const schema = (_agentSchema || []).find(g => g.id === 'support');
  if (schema) {
    const section = document.createElement('div');
    section.className = 'settings-section';
    section.innerHTML = `<div class="card-header"><h3></h3></div><div class="card-body"></div>`;
    section.querySelector('h3').textContent = schema.title;
    // Speichern-Button als Icon INS card-header (rechte Seite, wie Gateway)
    const headerBtn = document.createElement('button');
    headerBtn.className = 'icon-btn';
    headerBtn.id = 'save-support-btn';
    headerBtn.title = t('settings_page.save');
    headerBtn.setAttribute('aria-label', t('settings_page.save'));
    headerBtn.setAttribute('data-i18n-aria', 'settings_page.save');
    headerBtn.innerHTML = iconSvg('i-save');
    headerBtn.addEventListener('click', saveAgentSettings);
    section.querySelector('.card-header').appendChild(headerBtn);
    const body = section.querySelector('.card-body');
    schema.fields.forEach(f => {
      const table = document.createElement('table');
      table.className = 'form-table';
      const val = _agentValues ? _agentValues[f.key] : f.default;
      let input;
      if (f.type === 'bool') {
        input = document.createElement('input');
        input.type = 'checkbox';
        input.checked = !!val;
      } else if (f.type === 'text') {
        input = document.createElement('textarea');
        input.value = val != null ? val : '';
        input.rows = 10;
        input.className = 'form-textarea';
      } else if (f.type === 'str' && f.options) {
        input = document.createElement('select');
        f.options.forEach(opt => {
          const option = document.createElement('option');
          option.value = opt;
          option.textContent = opt === 'content' ? 'Inhaltsbereich' : 'Rechte Spalte';
          if (opt === val) option.selected = true;
          input.appendChild(option);
        });
      } else {
        input = document.createElement('input');
        input.type = f.type === 'int' || f.type === 'float' ? 'number' : 'text';
        input.value = val != null ? val : '';
      }
      input.id = 'agent-field-' + f.key;
      const row1 = document.createElement('tr');
      const labelCell = document.createElement('td');
      const label = document.createElement('label');
      label.textContent = f.label;
      label.setAttribute('for', input.id);
      labelCell.appendChild(label);
      labelCell.className = 'form-label-cell';
      const inputCell = document.createElement('td');
      inputCell.appendChild(input);
      inputCell.className = 'form-input-cell';
      input.className = 'form-input';
      if (f.type === 'bool') {
        inputCell.className = 'form-input-cell checkbox-cell';
        input.className = 'form-checkbox';
      }
      row1.appendChild(labelCell);
      row1.appendChild(inputCell);
      const row2 = document.createElement('tr');
      const emptyCell = document.createElement('td');
      emptyCell.className = 'form-empty-cell';
      const hintCell = document.createElement('td');
      hintCell.className = 'form-hint-cell';
      if (f.hint) {
        const hint = document.createElement('p');
        hint.className = 'hint-text';
        hint.textContent = f.hint;
        hintCell.appendChild(hint);
      }
      row2.appendChild(emptyCell);
      row2.appendChild(hintCell);
      table.appendChild(row1);
      table.appendChild(row2);
      body.appendChild(table);
    });
    // Modell-Auswahl für den Support (pro Box im Assistente-Tab)
    const modelTable = document.createElement('table');
    modelTable.className = 'form-table';
    const mRow1 = document.createElement('tr');
    const mLabelCell = document.createElement('td');
    const mLabel = document.createElement('label');
    mLabel.textContent = t('settings_page.support_model');
    mLabel.setAttribute('for', 'model-support_profile_id');
    mLabelCell.appendChild(mLabel);
    mLabelCell.className = 'form-label-cell';
    const mInputCell = document.createElement('td');
    const mSelect = document.createElement('select');
    mSelect.id = 'model-support_profile_id';
    const mEmpty = document.createElement('option');
    mEmpty.value = '';
    mEmpty.textContent = '— —';
    mSelect.appendChild(mEmpty);
    _llmProfiles.filter(p => p.enabled).forEach(p => {
      const opt = document.createElement('option');
      opt.value = p.id;
      opt.textContent = `${p.name} (${p.model})`;
      mSelect.appendChild(opt);
    });
    mSelect.value = _agentValues && _agentValues.support_profile_id != null ? String(_agentValues.support_profile_id) : '';
    mInputCell.appendChild(mSelect);
    mInputCell.className = 'form-input-cell';
    mRow1.appendChild(mLabelCell);
    mRow1.appendChild(mInputCell);
    const mRow2 = document.createElement('tr');
    const mEmptyCell = document.createElement('td');
    mEmptyCell.className = 'form-empty-cell';
    const mHintCell = document.createElement('td');
    mHintCell.className = 'form-hint-cell';
    const mHint = document.createElement('p');
    mHint.className = 'hint-text';
    mHint.textContent = t('settings_page.support_model_hint');
    mHintCell.appendChild(mHint);
    mRow2.appendChild(mEmptyCell);
    mRow2.appendChild(mHintCell);
    modelTable.appendChild(mRow1);
    modelTable.appendChild(mRow2);
    body.appendChild(modelTable);
    container.appendChild(section);
  }
}

// System → Assistent-Formular initial rendern (nach loadAgentSettings)

// Statistik-Seiten neu rendern (nach loadStats)

// =========================================================================
// Agent-Settings (LLM-Profile, primaeres/sekundaeres Modell, Fallback)
// =========================================================================
// var statt let: diese Variablen werden von Funktionen aufgerufen, die
// vor dieser Stelle definiert sind (activateTab, applyChatVisibility,
// chatAllowed, ...). Ein "let" würde einen TDZ-Fehler werfen
// ("can't access lexical declaration before initialization"), wenn
// activateTab('chat') oder applyChatVisibility() vor der let-Zeile
// ausgefuehrt wird. var ist hier absichtlich gewaehlt.
var _llmProfiles = [];
var _agentValues = null;
var _agentSchema = [];
var _skills = [];

async function loadAgentSettings() {
  try {
    const [profRes, setRes, skillsRes] = await Promise.all([
      api('/api/agent/llm-profiles'),
      api('/api/agent/settings'),
      api('/api/skills').catch(() => ({ skills: [] })),
    ]);
    _llmProfiles = profRes.profiles || [];
    _agentValues = setRes.values || {};
    _agentSchema = setRes.schema || [];
    _skills = skillsRes.skills || [];
    renderLlmProfiles();
    renderSkills();
    renderModelSelection();
    renderSystemAssistentForm();
    renderAgentSettingsForm(_agentSchema);
    renderNavProfiles();
    renderNavProfilePages();
    updateHomeStepStatus();
    // Aktive Profil-Seite nach dem Re-Render wieder aktivieren
    // (renderNavProfilePages ersetzt die Seiten und verliert damit
    // den active-Zustand).
    try {
      const saved = localStorage.getItem('activeTab');
      if (saved && (saved.startsWith('navprofile:') || saved.startsWith('stats:'))) {
        const name = saved.split(':')[1];
        if (_navProfiles.some(p => p.name === name)) activateTab(saved);
      }
    } catch (e) { /* ignorieren */ }
    updateHomeHints();
    // Chat-Sichtbarkeit aktualisieren (Flags koennen geaendert worden sein)
    applyChatVisibility();
    // Startseite neu rendern (Assistant/Optimizer-Status jetzt verfügbar)
    if (_allUpstreams && _allUpstreams.length) renderHomeServerList(_allUpstreams);
    // Optimizer-Sichtbarkeit aktualisieren
    applyOptimizerVisibility();
    // Optimizer-Konfiguration laden
    loadOptimizerConfig();
  } catch (e) {
    notifyError(t('common.error') + ': ' + e.message);
  }
}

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

// Skills-Liste (gleiches Listenlayout wie die LLM-Profile):
// Karte pro Skill mit Name, Beschreibung, Modi + Aufklappen für Details.
function renderSkills() {
  const list = document.getElementById('skills-list');
  if (!list) return;
  list.innerHTML = '';
  if (!_skills.length) {
    list.innerHTML = `<p class="small-text">${escHtml(t('settings_page.no_skills'))}</p>`;
    return;
  }
  _skills.forEach(s => {
    const card = document.createElement('div');
    card.className = 'tool-card';
    card.innerHTML = `
      <span class="tool-icon">${iconSvg('i-prompt')}</span>
      <span class="tool-name"></span>
      <span class="count-muted skill-modes"></span>
      <button class="icon-btn skill-delete-btn" title="${escHtml(t('settings_page.skill_delete'))}" aria-label="${escHtml(t('settings_page.skill_delete'))}">
        ${iconSvg('i-trash')}
      </button>
    `;
    card.querySelector('.tool-name').textContent = s.name;
    const modes = card.querySelector('.skill-modes');
    modes.textContent = (s.modes || []).join(', ');
    card.title = s.description || '';
    // Aufklappen: Klick auf die Karte zeigt Details (wie LLM-Profile)
    // Barrierefreiheit (Q5): Card ist bedienbar (tabindex + Enter/Space),
    // aber NICHT role="button", da sie interaktive Kinder hat (axe: nested-interactive).
    card.setAttribute('tabindex', '0');
    card.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' || e.key === ' ' || e.key === 'Spacebar') {
        e.preventDefault();
        toggleSkillDetail(s, card);
      }
    });
    card.addEventListener('click', () => {
      toggleSkillDetail(s, card);
    });
    card.querySelector('.skill-delete-btn').addEventListener('click', async (e) => {
      e.stopPropagation();
      const ok = await showConfirm(t('settings_page.skill_delete_confirm').replace('{name}', s.name));
      if (!ok) return;
      try {
        await api('/api/skills/' + encodeURIComponent(s.name), { method: 'DELETE' });
        await loadAgentSettings();
        notify('✓ ' + t('settings_page.skill_deleted'));
      } catch (err) { notifyError(t('common.error') + ': ' + err.message); }
    });
    list.appendChild(card);
  });
}

// Aufgeklapptes Skill: Detail-Panel inline unter der Karte
let _expandedSkill = null;
function toggleSkillDetail(s, card) {
  const list = document.getElementById('skills-list');
  if (!list) return;
  list.querySelectorAll('.skill-detail-panel').forEach(el => el.remove());
  list.querySelectorAll('.tool-card.expanded').forEach(el => {
    el.classList.remove('expanded');
  });
  if (_expandedSkill === s.name) { _expandedSkill = null; return; }
  _expandedSkill = s.name;
  card.classList.add('expanded');
  const wrap = document.createElement('div');
  wrap.className = 'table-wrap detail-panel skill-detail-panel';
  // Barrierefreiheit (Q5): scrollbare Region per Tastatur erreichbar.
  wrap.setAttribute('tabindex', '0');
  // Barrierefreiheit (Q5): Beschriftungen ohne Steuerelement sind
  // gewöhnliche spans (kein <label> ohne for-Bezug).
  wrap.innerHTML = `
    <div class="form-row">
      <span class="form-row-label">${escHtml(t('settings_page.skill_description'))}:</span>
      <span class="skill-desc-text"></span>
    </div>
    <div class="form-row">
      <span class="form-row-label">${escHtml(t('settings_page.skill_version'))}:</span>
      <span class="skill-version-text"></span>
    </div>
    <div class="form-row">
      <span class="form-row-label">${escHtml(t('settings_page.skill_files'))}:</span>
      <span class="skill-files-text"></span>
    </div>
    <div class="form-row">
      <span class="form-row-label">${escHtml(t('settings_page.skill_body'))}:</span>
      <pre class="skill-body-text" tabindex="0" role="region" aria-label="${escAttr(t('settings_page.skill_body'))}"></pre>
    </div>
  `;
  wrap.querySelector('.skill-desc-text').textContent = s.description || '—';
  wrap.querySelector('.skill-version-text').textContent = s.version || '—';
  wrap.querySelector('.skill-files-text').textContent = (s.files || []).join(', ') || '—';
  // Body (SKILL.md-Inhalt) nachladen
  api('/api/skills/' + encodeURIComponent(s.name)).then(d => {
    wrap.querySelector('.skill-body-text').textContent = d.body || '—';
  }).catch(() => {
    wrap.querySelector('.skill-body-text').textContent = '—';
  });
  wrap.addEventListener('click', (e) => e.stopPropagation());
  card.after(wrap);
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

// Kurzfassung der Limits eines Profils fuer die Profilliste.
// Strukturiert (Badge-Elemente) statt nur als Text — die Werte werden
// als Labels/Badges gerendert, damit sie in der LLM-Konfiguration
// sichtbar sind (nicht nur als Fließtext). Jeder Badge ist ein
// Button, der das Edit-Formular des Profils öffnet (konfigurierbar).

function renderModelSelection() {
  const container = document.getElementById('model-selection-container');
  if (!container) return;
  container.innerHTML = '';
  
  const fields = [
    { key: 'primary_profile_id', label: t('settings_page.primary_model'), type: 'select', value: _agentValues.primary_profile_id },
    { key: 'secondary_profile_id', label: t('settings_page.secondary_model'), type: 'select', value: _agentValues.secondary_profile_id },
    { key: 'fallback_enabled', label: t('settings_page.fallback'), type: 'checkbox', value: _agentValues.fallback_enabled }
  ];
  
  fields.forEach(f => {
    const table = document.createElement('table');
    table.className = 'form-table';
    
    // Zeile 1: LABEL | FELD
    const row1 = document.createElement('tr');
    const labelCell = document.createElement('td');
    const label = document.createElement('label');
    label.textContent = f.label;
    label.setAttribute('for', 'model-' + f.key);
    labelCell.appendChild(label);
    labelCell.className = 'form-label-cell';
    
    const inputCell = document.createElement('td');
    let input;
    if (f.type === 'select') {
      input = document.createElement('select');
      input.id = 'model-' + f.key;
      const empty = document.createElement('option');
      empty.value = '';
      empty.textContent = '— —';
      input.appendChild(empty);
      _llmProfiles.filter(p => p.enabled).forEach(p => {
        const opt = document.createElement('option');
        opt.value = p.id;
        opt.textContent = `${p.name} (${p.model})`;
        input.appendChild(opt);
      });
      input.value = f.value != null ? String(f.value) : '';
    } else {
      input = document.createElement('input');
      input.type = 'checkbox';
      input.id = 'model-' + f.key;
      input.checked = !!f.value;
      inputCell.className = 'form-input-cell checkbox-cell';
      input.className = 'form-checkbox';
    }
    inputCell.appendChild(input);
    if (!inputCell.className) inputCell.className = 'form-input-cell';
    
    row1.appendChild(labelCell);
    row1.appendChild(inputCell);
    
    // Zeile 2: LEER | HILFETEXT (Hinweis beim Fallback: die Limits des
    // sekundären Modells gelten zusätzlich; im ungünstigsten Fall
    // addieren sich die Zeitlimits.)
    const row2 = document.createElement('tr');
    const emptyCell = document.createElement('td');
    emptyCell.className = 'form-empty-cell';
    
    const hintCell = document.createElement('td');
    hintCell.className = 'form-hint-cell';
    if (f.key === 'fallback_enabled') {
      const hint = document.createElement('p');
      hint.className = 'hint-text';
      hint.textContent = t('settings_page.fallback_hint');
      hintCell.appendChild(hint);
    }
    
    row2.appendChild(emptyCell);
    row2.appendChild(hintCell);
    
    table.appendChild(row1);
    table.appendChild(row2);
    container.appendChild(table);
  });
}

// Rendert die Agent-Settings-Formular-Gruppen. Die Optimierer-Gruppe
// wird als eigene Box INS Assistente-Tab integriert
// (#system-assistent-form, nach der Support-Gruppe). Die
// Support-Gruppe wird über renderSystemAssistentForm() gerendert;
// die privacy-Gruppe entfällt (altes Container-Element existiert nicht mehr).
function renderAgentSettingsForm(schema) {
  const container = document.getElementById('system-assistent-form');
  if (!container) return;
  // Alte Optimizer-Box entfernen (bei erneutem Render)
  const old = document.getElementById('agent-settings-form-optimizer');
  if (old) old.remove();
  schema.forEach(group => {
    if (group.id !== 'optimizer') return;
    const section = document.createElement('div');
    section.className = 'settings-section';
    section.id = 'agent-settings-form-optimizer';
    section.innerHTML = `
      <div class="card-header"><h3></h3></div>
      <div class="card-body"></div>
    `;
    section.querySelector('h3').textContent = group.title;
    const body = section.querySelector('.card-body');
    // Limits werden je Modell eingestellt: Hinweis mit Link zum Reiter LLM.
    const note = document.createElement('p');
    note.className = 'hint-text limits-per-model-note';
    note.textContent = t('settings_page.limits_per_model_hint');
    const link = document.createElement('a');
    link.href = '#';
    link.className = 'limits-per-model-link';
    link.textContent = t('settings_page.limits_per_model_link');
    link.addEventListener('click', (e) => {
      e.preventDefault();
      activateSystemSubpage('system-llm');
    });
    note.appendChild(document.createTextNode(' '));
    note.appendChild(link);
    body.appendChild(note);
    group.fields.forEach(f => {
      const table = document.createElement('table');
      table.className = 'form-table';
      
      const val = _agentValues ? _agentValues[f.key] : f.default;
      let input;
      if (f.type === 'bool') {
        input = document.createElement('input');
        input.type = 'checkbox';
        input.checked = !!val;
        // "Optimierer aktivieren" bleibt disabled, solange der Assistent
        // ausgeschaltet ist (der Optimierer läuft im Chat).
        if (f.key === 'optimizer_enabled' && !(_agentValues && _agentValues.support_enabled)) {
          input.disabled = true;
        }
      } else if (f.type === 'secret') {
        input = document.createElement('input');
        input.type = 'password';
        input.placeholder = _agentValues && _agentValues.api_key_set ? '••••••••' : '';
      } else if (f.type === 'text') {
        input = document.createElement('textarea');
        input.value = val != null ? val : '';
        input.rows = 10;
        input.className = 'form-textarea';
      } else if (f.type === 'str' && f.options) {
        input = document.createElement('select');
        f.options.forEach(opt => {
          const option = document.createElement('option');
          option.value = opt;
          option.textContent = opt === 'content' ? 'Inhaltsbereich' : 'Rechte Spalte';
          if (opt === val) option.selected = true;
          input.appendChild(option);
        });
      } else {
        input = document.createElement('input');
        input.type = f.type === 'int' || f.type === 'float' ? 'number' : 'text';
        if (f.min != null) input.min = f.min;
        if (f.max != null) input.max = f.max;
        if (f.step != null) input.step = f.step;
        input.value = val != null ? val : '';
      }
      input.id = 'agent-field-' + f.key;
      
      // Zeile 1: LABEL | FELD
      const row1 = document.createElement('tr');
      const labelCell = document.createElement('td');
      const label = document.createElement('label');
      label.textContent = f.label;
      label.setAttribute('for', input.id);
      labelCell.appendChild(label);
      labelCell.className = 'form-label-cell';
      
      const inputCell = document.createElement('td');
      inputCell.appendChild(input);
      inputCell.className = 'form-input-cell';
      
      // Input-Felder sollen gleiche Breite haben
      input.className = 'form-input';
      
      // Checkboxen am linken Rand ihrer Spalte
      if (f.type === 'bool') {
        inputCell.className = 'form-input-cell checkbox-cell';
        input.className = 'form-checkbox';
      }
      
      row1.appendChild(labelCell);
      row1.appendChild(inputCell);
      
      // Zeile 2: LEER | HILFETEXT
      const row2 = document.createElement('tr');
      const emptyCell = document.createElement('td');
      emptyCell.className = 'form-empty-cell';
      
      const hintCell = document.createElement('td');
      hintCell.className = 'form-hint-cell';
      if (f.hint) {
        const hint = document.createElement('p');
        hint.className = 'hint-text';
        hint.textContent = f.hint;
        hintCell.appendChild(hint);
      }
      // Hinweis, warum der Optimierer-Schalter disabled ist
      if (f.key === 'optimizer_enabled' && !(_agentValues && _agentValues.support_enabled)) {
        const hint = document.createElement('p');
        hint.className = 'hint-text';
        hint.textContent = t('settings_page.optimizer_disabled_hint');
        hintCell.appendChild(hint);
      }
      
      row2.appendChild(emptyCell);
      row2.appendChild(hintCell);
      
      table.appendChild(row1);
      table.appendChild(row2);
      body.appendChild(table);
    });
    // Modell-Auswahl für den Optimizer (pro Box im Assistente-Tab)
    const modelTable = document.createElement('table');
    modelTable.className = 'form-table';
    const mRow1 = document.createElement('tr');
    const mLabelCell = document.createElement('td');
    const mLabel = document.createElement('label');
    mLabel.textContent = t('settings_page.optimizer_model');
    mLabel.setAttribute('for', 'model-optimizer_profile_id');
    mLabelCell.appendChild(mLabel);
    mLabelCell.className = 'form-label-cell';
    const mInputCell = document.createElement('td');
    const mSelect = document.createElement('select');
    mSelect.id = 'model-optimizer_profile_id';
    const mEmpty = document.createElement('option');
    mEmpty.value = '';
    mEmpty.textContent = '— —';
    mSelect.appendChild(mEmpty);
    _llmProfiles.filter(p => p.enabled).forEach(p => {
      const opt = document.createElement('option');
      opt.value = p.id;
      opt.textContent = `${p.name} (${p.model})`;
      mSelect.appendChild(opt);
    });
    mSelect.value = _agentValues && _agentValues.optimizer_profile_id != null ? String(_agentValues.optimizer_profile_id) : '';
    mInputCell.appendChild(mSelect);
    mInputCell.className = 'form-input-cell';
    mRow1.appendChild(mLabelCell);
    mRow1.appendChild(mInputCell);
    const mRow2 = document.createElement('tr');
    const mEmptyCell = document.createElement('td');
    mEmptyCell.className = 'form-empty-cell';
    const mHintCell = document.createElement('td');
    mHintCell.className = 'form-hint-cell';
    const mHint = document.createElement('p');
    mHint.className = 'hint-text';
    mHint.textContent = t('settings_page.optimizer_model_hint');
    mHintCell.appendChild(mHint);
    mRow2.appendChild(mEmptyCell);
    mRow2.appendChild(mHintCell);
    modelTable.appendChild(mRow1);
    modelTable.appendChild(mRow2);
    body.appendChild(modelTable);
    container.appendChild(section);
  });
}

async function saveAgentSettings() {
  const payload = {};
  document.querySelectorAll('[id^="agent-field-"]').forEach(input => {
    const key = input.id.replace('agent-field-', '');
    if (input.type === 'checkbox') payload[key] = input.checked;
    else if (input.type === 'password') {
      if (input.value) payload[key] = input.value;
    } else if (input.value !== '') payload[key] = input.value;
  });
  const primary = document.getElementById('model-primary_profile_id');
  const secondary = document.getElementById('model-secondary_profile_id');
  const fallback = document.getElementById('model-fallback_enabled');
  const support = document.getElementById('model-support_profile_id');
  const optimizer = document.getElementById('model-optimizer_profile_id');
  payload.primary_profile_id = primary && primary.value ? parseInt(primary.value, 10) : null;
  payload.secondary_profile_id = secondary && secondary.value ? parseInt(secondary.value, 10) : null;
  payload.fallback_enabled = !!(fallback && fallback.checked);
  payload.support_profile_id = support && support.value ? parseInt(support.value, 10) : null;
  payload.optimizer_profile_id = optimizer && optimizer.value ? parseInt(optimizer.value, 10) : null;
  try {
    await api('/api/agent/settings', { method: 'PUT', body: JSON.stringify(payload) });
    notify('✓ ' + t('settings_page.agent_settings_saved'));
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

// Agent-Buttons verdrahten (null-sicher)
const _saveAgentBtn = document.getElementById('save-agent-settings-btn');
if (_saveAgentBtn) _saveAgentBtn.addEventListener('click', saveAgentSettings);
const _addLlmBtn = document.getElementById('add-llm-profile-btn');
if (_addLlmBtn) _addLlmBtn.addEventListener('click', () => showLlmProfileModal(null));
// System → Tool-Server: Neuen Toolserver anlegen (Modal)
const _addUpBtn = document.getElementById('add-upstream-btn');
if (_addUpBtn) _addUpBtn.addEventListener('click', () => showAddModal());
