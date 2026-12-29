// =========================================================================
// Agent-Skills: Skills-Liste und Detail-Panel
// (T8-Aufteilung von agent-llm.js — reine Code-Verschiebung).
// =========================================================================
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

