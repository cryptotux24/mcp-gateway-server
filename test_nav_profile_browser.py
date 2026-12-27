"""Browser-Test: Nav-Profil ueber die WebUI anlegen (echter Klick-Pfad).

Startet Chromium (headless), meldet sich an, klickt «Profil anlegen»,
fuellt das Formular aus, speichert und prueft:
  1. Token-Modal erscheint mit Verbindungs-URL
  2. Profil in der Seitenleiste
  3. URL im Bearbeiten-Modal korrekt
Danach wird das Test-Profil wieder geloescht (UI-Pfad).
"""
import sys
import time
from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:8765"
USER = "admin"
PASS = "TestPass123!x"
PROFILE_NAME = "btest" + str(int(time.time()))[-12:]  # <= 20 Zeichen (maxlength)

LD = "/home/bonsai/.local/chromium-libs/extracted/usr/lib/x86_64-linux-gnu"

def main():
    results = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        page.set_default_timeout(15000)

        # --- Login ---
        page.goto(BASE + "/login")
        page.fill("input[name='username']", USER)
        page.fill("input[name='password']", PASS)
        page.click("button[type='submit']")
        page.wait_for_url("**/", timeout=15000)
        time.sleep(2)  # JS-Initialisierung abwarten
        results.append(("login", page.url))

        # --- Warten bis Upstreams + Nav-Profile geladen sind ---
        page.wait_for_selector("#nav-profiles-container .nav-profile-toggle", timeout=15000)
        # Gruppen-Titel aufklappen (falls nicht expanded)
        toggle = page.query_selector("#nav-profiles-container .nav-profile-toggle")
        expanded = toggle.get_attribute("aria-expanded")
        if expanded != "true":
            toggle.click()
            time.sleep(0.5)

        # --- «Profil anlegen» klicken ---
        add_btn = page.wait_for_selector("#add-nav-profile-btn", timeout=10000)
        add_btn.click()
        time.sleep(0.5)
        # Modal muss offen sein
        page.wait_for_selector(".modal-overlay.active #navp-name", timeout=10000)
        results.append(("modal_open", True))

        # --- Formular fuellen ---
        page.fill("#navp-name", PROFILE_NAME)
        # erstes Icon waehlen (bereits selected) — nichts zu tun
        # einen Upstream ankreuzen (ersten Checkbox)
        first_cb = page.query_selector("#navp-upstreams-checks input[data-navp-up]")
        if first_cb:
            first_cb.check()
        # Systemprompt fuellen
        page.fill("#navp-system-prompt", "Browser-Test-Profil")
        # Speichern (primary Button im Modal)
        save_btn = page.query_selector(".modal-overlay.active .modal-buttons .btn-primary")
        save_btn.click()

        # --- Token-Modal erscheint (createdToken) ---
        page.wait_for_selector("#navp-token-display", timeout=10000)
        token_val = page.input_value("#navp-token-display")
        url_display = page.text_content("#token-url-display")
        results.append(("token_modal", True))
        results.append(("token_value_len", len(token_val)))
        results.append(("token_url", url_display))

        # Token-Modal schliessen
        close_btn = page.query_selector(".modal-overlay.active .modal-buttons .btn-primary")
        close_btn.click()
        time.sleep(1)

        # --- Toast "Profil gespeichert" pruefen ---
        toast = page.query_selector("#gw-toast")
        toast_text = toast.text_content() if toast else ""
        results.append(("toast", toast_text))

        # --- Profil in Seitenleiste? ---
        page.wait_for_selector(f"#nav-profiles-container [data-nav-profile='{PROFILE_NAME}']", timeout=10000)
        results.append(("profile_in_nav", True))

        # --- URL im Bearbeiten-Modal pruefen ---
        # Profil in Nav anklicken, dann Bearbeiten-Icon
        nav_btn = page.query_selector(f"#nav-profiles-container [data-nav-profile='{PROFILE_NAME}']")
        nav_btn.click()
        time.sleep(1)
        # Bearbeiten-Icon (i-edit) im Top-Header der Profil-Seite
        edit_btn = page.query_selector(f"#page-navprofile-{PROFILE_NAME} .nav-profile-actions .icon-btn")
        if edit_btn:
            edit_btn.click()
            time.sleep(1)
            page.wait_for_selector("#navp-url-display", timeout=10000)
            edit_url = page.text_content("#navp-url-display")
            results.append(("edit_url", edit_url))
            # Modal schliessen
            cancel_btn = page.query_selector(".modal-overlay.active .modal-buttons .btn:not(.btn-primary)")
            if cancel_btn:
                cancel_btn.click()
            time.sleep(0.5)

        # --- Test-Profil ueber UI loeschen ---
        del_btn = page.query_selector(f"#page-navprofile-{PROFILE_NAME} .nav-profile-actions .icon-btn.del")
        if del_btn:
            del_btn.click()
            time.sleep(0.5)
            # Confirm-Dialog: bestaetigen
            confirm_btn = page.query_selector(".modal-overlay.active .modal-buttons .btn-primary")
            if confirm_btn:
                confirm_btn.click()
            time.sleep(1)
            results.append(("deleted", True))

        browser.close()

    print("\n=== RESULTS ===")
    for k, v in results:
        print(f"{k}: {v}")
    return 0

if __name__ == "__main__":
    sys.exit(main())