// =========================================================================
// Nav-Profile CRUD: Modal zum Anlegen/Bearbeiten und Loeschen (C2-Modularisierung von app.js — reine Code-Verschiebung).
// =========================================================================
// Nav-Profil CRUD (Modal)
// Verfügbare Icons für Nav-Profile (Symbol-IDs aus dem Sprite).
// Nur Icons, die NICHT bereits in der Navigation/sonstige UI verwendet werden.
const NAV_PROFILE_ICONS = ['i-star', 'i-heart', 'i-bolt', 'i-bell', 'i-flag',
  'i-book', 'i-calendar', 'i-clock', 'i-globe', 'i-tag', 'i-briefcase',
  'i-camera', 'i-music', 'i-rocket', 'i-shield', 'i-cloud', 'i-bulb', 'i-target'];

function showNavProfileModal(profile) {
  const isNew = !profile;
  const ups = [...(_allUpstreams || [])].sort((a, b) => a.name.localeCompare(b.name));
  // Default: erstes Icon aus der Auswahl (alle Picker-Icons sind Auswahl-Icons)
  const curIcon = profile && profile.icon && NAV_PROFILE_ICONS.includes(profile.icon)
    ? profile.icon : NAV_PROFILE_ICONS[0];
  // Barrierefreiheit (Q5): Icon-Auswahl als Radiogruppe (role="radiogroup",
  // role="radio" + aria-checked, Pfeiltasten bedienbar).
  const iconOpts = NAV_PROFILE_ICONS.map(id =>
    `<button type="button" class="navp-icon-opt${id === curIcon ? ' selected' : ''}" data-icon="${escAttr(id)}" role="radio" aria-checked="${id === curIcon ? 'true' : 'false'}" tabindex="${id === curIcon ? '0' : '-1'}" title="${escAttr(id)}" aria-label="${escAttr(id)}">${iconSvg(id)}</button>`).join('');
  const bodyHtml = `
    <label for="navp-name">${escHtml(t('nav_profile.name'))}:</label>
    <input id="navp-name" type="text" maxlength="20" value="${escAttr(profile ? profile.name : '')}" ${isNew ? '' : 'readonly'} data-i18n-placeholder="nav_profile.placeholder_name" placeholder="${escAttr(t('nav_profile.placeholder_name'))}">
    <span class="icon-picker-label" id="navp-icon-label">${escHtml(t('nav_profile.icon'))}:</span>
    <div id="navp-icon-picker" class="navp-icon-picker" role="radiogroup" aria-labelledby="navp-icon-label">${iconOpts}</div>
    <span class="icon-picker-label" id="navp-upstreams-label">${escHtml(t('nav_profile.upstreams'))}:</span>
    <div id="navp-upstreams-checks" role="group" aria-labelledby="navp-upstreams-label">
      ${ups.map(u => `<label class="checkbox-label"><input type="checkbox" data-navp-up="${escAttr(u.name)}" ${profile && profile.upstreams.includes(u.name) ? 'checked' : ''}> ${escHtml(u.name)}</label>`).join('')}
    </div>
    <label for="navp-skill-server">${escHtml(t('nav_profile.skill_server'))}:</label>
    <select id="navp-skill-server">
      <option value="">— ${escHtml(t('nav_profile.skill_server_none'))} —</option>
      ${ups.map(u => `<option value="${escAttr(u.name)}" ${profile && profile.skill_server === u.name ? 'selected' : ''}>${escHtml(u.name)}</option>`).join('')}
    </select>
    <p class="small-text">${escHtml(t('nav_profile.skill_server_hint'))}</p>
    <label for="navp-system-prompt">${escHtml(t('nav_profile.system_prompt'))}:</label>
    <textarea id="navp-system-prompt" rows="4" placeholder="${escAttr(t('nav_profile.system_prompt_placeholder'))}">${escHtml(profile ? (profile.system_prompt || '') : '')}</textarea>` +
    // Verbindungs-Sektion: nur im Bearbeiten-Modus (Token vorhanden)
    // Barrierefreiheit (Q5): Beschriftung ohne Steuerelement = span.
    (!isNew ? `
    <span class="form-row-label">${escHtml(t('nav_profile.connection'))}:</span>
    <div class="navp-connection">
      <div class="navp-token-row">
        <code id="navp-token-masked">${escHtml(profile.token_masked || '')}</code>
        <button type="button" class="icon-btn" id="navp-token-eye" title="${escAttr(t('nav_profile.show_token'))}" aria-label="${escAttr(t('nav_profile.show_token_aria').replace('{name}', profile.name))}">${iconSvg('i-eye')}</button>
        <button type="button" class="icon-btn" id="navp-token-regen" title="${escAttr(t('nav_profile.new_token'))}" aria-label="${escAttr(t('nav_profile.new_token_aria').replace('{name}', profile.name))}">${iconSvg('i-refresh')}</button>
      </div>
      <div class="navp-url-row">
        <code id="navp-url-display">${escHtml(location.origin)}/mcp/…</code>
        <button type="button" class="icon-btn" id="navp-url-copy" title="${escAttr(t('profiles.copy_url'))}" aria-label="${escAttr(t('profiles.copy_url_aria').replace('{name}', profile.name))}">${iconSvg('i-copy')}</button>
      </div>
    </div>` : '');
  const prevFocus = document.activeElement;
  const m = openModal({
    title: isNew ? t('nav_profile.add') : t('nav_profile.edit'),
    bodyHtml,
    buttons: [
      { label: t('settings_page.save'), primary: true, onClick: async () => {
        const name = document.getElementById('navp-name').value.trim();
        if (!name) { notifyError(t('common.name_required')); return; }
        if (name.length > 20) { notifyError(t('nav_profile.name_too_long')); return; }
        const upstreams = [...document.querySelectorAll('#navp-upstreams-checks input[data-navp-up]:checked')].map(cb => cb.dataset.navpUp);
        // Icon-Picker im Modal-Body suchen (nicht über geschlossene Variable,
        // sonst ReferenceError beim Speichern → leere Seite).
        const picker = m.body.querySelector('#navp-icon-picker');
        const selIcon = picker ? picker.querySelector('.navp-icon-opt.selected') : null;
        const payload = {
          upstreams,
          icon: selIcon ? selIcon.dataset.icon : 'i-profile',
          system_prompt: document.getElementById('navp-system-prompt').value,
          skill_server: document.getElementById('navp-skill-server').value,
          // Bestehende Modell-Zuordnungen beibehalten (keine Auswahl mehr im Formular)
          chat_profile_id: profile ? profile.chat_profile_id : null,
          analysis_profile_id: profile ? profile.analysis_profile_id : null,
        };
        try {
          let createdToken = null;
          if (isNew) {
            payload.name = name;
            const res = await api('/api/nav-profiles', { method: 'POST', body: JSON.stringify(payload) });
            createdToken = res && res.token ? res.token : null;
          } else {
            await api('/api/nav-profiles/' + encodeURIComponent(profile.name), { method: 'PUT', body: JSON.stringify(payload) });
          }
          m.close(true);
          await loadNavProfiles();
          // Token einmalig anzeigen (nur beim Anlegen)
          if (createdToken) {
            showTokenModal(t('nav_profile.token_created_title'), createdToken, 'navp-token-display');
          }
          // Aktive Profil-Seite nach dem Re-Render wieder aktivieren
          // (renderNavProfilePages ersetzt die Seiten und verliert damit
          // den active-Zustand — sonst bleibt die Seite leer).
          if (_activeNavProfile && _navProfiles.some(p => p.name === _activeNavProfile)) {
            activateTab('navprofile:' + _activeNavProfile);
          }
          notify('✓ ' + t('profiles.saved'));
        } catch (e) { notifyError(t('common.error') + ': ' + e.message); }
      } },
      { label: t('chat.cancel'), onClick: () => m.close(false) },
    ],
    onClose: () => { if (prevFocus && prevFocus.focus) prevFocus.focus(); },
  });
  // Icon-Auswahl: Klick wählt das Symbol (Radio-Verhalten).
  // Listener erst NACH openModal (Element existiert dann im DOM).
  // Barrierefreiheit (Q5): Pfeiltasten/Home/End wählen das Icon (Radio).
  const iconPicker = m.body.querySelector('#navp-icon-picker');
  if (iconPicker) {
    const selectIcon = (btn) => {
      iconPicker.querySelectorAll('.navp-icon-opt').forEach(b => {
        b.classList.remove('selected');
        b.setAttribute('aria-checked', 'false');
        b.setAttribute('tabindex', '-1');
      });
      btn.classList.add('selected');
      btn.setAttribute('aria-checked', 'true');
      btn.setAttribute('tabindex', '0');
    };
    iconPicker.addEventListener('click', (e) => {
      const btn = e.target.closest('.navp-icon-opt');
      if (!btn) return;
      selectIcon(btn);
    });
    iconPicker.addEventListener('keydown', (e) => {
      const btns = [...iconPicker.querySelectorAll('.navp-icon-opt')];
      const idx = btns.indexOf(document.activeElement);
      if (idx === -1) return;
      let next = null;
      if (e.key === 'ArrowRight' || e.key === 'ArrowDown') next = (idx + 1) % btns.length;
      else if (e.key === 'ArrowLeft' || e.key === 'ArrowUp') next = (idx - 1 + btns.length) % btns.length;
      else if (e.key === 'Home') next = 0;
      else if (e.key === 'End') next = btns.length - 1;
      if (next !== null) {
        e.preventDefault();
        selectIcon(btns[next]);
        btns[next].focus();
      }
    });
  }
  // Verbindungs-Sektion (nur Edit-Modus): Token anzeigen/verbergen,
  // Verbindungs-URL laden und kopieren, Token neu erzeugen.
  if (!isNew && profile) {
    const eyeBtn = m.body.querySelector('#navp-token-eye');
    const tokenEl = m.body.querySelector('#navp-token-masked');
    const urlEl = m.body.querySelector('#navp-url-display');
    const copyBtn = m.body.querySelector('#navp-url-copy');
    const regenBtn = m.body.querySelector('#navp-token-regen');
    let _navpTokenPlain = null;
    if (eyeBtn && tokenEl) {
      eyeBtn.addEventListener('click', async () => {
        if (_navpTokenPlain === null) {
          try {
            const res = await api('/api/nav-profiles/' + encodeURIComponent(profile.name) + '/token');
            _navpTokenPlain = res.token || '';
          } catch (e) { _navpTokenPlain = ''; }
        }
        if (_navpTokenPlain) {
          tokenEl.textContent = _navpTokenPlain;
          eyeBtn.innerHTML = iconSvg('i-eye-off');
          if (urlEl) urlEl.textContent = location.origin + '/mcp/' + _navpTokenPlain;
        }
      });
    }
    if (copyBtn) {
      copyBtn.addEventListener('click', () => {
        const url = urlEl ? urlEl.textContent : '';
        if (url && url.endsWith('/mcp/…')) { notifyError(t('nav_profile.no_token')); return; }
        copyMcpUrl(url);
      });
    }
    if (regenBtn) {
      regenBtn.addEventListener('click', async () => {
        const ok = await showConfirm(t('nav_profile.new_token_confirm').replace('{name}', profile.name));
        if (!ok) return;
        try {
          const res = await api('/api/nav-profiles/' + encodeURIComponent(profile.name) + '/regenerate-token', { method: 'POST', headers: { 'Origin': location.origin } });
          m.close(false);
          await loadNavProfiles();
          showTokenModal(t('nav_profile.new_token'), res.token, 'navp-token-display');
        } catch (e) { notifyError(t('common.error') + ': ' + e.message); }
      });
    }
    // URL asynchron mit dem echten Token füllen (falls vorhanden)
    if (urlEl && profile.has_token) {
      api('/api/nav-profiles/' + encodeURIComponent(profile.name) + '/token')
        .then(res => { if (res && res.token) urlEl.textContent = location.origin + '/mcp/' + res.token; })
        .catch(() => {});
    }
  }
}

async function deleteNavProfile(name) {
  // Warnhinweis-Popup mit Bestaetigung (showConfirm liefert true/false)
  const ok = await showConfirm(t('nav_profile.delete_confirm').replace('{name}', name));
  if (!ok) return;
  try {
    await api('/api/nav-profiles/' + encodeURIComponent(name), { method: 'DELETE' });
    if (_activeNavProfile === name) { _activeNavProfile = null; activateTab('home'); }
    await loadNavProfiles();
    notify('✓ ' + t('profiles.deleted'));
  } catch (e) { notifyError(t('common.error') + ': ' + e.message); }
}
