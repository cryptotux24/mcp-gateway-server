// =========================================================================
// Nav-Profile Core: Laden, Rendern der Seiten/Uebersicht/Server, Hinweise, Sub-Tabs (C2-Modularisierung von app.js — reine Code-Verschiebung).
// =========================================================================
// =========================================================================
// Nav-Profile (Navigation + LLM-Zuordnung) — dynamische Gruppen und
// Seiten, analog zum Server-Baum (klappbar, localStorage-Restoration).
// =========================================================================
let _navProfiles = [];
let _expandedNavProfile = null;
let _activeNavProfile = null;

// Subpages eines Nav-Profils (Reihenfolge wie in der Navigation).
const NAV_PROFILE_SUBPAGES = ['overview', 'servers', 'tools', 'prompts', 'resources', 'overrides', 'logs', 'stats'];

async function loadNavProfiles() {
  try {
    const res = await api('/api/nav-profiles');
    _navProfiles = res.profiles || [];
  } catch (e) {
    _navProfiles = [];
  }
  // Aktiven Profil-Tab + Subpage merken, damit ein Reload (z.B. nach
  // Toggle) nicht zum Uebersichts-Tab zurueckspringt.
  let keepName = _activeNavProfile;
  let keepSub = null;
  if (keepName) {
    try { keepSub = localStorage.getItem('activeNavProfileSubpage:' + keepName); } catch (e) {}
  }
  renderNavProfiles();
  renderNavProfilePages();
  updateHomeStepStatus();
  // Gespeicherten dynamischen Tab nachladen (Profile waren beim
  // restoreTab() noch nicht geladen). Wichtig: NACH dem Render, damit
  // die frisch erzeugten Seiten existieren. Ein spaeterer
  // loadNavProfiles-Aufruf (z.B. nach Profil-Änderung) rendert die
  // Seiten neu — der Restore muss dann erneut greifen.
  try {
    const saved = localStorage.getItem('activeTab');
    if (saved && (saved.startsWith('navprofile:') || saved.startsWith('stats:'))) {
      const name = saved.split(':')[1];
      if (_navProfiles.some(p => p.name === name)) activateTab(saved);
    }
  } catch (e) { /* ignorieren */ }
  // Aktiven Tab + Subpage wiederherstellen (nach Toggle-Reload)
  if (keepName && _navProfiles.some(p => p.name === keepName)) {
    _activeNavProfile = keepName;
    if (keepSub && NAV_PROFILE_SUBPAGES.includes(keepSub)) {
      activateNavProfileSubpage(keepName, keepSub);
    }
  }
}

function _navProfileByName(name) {
  return _navProfiles.find(p => p.name === name) || null;
}

// Haupt-Nav: Ebene 1 = "Profile" (klappbar), Ebene 2 = je ein Eintrag
// pro Profil + "Neues Profil anlegen". Keine dritte Ebene: die
// Subpages laufen als Tabs im Inhaltsbereich.
function renderNavProfiles() {
  const container = document.getElementById('nav-profiles-container');
  if (!container) return;
  container.innerHTML = '';
  // Profile werden erst angezeigt, wenn mindestens ein Tool-Server
  // konfiguriert ist (Vorbedingung für Profile).
  if (!(_allUpstreams || []).length) return;
  const profiles = [..._navProfiles].sort((a, b) => a.name.localeCompare(b.name));
  const expanded = _expandedNavProfile !== null;
  // Ebene 1: "Profile"-Gruppentitel (klappbar, wie der Server-Baum)
  const groupLi = document.createElement('li');
  groupLi.className = 'nav-profile-group';
  const toggleBtn = document.createElement('button');
  toggleBtn.className = 'nav-item nav-profile-toggle';
  toggleBtn.title = t('nav.profiles');
  // Barrierefreiheit (Q5): zugänglicher Name für den Gruppen-Toggle.
  toggleBtn.setAttribute('aria-label', t('nav.profiles'));
  toggleBtn.innerHTML = `${iconSvg('i-server')}<span class="nav-label"></span>`;
  toggleBtn.querySelector('.nav-label').textContent = t('nav.profiles');
  toggleBtn.setAttribute('aria-expanded', expanded ? 'true' : 'false');
  toggleBtn.addEventListener('click', () => {
    _expandedNavProfile = expanded ? null : (_navProfiles[0]?.name || 'x');
    renderNavProfiles();
  });
  groupLi.appendChild(toggleBtn);
  container.appendChild(groupLi);
  if (!expanded) return;
  // Ebene 2: Profile + "Neues Profil anlegen"
  // "Neues Profil anlegen"-Button: nur wenn Upstreams konfiguriert sind
  // (Vorbedingung; das Backend antwortet sonst mit 422)
  if ((_allUpstreams || []).length) {
    const addLi = document.createElement('li');
    const addBtn = document.createElement('button');
    addBtn.className = 'nav-item nav-subitem';
    addBtn.id = 'add-nav-profile-btn';
    addBtn.classList.add('nav-subitem-profile');
    addBtn.title = t('nav_profile.add');
    // Barrierefreiheit (Q5): zugänglicher Name für den Icon-Button.
    addBtn.setAttribute('aria-label', t('nav_profile.add'));
    addBtn.innerHTML = `${iconSvg('i-plus')}<span class="nav-label"></span>`;
    addBtn.querySelector('.nav-label').textContent = t('nav_profile.add');
    addBtn.addEventListener('click', () => showNavProfileModal(null));
    addLi.appendChild(addBtn);
    container.appendChild(addLi);
  }
  for (const p of profiles) {
    const li = document.createElement('li');
    const btn = document.createElement('button');
    btn.className = 'nav-item nav-subitem nav-subitem-profile' + (_activeNavProfile === p.name ? ' active' : '');
    btn.dataset.page = 'navprofile:' + p.name;
    btn.title = p.name;
    // Barrierefreiheit (Q5): zugänglicher Name für den Profil-Nav-Eintrag.
    btn.setAttribute('aria-label', p.name);
    btn.innerHTML = `${iconSvg(p.icon || 'i-star')}<span class="nav-label"></span>`;
    btn.querySelector('.nav-label').textContent = p.name;
    btn.addEventListener('click', () => {
      _activeNavProfile = p.name;
      activateTab('navprofile:' + p.name);
      // Subpage mit speichern, damit F5 den aktiven Tab + Subpage
      // wiederherstellt (sonst springt F5 zum Uebersichts-Tab).
      try {
        const sub = _activeNavProfileSubpage(p.name);
        localStorage.setItem('activeTab', 'navprofile:' + p.name + ':' + sub);
      } catch (e) {}
    });
    btn.dataset.navProfile = p.name;
    li.appendChild(btn);
    // Keine dritte Nav-Ebene: Subpages laufen als Tabs im
    // Inhaltsbereich (activateNavProfileSubpage).
    container.appendChild(li);
  }
}

// Seiten der Nav-Profile (in #nav-profile-pages) erzeugen
function renderNavProfilePages() {
  const container = document.getElementById('nav-profile-pages');
  if (!container) return;
  container.innerHTML = '';
  for (const p of _navProfiles) {
    const page = document.createElement('div');
    page.className = 'page nav-profile-page';
    page.id = 'page-navprofile-' + p.name;
    const tabs = document.createElement('div');
    tabs.className = 'server-tabs';
    tabs.id = 'navp-' + p.name + '-tabs';
    tabs.setAttribute('role', 'tablist');
    tabs.setAttribute('aria-label', p.name);
    for (const sub of NAV_PROFILE_SUBPAGES) {
      const tab = document.createElement('button');
      // Eigene Klasse (nicht .server-tab): sonst würde der
      // activateServerSubpage-Handler (Zeile ~1047) die Tabs überschreiben.
      tab.className = 'nav-profile-tab';
      tab.dataset.subpage = sub;
      tab.setAttribute('role', 'tab');
      tab.setAttribute('aria-selected', 'false');
      tab.setAttribute('tabindex', '-1');
      tab.textContent = t('nav_profile.' + (sub === 'resources' ? 'resources' : sub));
      tab.addEventListener('click', () => activateNavProfileSubpage(p.name, sub));
      tabs.appendChild(tab);
    }
    // Barrierefreiheit (Q5): Roving-Tabindex + Pfeiltasten im Tablist.
    initTablistKeyboard(tabs);
    // Bearbeiten/Löschen-Icons im Top-Header (Reihe der Tabs),
    // rechtsbuendig — statt als Actions am Nav-Eintrag.
    const actions = document.createElement('div');
    actions.className = 'nav-profile-actions';
    const editBtn = document.createElement('button');
    editBtn.className = 'icon-btn';
    editBtn.title = t('nav_profile.edit');
    editBtn.setAttribute('aria-label', t('nav_profile.edit'));
    editBtn.innerHTML = iconSvg('i-edit');
    editBtn.addEventListener('click', () => showNavProfileModal(p));
    const delBtn = document.createElement('button');
    delBtn.className = 'icon-btn del';
    delBtn.title = t('nav_profile.delete');
    delBtn.setAttribute('aria-label', t('nav_profile.delete'));
    delBtn.innerHTML = iconSvg('i-trash');
    delBtn.addEventListener('click', () => deleteNavProfile(p.name));
    actions.appendChild(editBtn);
    actions.appendChild(delBtn);
    tabs.appendChild(actions);
    page.appendChild(tabs);
    // Vorbedingungs-Hinweis (keine Upstreams konfiguriert)
    const hint = document.createElement('div');
    hint.className = 'hint-box hidden';
    hint.id = 'navp-hint-no-upstreams-' + p.name;
    hint.dataset.i18n = 'nav_profile.hint_no_upstreams';
    hint.textContent = t('nav_profile.hint_no_upstreams');
    page.appendChild(hint);
    // Subpages
    for (const sub of NAV_PROFILE_SUBPAGES) {
      const sp = document.createElement('div');
      sp.className = 'nav-profile-subpage';
      sp.id = 'navp-' + p.name + '-' + sub;
      if (sub === 'overview') {
        sp.innerHTML = `
          <div class="settings-section">
            <div class="card-header"><h3>${escHtml(t('home.meta_tools'))}</h3></div>
            <div class="card-body"><div id="navp-meta-tools-${escAttr(p.name)}"></div></div>
          </div>
          <div class="settings-section">
            <div class="card-header"><h3>${escHtml(t('home.available_tools'))}</h3></div>
            <div class="card-body"><div id="navp-tools-${escAttr(p.name)}"></div></div>
          </div>`;
      } else if (sub === 'servers') {
        sp.innerHTML = `<div class="settings-section"><div class="card-header"><h3>${escHtml(t('nav_profile.servers'))}</h3></div><div class="card-body"><div class="search-bar"><input type="search" class="search-input" data-navp-search="servers" aria-label="${escHtml(t('nav_profile.servers'))}" data-i18n-aria="nav_profile.servers" data-i18n-placeholder="server_tab.search_placeholder"></div><div id="navp-servers-${escAttr(p.name)}"></div><div class="pagination" id="navp-servers-pagination-${escAttr(p.name)}"></div></div></div>`;
      } else if (sub === 'tools') {
        sp.innerHTML = `<div class="settings-section"><div class="card-header"><h3>${escHtml(t('nav_profile.tools'))}</h3></div><div class="card-body"><div class="search-bar"><input type="search" class="search-input" data-navp-search="tools" aria-label="${escHtml(t('nav_profile.tools'))}" data-i18n-aria="nav_profile.tools" data-i18n-placeholder="server_tab.tools_search_placeholder">${_navpServerFilterHtml(p.name)}</div><div id="navp-tools-list-${escAttr(p.name)}"></div><div class="pagination" id="navp-tools-pagination-${escAttr(p.name)}"></div></div></div>`;
      } else if (sub === 'prompts') {
        sp.innerHTML = `<div class="settings-section"><div class="card-header"><h3>${escHtml(t('nav_profile.prompts'))}</h3></div><div class="card-body"><div class="search-bar"><input type="search" class="search-input" data-navp-search="prompts" aria-label="${escHtml(t('nav_profile.prompts'))}" data-i18n-aria="nav_profile.prompts" data-i18n-placeholder="server_tab.search_placeholder">${_navpServerFilterHtml(p.name)}</div><div id="navp-prompts-list-${escAttr(p.name)}"></div><div class="pagination" id="navp-prompts-pagination-${escAttr(p.name)}"></div></div></div>`;
      } else if (sub === 'resources') {
        sp.innerHTML = `<div class="settings-section"><div class="card-header"><h3>${escHtml(t('nav_profile.resources'))}</h3></div><div class="card-body"><div class="search-bar"><input type="search" class="search-input" data-navp-search="resources" aria-label="${escHtml(t('nav_profile.resources'))}" data-i18n-aria="nav_profile.resources" data-i18n-placeholder="server_tab.search_placeholder">${_navpServerFilterHtml(p.name)}</div><div id="navp-resources-list-${escAttr(p.name)}"></div><div class="pagination" id="navp-resources-pagination-${escAttr(p.name)}"></div></div></div>`;
      } else if (sub === 'overrides') {
        sp.innerHTML = `
          <div class="settings-section">
            <div class="card-header"><h3>${escHtml(t('nav_profile.overrides'))}</h3></div>
            <div class="card-body">
              <div class="search-bar"><input type="search" class="search-input" data-navp-search="overrides" aria-label="${escHtml(t('nav_profile.overrides'))}" data-i18n-aria="nav_profile.overrides" data-i18n-placeholder="server_tab.search_placeholder">${_navpServerFilterHtml(p.name)}</div>
              <div id="navp-overrides-list-${escAttr(p.name)}"></div>
              <div class="pagination" id="navp-overrides-pagination-${escAttr(p.name)}"></div>
            </div>
          </div>
          <div class="settings-section">
            <div class="card-header"><h3>${escHtml(t('overrides.proposals'))}</h3></div>
            <div class="card-body">
              <div class="search-bar"><input type="search" class="search-input" data-navp-search="proposals" aria-label="${escHtml(t('overrides.proposals'))}" data-i18n-aria="overrides.proposals" data-i18n-placeholder="overrides.search_placeholder">${_navpServerFilterHtml(p.name, 'proposals')}</div>
              <div id="navp-proposals-list-${escAttr(p.name)}"></div>
              <div class="pagination" id="navp-proposals-pagination-${escAttr(p.name)}"></div>
            </div>
          </div>`;
      } else if (sub === 'stats') {
        sp.innerHTML = `
          <div class="settings-section">
            <div class="card-header"><h3>${escHtml(t('stats.title'))}</h3></div>
            <div class="card-body">
              <div id="navstats-cards-${escAttr(p.name)}" class="stats-cards-inner"></div>
              <div class="card-divider"></div>
              <h4 class="subheading" data-i18n="stats_page.tool_calls_per_day">Tool Calls pro Tag</h4>
              <div id="navstats-day-chart-${escAttr(p.name)}" class="stats-chart"></div>
              <h4 class="subheading" data-i18n="stats_page.tool_calls_per_hour">Tool Calls pro Stunde</h4>
              <div id="navstats-hour-chart-${escAttr(p.name)}" class="stats-chart"></div>
              <div class="card-divider"></div>
              <h4 class="subheading" data-i18n="stats_page.usage_per_appstream">Nutzung pro Appstream</h4>
              <div class="appstream-legend">
                <span><span class="swatch swatch-search"></span><span data-i18n="stats_page.search_tools">Search-Tools</span></span>
                <span><span class="swatch swatch-direct"></span><span data-i18n="stats_page.direct_tools">Direkt-Tools</span></span>
                <span><span class="swatch swatch-disabled"></span><span data-i18n="stats_page.disabled_tools">Deaktivierte Tools</span></span>
              </div>
              <div id="navstats-bars-${escAttr(p.name)}"></div>
              <div class="card-divider"></div>
              <div class="stats-table-row">
                <div class="settings-section">
                  <div class="card-header"><h3>${escHtml(t('stats_page.most_used_tools'))} <span class="subtitle">(${escHtml(t('stats_page.top_n'))} <span id="navstats-top-n-most-${escAttr(p.name)}"></span>)</span></h3></div>
                  <div class="card-body"><div class="table-wrap" tabindex="0"><table id="navstats-top-tools-${escAttr(p.name)}"><thead><tr><th data-i18n="stats_page.table_tool">Tool</th><th data-i18n="stats_page.table_upstream">Upstream</th><th data-i18n="stats_page.table_calls">Aufrufe</th></tr></thead><tbody></tbody></table></div></div>
                </div>
                <div class="settings-section">
                  <div class="card-header"><h3>${escHtml(t('stats_page.tools_with_most_errors'))} <span class="subtitle">(${escHtml(t('stats_page.top_n'))} <span id="navstats-top-n-errors-${escAttr(p.name)}"></span>)</span></h3></div>
                  <div class="card-body"><div class="table-wrap" tabindex="0"><table id="navstats-top-errors-${escAttr(p.name)}"><thead><tr><th data-i18n="stats_page.table_tool">Tool</th><th data-i18n="stats_page.table_upstream">Upstream</th><th data-i18n="stats_page.table_errors">Fehler</th></tr></thead><tbody></tbody></table></div></div>
                </div>
              </div>
              <div class="stats-table-row">
                <div class="settings-section">
                  <div class="card-header"><h3>${escHtml(t('stats_page.least_used_tools'))} <span class="subtitle">(${escHtml(t('stats_page.bottom_n'))} <span id="navstats-bottom-n-${escAttr(p.name)}"></span>)</span></h3></div>
                  <div class="card-body"><div class="table-wrap" tabindex="0"><table id="navstats-bottom-tools-${escAttr(p.name)}"><thead><tr><th data-i18n="stats_page.table_tool">Tool</th><th data-i18n="stats_page.table_upstream">Upstream</th><th data-i18n="stats_page.table_calls">Aufrufe</th></tr></thead><tbody></tbody></table></div></div>
                </div>
                <div class="settings-section">
                  <div class="card-header"><h3>${escHtml(t('stats_page.last_calls'))}</h3></div>
                  <div class="card-body"><div class="table-wrap" tabindex="0"><table id="navstats-last-used-${escAttr(p.name)}"><thead><tr><th data-i18n="stats_page.table_tool">Tool</th><th data-i18n="stats_page.table_upstream">Upstream</th><th data-i18n="stats_page.table_time">Zeit</th></tr></thead><tbody></tbody></table></div></div>
                </div>
              </div>
              <div class="stats-table-row">
                <div class="settings-section">
                  <div class="card-header"><h3>${escHtml(t('stats_page.search_tools_most'))} <span class="subtitle" data-i18n="stats_page.search_tools_most_subtitle">(meistgenutzt)</span></h3></div>
                  <div class="card-body"><div class="table-wrap" tabindex="0"><table id="navstats-search-tools-${escAttr(p.name)}"><thead><tr><th data-i18n="stats_page.table_tool">Tool</th><th data-i18n="stats_page.table_upstream">Upstream</th><th data-i18n="stats_page.table_calls">Aufrufe</th></tr></thead><tbody></tbody></table></div></div>
                </div>
                <div class="settings-section">
                  <div class="card-header"><h3>${escHtml(t('stats_page.direct_tools_least'))} <span class="subtitle" data-i18n="stats_page.direct_tools_least_subtitle">(am wenigsten genutzt)</span></h3></div>
                  <div class="card-body"><div class="table-wrap" tabindex="0"><table id="navstats-direct-tools-${escAttr(p.name)}"><thead><tr><th data-i18n="stats_page.table_tool">Tool</th><th data-i18n="stats_page.table_upstream">Upstream</th><th data-i18n="stats_page.table_calls">Aufrufe</th></tr></thead><tbody></tbody></table></div></div>
                </div>
              </div>
            </div>
          </div>`;
      } else if (sub === 'logs') {
        sp.innerHTML = `
          <div class="settings-section">
            <div class="card-header"><h3>${escHtml(t('nav_profile.logs'))}</h3><span class="subtitle">${escHtml(t('server_tab.live_protocol'))}</span></div>
            <div class="card-body">
              <div class="search-bar">
                <input type="search" class="search-input" id="navp-log-search-${escAttr(p.name)}" aria-label="${escHtml(t('server_tab.log_search_placeholder'))}" data-i18n-placeholder="server_tab.log_search_placeholder">
                ${_navpServerFilterHtml(p.name)}
                <select class="filter-select" id="navp-log-level-${escAttr(p.name)}" aria-label="${escHtml(t('server_tab.all_levels'))}">
                  <option value="">${escHtml(t('server_tab.all_levels'))}</option>
                  <option value="info">${escHtml(t('server_tab.level_info'))}</option>
                  <option value="warn">${escHtml(t('server_tab.level_warn'))}</option>
                  <option value="error">${escHtml(t('server_tab.level_error'))}</option>
                </select>
              </div>
              <table class="settings-table" id="navp-log-table-${escAttr(p.name)}">
                <thead><tr><th>${escHtml(t('server_tab.log_time'))}</th><th>${escHtml(t('server_tab.log_level'))}</th><th>${escHtml(t('server_tab.log_server'))}</th><th>${escHtml(t('server_tab.log_message'))}</th></tr></thead>
                <tbody id="navp-log-tbody-${escAttr(p.name)}"></tbody>
              </table>
              <div class="pagination" id="navp-log-pagination-${escAttr(p.name)}"></div>
            </div>
          </div>`;
      }
      page.appendChild(sp);
    }
    container.appendChild(page);
  }
  // Search-Listener (delegiert, dynamische Elemente). Bei neuer Suche
  // nur die Seite DER JEWEILIGEN Box zurücksetzen — die Suche in einer
  // Box beeinflusst die andere nicht.
  container.querySelectorAll('[data-navp-search]').forEach(inp => {
    inp.addEventListener('input', () => {
      _navpResetBoxPage(inp);
      renderNavProfileLists();
    });
  });
  // Server-Filter-Listener (delegiert, dynamische Elemente). Bei neuem
  // Filter ebenfalls nur die Seite der jeweiligen Box zurücksetzen.
  container.querySelectorAll('[data-navp-server-filter]').forEach(sel => {
    sel.addEventListener('change', () => {
      _navpResetBoxPage(sel);
      renderNavProfileLists();
    });
  });
  // Log-Filter-Listener je Profil
  for (const p of _navProfiles) {
    const searchEl = document.getElementById('navp-log-search-' + p.name);
    if (searchEl) {
      searchEl.addEventListener('input', () => { _navpLogPage = 1; loadNavProfileLogs(p.name); });
    }
    const levelEl = document.getElementById('navp-log-level-' + p.name);
    if (levelEl) {
      levelEl.addEventListener('change', () => { _navpLogPage = 1; loadNavProfileLogs(p.name); });
    }
    const srvFilterEl = document.querySelector(`#nav-profile-pages [data-navp-server-filter="${p.name}"]`);
    if (srvFilterEl) {
      srvFilterEl.addEventListener('change', () => { _navpLogPage = 1; loadNavProfileLogs(p.name); });
    }
  }
}

// Übersicht: Meta-Tools + Tool-Liste der gewählten Server (kein Audit-Log)
function renderNavProfileOverview(name) {
  const np = _navProfileByName(name);
  if (!np) return;
  const meta = document.getElementById('navp-meta-tools-' + name);
  if (meta) {
    meta.innerHTML = '';
    for (const mt of META_TOOLS) {
      const d = document.createElement('div');
      d.className = 'meta-tool';
      const nameEl = document.createElement('div');
      nameEl.className = 'meta-tool-name';
      nameEl.textContent = mt.name;
      const descEl = document.createElement('div');
      descEl.className = 'meta-tool-desc';
      descEl.textContent = t('meta_desc.' + mt.name);
      d.appendChild(nameEl);
      d.appendChild(descEl);
      meta.appendChild(d);
    }
  }
  const tools = document.getElementById('navp-tools-' + name);
  if (tools) {
    tools.innerHTML = '';
    const ups = (_allUpstreams || []).filter(u => np.upstreams.includes(u.name));
    const sorted = [...ups].sort((a, b) => a.name.localeCompare(b.name));
    for (const u of sorted) {
      const block = document.createElement('div');
      block.className = 'meta-tool';
      const effective = tool => {
        const own = (np.tool_states || {})[u.name + ':' + tool.name];
        if (tool.state === 'disabled' || own === 'disabled') return 'disabled';
        return (tool.state === 'search' || own === 'search') ? 'search' : 'active';
      };
      const visible = [...u.tools].filter(tool => effective(tool) !== 'disabled');
      const toolsDiv = document.createElement('div');
      toolsDiv.className = 'meta-tool-tools';
      visible.sort((a, b) => a.name.localeCompare(b.name)).forEach((t, i) => {
        const span = document.createElement('span');
        span.className = effective(t) === 'active' ? 'tool-state-active' : 'tool-state-search';
        span.textContent = t.name;
        toolsDiv.appendChild(span);
        if (i < visible.length - 1) toolsDiv.appendChild(document.createTextNode(', '));
      });
      const nameDiv = document.createElement('div');
      nameDiv.className = 'meta-tool-name';
      nameDiv.textContent = u.name + ' ';
      const countSpan = document.createElement('span');
      countSpan.className = 'count-muted';
      countSpan.textContent = `(${visible.length} Tools)`;
      nameDiv.appendChild(countSpan);
      block.appendChild(nameDiv);
      block.appendChild(toolsDiv);
      tools.appendChild(block);
    }
    if (!sorted.length) {
      tools.innerHTML = `<p class="small-text">${escHtml(t('nav_profile.no_upstreams'))}</p>`;
    }
  }
  _updateNavProfileHints(name);
}

// Server-Subpage: Ja/Nein je Upstream
function renderNavProfileServers(name) {
  const np = _navProfileByName(name);
  if (!np) return;
  const div = document.getElementById('navp-servers-' + name);
  if (!div) return;
  div.innerHTML = '';
  const ups = [...(_allUpstreams || [])].sort((a, b) => a.name.localeCompare(b.name));
  if (!ups.length) {
    div.innerHTML = `<p class="small-text">${escHtml(t('nav_profile.hint_no_upstreams'))}</p>`;
    _updateNavProfileHints(name);
    return;
  }
  // Server-Liste im Design von System → Tools (tool-card).
  // Toggle aktiviert/deaktiviert den Server im Profil (PUT).
  // Beschreibung (server_info.description, Fallback instructions) zwischen
  // Name und Badge, dunkelblauer Hintergrund (wie in der System-Server-Liste).
  div.className = 'tool-list';
  // Suche (Name + Beschreibung), wie unter System -> Tool-Server
  const q = _navpSearch('servers');
  let filtered = ups;
  if (q) {
    filtered = ups.filter(u => {
      const desc = (u.server_info && u.server_info.description) || u.instructions || '';
      return u.name.toLowerCase().includes(q) || desc.toLowerCase().includes(q);
    });
  }
  // Pagination (wie System -> Tool-Server)
  const total = filtered.length;
  const totalPages = Math.ceil(total / _navpServersPerPage) || 1;
  if (_navpServersPage > totalPages) _navpServersPage = totalPages;
  const start = (_navpServersPage - 1) * _navpServersPerPage;
  const pageItems = filtered.slice(start, start + _navpServersPerPage);
  for (const u of pageItems) {
    const desc = (u.server_info && u.server_info.description) || u.instructions || '';
    const card = document.createElement('div');
    card.className = 'tool-card';
    card.innerHTML = `
      <span class="tool-icon">${iconSvg('i-server')}</span>
      <span class="tool-name"></span>
      ${desc ? `<span class="server-desc">${escHtml(desc)}</span>` : ''}
      <span class="badge-transport">${u.transport === 'stdio' ? 'STDIO' : 'HTTP'}</span>
      <label class="switch" data-i18n-title="upstreams.enabled_label" title="${escHtml(t('upstreams.enabled_label'))}">
        <input type="checkbox" class="navp-server-toggle" ${np.upstreams.includes(u.name) ? 'checked' : ''} data-i18n-aria="upstreams.enabled_aria" data-i18n-aria-name="${escAttr(u.name)}" aria-label="${escAttr(t('upstreams.enabled_aria').replace('{name}', u.name))}">
        <span class="switch-slider"></span>
      </label>
    `;
    card.querySelector('.tool-name').textContent = u.name;
    // Barrierefreiheit (Q5): Card ist bedienbar (role="button" + tabindex),
    // aber NICHT verschachtelt mit interaktiven Elementen (axe: nested-interactive).
    // Die Toggle-Inputs sind bereits fokussierbar; die Card selbst wird
    // nur als "button" markiert, wenn sie KEINE interaktiven Kinder hat.
    // Hier: Card hat ein Toggle-Input → kein role="button" auf der Card.
    // Stattdessen: Enter/Space auf der Card klappt sie auf/zu (wie bei Tools).
    card.setAttribute('tabindex', '0');
    card.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' || e.key === ' ' || e.key === 'Spacebar') {
        e.preventDefault();
        // Toggle-Input fokussieren und klicken
        const toggle = card.querySelector('.navp-server-toggle');
        if (toggle) {
          toggle.focus();
          toggle.click();
        }
      }
    });
    // Toggle: Server im Profil aktivieren/deaktivieren (PUT)
    const toggle = card.querySelector('.navp-server-toggle');
    // Barrierefreiheit (Q5): zugänglicher Name mit Servernamen
    // (aria-label steht bereits im Markup; hier nur konsistent halten).
    toggle.setAttribute('aria-label', t('upstreams.enabled_aria').replace('{name}', u.name));
    toggle.addEventListener('click', async (e) => {
      e.stopPropagation();
      const current = _navProfileByName(name);
      if (!current) return;
      let list = [...current.upstreams];
      if (toggle.checked) { if (!list.includes(u.name)) list.push(u.name); }
      else { list = list.filter(x => x !== u.name); }
      try {
        await api('/api/nav-profiles/' + encodeURIComponent(name), {
          method: 'PUT',
          body: JSON.stringify({
            upstreams: list,
            chat_profile_id: current.chat_profile_id,
            analysis_profile_id: current.analysis_profile_id,
            tool_states: current.tool_states || {},
            icon: current.icon,
            system_prompt: current.system_prompt,
            skill_server: current.skill_server,
          }),
        });
        await loadNavProfiles();
      } catch (err) { notifyError(t('common.error') + ': ' + err.message); }
    });
    div.appendChild(card);
  }
  if (!filtered.length) {
    div.innerHTML = `<p class="small-text">${escHtml(t('nav_profile.hint_no_upstreams'))}</p>`;
  }
  // Pagination-Container (wie System -> Tool-Server)
  const pagContainer = document.getElementById('navp-servers-pagination-' + name);
  if (pagContainer) {
    renderPagination(pagContainer, total, _navpServersPage, _navpServersPerPage, (p) => {
      _navpServersPage = p;
      renderNavProfileServers(name);
    }, (n) => {
      _navpServersPerPage = n;
      _navpServersPage = 1;
      renderNavProfileServers(name);
    });
  }
  _updateNavProfileHints(name);
}

// Assistent-Subpage: Chat-Modell + Analyse-Modell (LLM-Profile)

// Vorbedingungs-Hinweise je Profilseite aktualisieren
function _updateNavProfileHints(name) {
  const np = _navProfileByName(name);
  if (!np) return;
  const hintUps = document.getElementById('navp-hint-no-upstreams-' + name);
  if (hintUps) hintUps.classList.toggle('hidden', (_allUpstreams || []).length > 0);
  const hintLlm = document.getElementById('navp-hint-no-llm-' + name);
  if (hintLlm) hintLlm.classList.toggle('hidden', _llmProfiles.length > 0);
}

// Startseite: Schritt-Status aktualisieren (Hinweise entfernt)
function updateHomeHints() {
  updateHomeStepStatus();
}

// Assistent-Nav-Eintrag: nur wenn support_enabled

// Nav-Profil-Listen (Tools/Prompts/Ressources/Overrides/Logs) rendern
function renderNavProfileLists() {
  if (!_activeNavProfile) return;
  const name = _activeNavProfile;
  const np = _navProfileByName(name);
  if (!np) return;
  const activeSub = document.getElementById('navp-' + name + '-' + _activeNavProfileSubpage(name));
  if (!activeSub || !activeSub.classList.contains('active')) return;
  const sub = _activeNavProfileSubpage(name);
  if (sub === 'servers') renderNavProfileServers(name);
  if (sub === 'tools') renderNavProfileTools(name, np);
  if (sub === 'prompts') renderNavProfilePrompts(name, np);
  if (sub === 'resources') renderNavProfileResources(name, np);
  if (sub === 'overrides') { renderNavProfileOverrides(name, np); renderNavProfileProposals(name, np); }
  if (sub === 'logs') loadNavProfileLogs(name);
}

function _activeNavProfileSubpage(name) {
  try {
    const v = localStorage.getItem('activeNavProfileSubpage:' + name);
    if (v && NAV_PROFILE_SUBPAGES.includes(v)) return v;
  } catch (e) {}
  return 'overview';
}

function _navpSearch(kind) {
  const inp = document.querySelector(`#nav-profile-pages [data-navp-search="${kind}"]`);
  return inp ? inp.value.toLowerCase().trim() : '';
}

// Server-Filter-Dropdown (alle Server des Profils) für die Suche.
// key bestimmt den Selektor: ohne key = Profil-Name (bestehendes Verhalten,
// z.B. Tools/Prompts/Ressources/Overrides); mit key = eigener Filter
// (z.B. 'proposals' für die zweite Box), dann mit Profil-Namespace.
function _navpServerFilterHtml(name, key) {
  const np = _navProfileByName(name);
  if (!np) return '';
  const servers = (_allUpstreams || [])
    .filter(u => np.upstreams.includes(u.name))
    .map(u => u.name)
    .sort((a, b) => a.localeCompare(b));
  const opts = servers.map(s => `<option value="${escAttr(s)}">${escHtml(s)}</option>`).join('');
  const selKey = key ? escAttr(key) : escAttr(name);
  const nsAttr = key ? ` data-navp-server-filter-profile="${escAttr(name)}"` : '';
  // Barrierefreiheit (Q5): Suchfelder der Listen haben aria-labels
  // (data-i18n-aria), damit jedes Feld einen zugänglichen Namen hat.
  return `<select class="filter-select" data-navp-server-filter="${selKey}"${nsAttr} aria-label="${escHtml(t('server_tab.all_servers'))}"><option value="">${escHtml(t('server_tab.all_servers'))}</option>${opts}</select>`;
}

// Server-Filter-Wert (leer = alle). kind = Selektor-Suffix (Profil-Name
// oder z.B. 'proposals'); optional mit Profil-Namespace.
function _navpServerFilter(kind, profile) {
  const sel = document.querySelector(`#nav-profile-pages [data-navp-server-filter="${kind}"]` +
    (profile ? `[data-navp-server-filter-profile="${profile}"]` : ''));
  return sel ? sel.value : '';
}

// Seite nur der Box zurücksetzen, die das Steuerelement (Suchfeld oder
// Server-Filter) enthält — so beeinflusst eine Suche/der Filter in einer
// Box die Pagination der anderen Box nicht.
function _navpResetBoxPage(el) {
  const section = el.closest('.settings-section');
  if (!section) return;
  if (section.querySelector('[id^="navp-servers-pagination-"]')) _navpServersPage = 1;
  else if (section.querySelector('[id^="navp-tools-pagination-"]')) _navpToolsPage = 1;
  else if (section.querySelector('[id^="navp-prompts-pagination-"]')) _navpPromptsPage = 1;
  else if (section.querySelector('[id^="navp-resources-pagination-"]')) _navpResourcesPage = 1;
  else if (section.querySelector('[id^="navp-overrides-pagination-"]')) _navpOverridesPage = 1;
  else if (section.querySelector('[id^="navp-proposals-pagination-"]')) _navpProposalsPage = 1;
}

// Pagination-State für Profil-Listen (Server/Tools/Prompts/Ressources),
// wie unter System -> Tool-Server.
let _navpServersPage = 1;
let _navpServersPerPage = 25;
let _navpToolsPage = 1;
let _navpToolsPerPage = 25;
let _navpPromptsPage = 1;
let _navpPromptsPerPage = 25;
let _navpResourcesPage = 1;
let _navpResourcesPerPage = 25;
let _navpOverridesPage = 1;
let _navpOverridesPerPage = 25;
let _navpProposalsPage = 1;
let _navpProposalsPerPage = 25;


function _renderAllNavProfileStats() {
  for (const p of _navProfiles) renderNavProfileStats(p.name);
}

document.querySelectorAll('#system-tabs .agent-tab[data-subpage]').forEach(tab => {
  tab.addEventListener('click', () => activateSystemSubpage(tab.dataset.subpage));
});

// Nav-Profil-Sub-Tabs: eigenes Muster (Klassen .nav-profile-tab /
// .nav-profile-subpage), um keine Konflikte mit .server-tab /
// .server-subpage (andere Klick-Handler) zu bekommen.
function activateNavProfileSubpage(name, subpage) {
  const page = document.getElementById(`navp-${name}-${subpage}`);
  if (!page) return;
  // Nur die Subpages dieses Profils zuruecksetzen. Wichtig: der
  // Seiten-Container selbst hat die Klasse .nav-profile-page und
  // muss AKTIV bleiben (sonst verschwindet die ganze Seite beim
  // Tab-Klick).
  document.querySelectorAll(`#nav-profile-pages .nav-profile-subpage.active`).forEach(p => p.classList.remove('active'));
  // Andere Profil-Seiten deaktivieren (nur eine Seite aktiv)
  document.querySelectorAll(`#nav-profile-pages .nav-profile-page`).forEach(p => {
    if (p.id !== 'page-navprofile-' + name) p.classList.remove('active');
  });
  const profilePage = document.getElementById('page-navprofile-' + name);
  if (profilePage) profilePage.classList.add('active');
  page.classList.add('active');
  const tabs = document.querySelectorAll(`#navp-${name}-tabs .nav-profile-tab`);
  tabs.forEach(t => {
    const active = t.dataset.subpage === subpage;
    t.classList.toggle('active', active);
    t.setAttribute('aria-selected', active ? 'true' : 'false');
    t.setAttribute('tabindex', active ? '0' : '-1');
  });
  // Subpage in localStorage speichern (F5 restoration).
  // activeTab mit Subpage aktualisieren, damit F5 den aktiven Tab +
  // Subpage wiederherstellt (sonst springt F5 zum Uebersichts-Tab).
  try {
    localStorage.setItem('activeNavProfileSubpage:' + name, subpage);
    localStorage.setItem('activeTab', 'navprofile:' + name + ':' + subpage);
  } catch (e) {}
  // Daten lazy laden (gefiltert auf die Upstreams des Profils)
  const np = _navProfileByName(name);
  if (subpage === 'overview') renderNavProfileOverview(name);
  if (subpage === 'servers') renderNavProfileServers(name);
  if (subpage === 'tools' && np) renderNavProfileTools(name, np);
  if (subpage === 'prompts' && np) renderNavProfilePrompts(name, np);
  if (subpage === 'resources' && np) renderNavProfileResources(name, np);
  if (subpage === 'overrides') { loadOverrides(); loadProposals(); if (np) { renderNavProfileOverrides(name, np); renderNavProfileProposals(name, np); } }
  if (subpage === 'logs') loadNavProfileLogs(name);
  if (subpage === 'stats') { loadStats(); renderNavProfileStats(name); }
}
