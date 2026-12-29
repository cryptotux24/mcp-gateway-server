// =========================================================================
// Nav-Profile Listen: Tools, Prompts, Resources, Overrides, Proposals, Logs (C2-Modularisierung von app.js — reine Code-Verschiebung).
// =========================================================================
// Aufgeklapptes Tool in der Profil-Tools-Liste (wie System-Toolserver)
let _expandedNavpTool = null;

function renderNavProfileTools(name, np) {
  const list = document.getElementById('navp-tools-list-' + name);
  if (!list) return;
  list.innerHTML = '';
  // Tool-Liste im tool-list-Container (gap zwischen den Boxen)
  list.className = 'tool-list';
  let allTools = [];
  (_allUpstreams || []).filter(u => np.upstreams.includes(u.name)).forEach(u => {
    u.tools.forEach(t => allTools.push({ ...t, server: u.name }));
  });
  const q = _navpSearch('tools');
  if (q) allTools = allTools.filter(t => t.name.toLowerCase().includes(q));
  const srvFilter = _navpServerFilter(name);
  if (srvFilter) allTools = allTools.filter(t => t.server === srvFilter);
  allTools.sort((a, b) => a.name.localeCompare(b.name));
  // Pagination (wie System -> Tool-Server)
  const total = allTools.length;
  const totalPages = Math.ceil(total / _navpToolsPerPage) || 1;
  if (_navpToolsPage > totalPages) _navpToolsPage = totalPages;
  const start = (_navpToolsPage - 1) * _navpToolsPerPage;
  const pageItems = allTools.slice(start, start + _navpToolsPerPage);
  const states = np.tool_states || {};
  pageItems.forEach(tool => {
    const key = tool.server + ':' + tool.name;
    const state = states[key] || 'active';
    const expanded = _expandedNavpTool === key;
    const card = document.createElement('div');
    card.className = 'tool-card';
    if (expanded) card.classList.add('expanded');
    card.innerHTML = `
      <span class="tool-icon">${iconSvg('i-tool')}</span>
      <span class="tool-name"></span>
      <span class="badge-transport"></span>
      <label class="switch" data-i18n-title="upstreams.enable_disable" title="${escHtml(t('upstreams.enable_disable'))}">
        <input type="checkbox" class="navp-tool-toggle" ${state !== 'disabled' ? 'checked' : ''} data-i18n-aria="upstreams.tool_active_aria" data-i18n-aria-tool="${escAttr(tool.name)}" data-i18n-aria-server="${escAttr(tool.server)}" aria-label="${escAttr(t('upstreams.tool_active_aria').replace('{tool}', tool.name).replace('{server}', tool.server))}">
        <span class="switch-slider"></span>
      </label>
      <label class="switch" data-i18n-title="upstreams.search_only" title="${escHtml(t('upstreams.search_only'))}">
        <input type="checkbox" class="navp-tool-search-toggle" ${state === 'search' ? 'checked' : ''} data-i18n-aria="upstreams.tool_search_aria" data-i18n-aria-tool="${escAttr(tool.name)}" data-i18n-aria-server="${escAttr(tool.server)}" aria-label="${escAttr(t('upstreams.tool_search_aria').replace('{tool}', tool.name).replace('{server}', tool.server))}">
        <span class="switch-slider"></span>
      </label>
    `;
    card.querySelector('.tool-name').textContent = tool.name;
    card.querySelector('.badge-transport').textContent = tool.server;
    // Direkter Tool-Toggle: aktiv (checked) / deaktiviert
    const toggle = card.querySelector('.navp-tool-toggle');
    // Barrierefreiheit (Q5): zugänglicher Name mit Tool- und Servernamen
    // (aria-label steht bereits im Markup; hier nur konsistent halten).
    toggle.setAttribute('aria-label', t('upstreams.tool_active_aria').replace('{tool}', tool.name).replace('{server}', tool.server));
    toggle.addEventListener('click', async (e) => {
      e.stopPropagation();
      const current = _navProfileByName(name);
      if (!current) return;
      const newStates = { ...(current.tool_states || {}) };
      newStates[key] = toggle.checked ? 'active' : 'disabled';
      try {
        await api('/api/nav-profiles/' + encodeURIComponent(name), {
          method: 'PUT',
          body: JSON.stringify({
            upstreams: current.upstreams,
            chat_profile_id: current.chat_profile_id,
            analysis_profile_id: current.analysis_profile_id,
            tool_states: newStates,
            icon: current.icon,
            system_prompt: current.system_prompt,
            skill_server: current.skill_server,
          }),
        });
        await loadNavProfiles();
      } catch (err) { notifyError(t('common.error') + ': ' + err.message); }
    });
    // 2. Toggle: nur über Suche verfügbar (search_only)
    const searchToggle = card.querySelector('.navp-tool-search-toggle');
    // Barrierefreiheit (Q5): zugänglicher Name mit Tool- und Servernamen
    // (aria-label steht bereits im Markup; hier nur konsistent halten).
    searchToggle.setAttribute('aria-label', t('upstreams.tool_search_aria').replace('{tool}', tool.name).replace('{server}', tool.server));
    searchToggle.addEventListener('click', async (e) => {
      e.stopPropagation();
      const current = _navProfileByName(name);
      if (!current) return;
      const newStates = { ...(current.tool_states || {}) };
      newStates[key] = searchToggle.checked ? 'search' : 'active';
      try {
        await api('/api/nav-profiles/' + encodeURIComponent(name), {
          method: 'PUT',
          body: JSON.stringify({
            upstreams: current.upstreams,
            chat_profile_id: current.chat_profile_id,
            analysis_profile_id: current.analysis_profile_id,
            tool_states: newStates,
            icon: current.icon,
            system_prompt: current.system_prompt,
            skill_server: current.skill_server,
          }),
        });
        await loadNavProfiles();
      } catch (err) { notifyError(t('common.error') + ': ' + err.message); }
    });
    // Klick auf die Box klappt das Tool auf/zu (Details: description, schema).
    // Toggles (label.switch) und ihre Inputs sind ausgeschlossen — sonst
    // würde ein Toggle-Klick zusätzlich die Box auf-/zuklappen.
    // Barrierefreiheit (Q5): Card ist bedienbar (tabindex + Enter/Space),
    // aber NICHT role="button", da sie interaktive Kinder hat (axe: nested-interactive).
    card.setAttribute('tabindex', '0');
    card.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' || e.key === ' ' || e.key === 'Spacebar') {
        e.preventDefault();
        if (e.target.closest('.switch') || e.target.closest('input')) return;
        _expandedNavpTool = (_expandedNavpTool === key) ? null : key;
        renderNavProfileTools(name, np);
      }
    });
    card.addEventListener('click', (e) => {
      if (e.target.closest('.switch') || e.target.closest('input')) return;
      _expandedNavpTool = (_expandedNavpTool === key) ? null : key;
      renderNavProfileTools(name, np);
    });
    list.appendChild(card);
    // Aufgeklappt: Detail-Bereich (description + schema)
    if (expanded) {
      const detail = document.createElement('div');
      detail.className = 'tool-expanded-detail';
      const desc = tool.description || '';
      const schema = tool.schema ? JSON.stringify(tool.schema, null, 2) : '';
      detail.innerHTML = `
        ${desc ? `<div class="tool-detail-kv"><strong data-i18n="upstreams.description_label">${escHtml(t('upstreams.description_label'))}</strong> ${escHtml(desc)}</div>` : ''}
        ${schema ? `<pre class="tool-detail-schema">${escHtml(schema)}</pre>` : ''}
      `;
      detail.addEventListener('click', (e) => e.stopPropagation());
      list.appendChild(detail);
    }
  });
  if (!allTools.length) list.innerHTML = `<p class="small-text">${escHtml(t('nav_profile.no_upstreams'))}</p>`;
  // Pagination-Container (wie System -> Tool-Server)
  const pagContainer = document.getElementById('navp-tools-pagination-' + name);
  if (pagContainer) {
    renderPagination(pagContainer, total, _navpToolsPage, _navpToolsPerPage, (p) => {
      _navpToolsPage = p;
      renderNavProfileTools(name, np);
    }, (n) => {
      _navpToolsPerPage = n;
      _navpToolsPage = 1;
      renderNavProfileTools(name, np);
    });
  }
}

function renderNavProfilePrompts(name, np) {
  const list = document.getElementById('navp-prompts-list-' + name);
  if (!list) return;
  list.innerHTML = '';
  let items = (_promptsData.prompts || []).filter(p => np.upstreams.includes(p.server));
  const q = _navpSearch('prompts');
  if (q) items = items.filter(p => (p.name || '').toLowerCase().includes(q) || (p.description || '').toLowerCase().includes(q));
  const srvFilter = _navpServerFilter(name);
  if (srvFilter) items = items.filter(p => p.server === srvFilter);
  items.sort((a, b) => a.name.localeCompare(b.name));
  // Pagination (wie System -> Tool-Server)
  const total = items.length;
  const totalPages = Math.ceil(total / _navpPromptsPerPage) || 1;
  if (_navpPromptsPage > totalPages) _navpPromptsPage = totalPages;
  const start = (_navpPromptsPage - 1) * _navpPromptsPerPage;
  const pageItems = items.slice(start, start + _navpPromptsPerPage);
  pageItems.forEach(p => {
    const card = document.createElement('div');
    card.className = 'tool-card';
    card.innerHTML = `<span class="tool-icon">${iconSvg('i-prompt')}</span><span class="tool-name"></span><span class="badge-transport"></span>`;
    card.querySelector('.tool-name').textContent = p.name;
    card.querySelector('.badge-transport').textContent = p.server;
    // Barrierefreiheit (Q5): role="button" + tabindex + Enter/Space.
    makeKeyboardClickable(card, () => {});
    list.appendChild(card);
  });
  if (!items.length) list.innerHTML = '<p class="small-text">' + escHtml(t('lists.no_prompts')) + '</p>';
  // Pagination-Container (wie System -> Tool-Server)
  const pagContainer = document.getElementById('navp-prompts-pagination-' + name);
  if (pagContainer) {
    renderPagination(pagContainer, total, _navpPromptsPage, _navpPromptsPerPage, (p) => {
      _navpPromptsPage = p;
      renderNavProfilePrompts(name, np);
    }, (n) => {
      _navpPromptsPerPage = n;
      _navpPromptsPage = 1;
      renderNavProfilePrompts(name, np);
    });
  }
}

function renderNavProfileResources(name, np) {
  const list = document.getElementById('navp-resources-list-' + name);
  if (!list) return;
  list.innerHTML = '';
  let items = (_promptsData.resources || []).filter(r => np.upstreams.includes(r.server));
  const q = _navpSearch('resources');
  if (q) items = items.filter(r => (r.name || '').toLowerCase().includes(q) || (r.uri || '').toLowerCase().includes(q));
  const srvFilter = _navpServerFilter(name);
  if (srvFilter) items = items.filter(r => r.server === srvFilter);
  items.sort((a, b) => a.name.localeCompare(b.name));
  // Pagination (wie System -> Tool-Server)
  const total = items.length;
  const totalPages = Math.ceil(total / _navpResourcesPerPage) || 1;
  if (_navpResourcesPage > totalPages) _navpResourcesPage = totalPages;
  const start = (_navpResourcesPage - 1) * _navpResourcesPerPage;
  const pageItems = items.slice(start, start + _navpResourcesPerPage);
  pageItems.forEach(r => {
    const card = document.createElement('div');
    card.className = 'tool-card';
    card.innerHTML = `<span class="tool-icon">${iconSvg('i-resource')}</span><span class="tool-name"></span><span class="badge-transport"></span>`;
    card.querySelector('.tool-name').textContent = r.name;
    card.querySelector('.badge-transport').textContent = r.server;
    // Barrierefreiheit (Q5): role="button" + tabindex + Enter/Space.
    makeKeyboardClickable(card, () => {});
    list.appendChild(card);
  });
  if (!items.length) list.innerHTML = '<p class="small-text">' + escHtml(t('lists.no_resources')) + '</p>';
  // Pagination-Container (wie System -> Tool-Server)
  const pagContainer = document.getElementById('navp-resources-pagination-' + name);
  if (pagContainer) {
    renderPagination(pagContainer, total, _navpResourcesPage, _navpResourcesPerPage, (p) => {
      _navpResourcesPage = p;
      renderNavProfileResources(name, np);
    }, (n) => {
      _navpResourcesPerPage = n;
      _navpResourcesPage = 1;
      renderNavProfileResources(name, np);
    });
  }
}

// Overrides laden (für die Nav-Profil-Overrides-Liste)
let _overridesData = [];

async function loadOverrides() {
  try {
    const res = await api('/api/agent/tool-overrides');
    _overridesData = res.overrides || [];
    if (_activeNavProfile) renderNavProfileOverrides(_activeNavProfile, _navProfileByName(_activeNavProfile));
  } catch (e) {
    console.error('Fehler beim Laden der Overrides:', e);
  }
}

function renderNavProfileOverrides(name, np) {
  const list = document.getElementById('navp-overrides-list-' + name);
  if (!list) return;
  list.innerHTML = '';
  // Tool-Liste im tool-list-Container (gap zwischen den Boxen, wie Server/Tools)
  list.className = 'tool-list';
  let items = _overridesData.filter(o => np.upstreams.includes(o.upstream));
  const q = _navpSearch('overrides');
  if (q) items = items.filter(o => (o.tool_name || '').toLowerCase().includes(q) || (o.description || '').toLowerCase().includes(q));
  const srvFilter = _navpServerFilter(name);
  if (srvFilter) items = items.filter(o => o.upstream === srvFilter);
  // Pagination (wie System -> Tool-Server)
  const total = items.length;
  const totalPages = Math.ceil(total / _navpOverridesPerPage) || 1;
  if (_navpOverridesPage > totalPages) _navpOverridesPage = totalPages;
  const start = (_navpOverridesPage - 1) * _navpOverridesPerPage;
  const pageItems = items.slice(start, start + _navpOverridesPerPage);
  pageItems.forEach(o => {
    const card = document.createElement('div');
    card.className = 'tool-card';
    card.innerHTML = `<span class="tool-icon">${iconSvg('i-tool')}</span><span class="tool-name"></span><span class="badge-transport"></span>`;
    card.querySelector('.tool-name').textContent = o.tool_name;
    card.querySelector('.badge-transport').textContent = o.upstream;
    // Barrierefreiheit (Q5): role="button" + tabindex + Enter/Space.
    makeKeyboardClickable(card, () => {});
    list.appendChild(card);
  });
  if (!items.length) list.innerHTML = `<p class="small-text">${escHtml(t('overrides.no_overrides'))}</p>`;
  // Pagination-Container (wie System -> Tool-Server)
  const pagContainer = document.getElementById('navp-overrides-pagination-' + name);
  if (pagContainer) {
    renderPagination(pagContainer, total, _navpOverridesPage, _navpOverridesPerPage, (p) => {
      _navpOverridesPage = p;
      renderNavProfileOverrides(name, np);
    }, (n) => {
      _navpOverridesPerPage = n;
      _navpOverridesPage = 1;
      renderNavProfileOverrides(name, np);
    });
  }
}

// Vorschläge (Proposals) laden + rendern — zweite Box unter Overrides
let _proposalsData = [];

async function loadProposals() {
  try {
    const res = await api('/api/agent/proposals?limit=100');
    _proposalsData = res.items || [];
    if (_activeNavProfile) renderNavProfileProposals(_activeNavProfile, _navProfileByName(_activeNavProfile));
  } catch (e) {
    console.error('Fehler beim Laden der Vorschläge:', e);
  }
}

// Ziel-ID eines Vorschlags parsen: "tool:<name>.description" oder
// "tool:<name>.param:<p>" -> Tool-Name (letztes Vorkommen von ".param:"
// bzw. Suffix ".description" entscheidet, wie skills_agent._parse_tool_target).
function _proposalToolName(target) {
  if (!target || !target.startsWith('tool:')) return null;
  const rest = target.slice(5);
  if (rest.endsWith('.description')) return rest.slice(0, -'.description'.length) || null;
  const idx = rest.lastIndexOf('.param:');
  if (idx > 0) return rest.slice(0, idx) || null;
  return null;
}

function renderNavProfileProposals(name, np) {
  const list = document.getElementById('navp-proposals-list-' + name);
  if (!list) return;
  list.innerHTML = '';
  // Tool-Liste im tool-list-Container (gap zwischen den Boxen, wie Server/Tools)
  list.className = 'tool-list';
  // Nur Vorschläge, deren Ziel-Tool zu einem Upstream des Profils gehört
  const toolUpstreams = {};
  (_allUpstreams || []).filter(u => np.upstreams.includes(u.name)).forEach(u => {
    (u.tools || []).forEach(t => { toolUpstreams[t.name] = u.name; });
  });
  let items = _proposalsData.filter(p => {
    const tn = _proposalToolName(p.target);
    return tn && toolUpstreams[tn];
  });
  const q = _navpSearch('proposals');
  if (q) items = items.filter(p =>
    (p.target || '').toLowerCase().includes(q) ||
    (p.rationale || '').toLowerCase().includes(q) ||
    (p.proposed || '').toLowerCase().includes(q));
  // Server-Filter (eigener Dropdown in der Proposals-Box, leer = alle)
  const srvFilter = _navpServerFilter('proposals', name);
  if (srvFilter) items = items.filter(p => toolUpstreams[_proposalToolName(p.target)] === srvFilter);
  // Pagination (wie System -> Tool-Server)
  const total = items.length;
  const totalPages = Math.ceil(total / _navpProposalsPerPage) || 1;
  if (_navpProposalsPage > totalPages) _navpProposalsPage = totalPages;
  const start = (_navpProposalsPage - 1) * _navpProposalsPerPage;
  const pageItems = items.slice(start, start + _navpProposalsPerPage);
  pageItems.forEach(p => {
    const card = document.createElement('div');
    card.className = 'tool-card';
    card.innerHTML = `
      <span class="tool-icon">${iconSvg('i-tool')}</span>
      <span class="tool-name"></span>
      <span class="badge-transport"></span>
      <span class="small-text proposal-rationale"></span>
      <span class="badge-status"></span>
    `;
    card.querySelector('.tool-name').textContent = p.target || '—';
    card.querySelector('.badge-transport').textContent = toolUpstreams[_proposalToolName(p.target)] || '';
    card.querySelector('.proposal-rationale').textContent = p.rationale || '';
    const statusEl = card.querySelector('.badge-status');
    statusEl.textContent = p.status || '';
    // Barrierefreiheit (Q5): role="button" + tabindex + Enter/Space.
    makeKeyboardClickable(card, () => {});
    list.appendChild(card);
  });
  if (!items.length) list.innerHTML = `<p class="small-text">${escHtml(t('overrides.no_proposals'))}</p>`;
  // Pagination-Container (wie System -> Tool-Server)
  const pagContainer = document.getElementById('navp-proposals-pagination-' + name);
  if (pagContainer) {
    renderPagination(pagContainer, total, _navpProposalsPage, _navpProposalsPerPage, (p) => {
      _navpProposalsPage = p;
      renderNavProfileProposals(name, np);
    }, (n) => {
      _navpProposalsPerPage = n;
      _navpProposalsPage = 1;
      renderNavProfileProposals(name, np);
    });
  }
}

// Logs: nur Logs der gewählten Server (Audit-Log, server-Filter je Profil)
let _navpLogPage = 1;
let _navpLogPerPage = 25;

async function loadNavProfileLogs(name) {
  const np = _navProfileByName(name);
  if (!np) return;
  try {
    const params = new URLSearchParams();
    params.set('limit', _navpLogPerPage);
    params.set('offset', (_navpLogPage - 1) * _navpLogPerPage);
    const levelEl = document.getElementById('navp-log-level-' + name);
    if (levelEl && levelEl.value) params.set('level', levelEl.value);
    const searchEl = document.getElementById('navp-log-search-' + name);
    if (searchEl && searchEl.value) params.set('query', searchEl.value.trim());
    // Server-Filter: nur die Upstreams des Profils (partial match je Server)
    const resp = await fetch('/api/audit?' + params.toString());
    if (!resp.ok) throw new Error('Audit-API fehlgeschlagen');
    const data = await resp.json();
    // Client-seitig auf Profil-Server filtern (API filtert nur einen Server)
    let filtered = (data.entries || []).filter(e => np.upstreams.includes(e.upstream));
    // Server-Filter-Dropdown (leer = alle)
    const srvFilter = _navpServerFilter(name);
    if (srvFilter) filtered = filtered.filter(e => e.upstream === srvFilter);
    renderNavProfileLogsTable(name, { entries: filtered, total: filtered.length });
  } catch (e) {
    console.error('loadNavProfileLogs fehlgeschlagen:', e.message);
  }
}

function renderNavProfileLogsTable(name, data) {
  const tbody = document.getElementById('navp-log-tbody-' + name);
  if (!tbody) return;
  tbody.innerHTML = '';
  (data.entries || []).forEach(e => {
    const tr = document.createElement('tr');
    const ts = new Date(e.ts * 1000);
    const level = _entryLevel(e);
    const levelClass = level === 'info' ? 'log-info' : (level === 'warn' ? 'log-warn' : 'log-error');
    tr.innerHTML = `<td class="log-time"></td><td><span class="log-level ${levelClass}"></span></td><td class="log-server"></td><td class="log-msg"></td>`;
    tr.querySelector('.log-time').textContent = ts.toLocaleTimeString();
    tr.querySelector('.log-level').textContent = level.toUpperCase();
    tr.querySelector('.log-server').textContent = e.upstream || '—';
    tr.querySelector('.log-msg').textContent = e.tool || e.error || '—';
    tbody.appendChild(tr);
  });
  const pagContainer = document.getElementById('navp-log-pagination-' + name);
  if (pagContainer) {
    renderPagination(pagContainer, data.total || 0, _navpLogPage, _navpLogPerPage, (p) => {
      _navpLogPage = p;
      loadNavProfileLogs(name);
    }, (n) => {
      _navpLogPerPage = n;
      _navpLogPage = 1;
      loadNavProfileLogs(name);
    });
  }
}

