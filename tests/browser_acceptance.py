"""Real-browser verification and capture for the workspace navigation."""
import argparse
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
from time import monotonic, sleep
from urllib.error import URLError
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]


def section(page, number):
    sidebar = page.get_by_test_id("stSidebar")
    button = sidebar.locator(f".st-key-nav-section-{number} button")
    bounds = button.bounding_box()
    if bounds is None or bounds["x"] + bounds["width"] <= 0:
        opener = page.get_by_test_id("stExpandSidebarButton")
        if not opener.is_visible():
            control = page.get_by_test_id("stSidebarCollapsedControl")
            opener = control.locator("button") if control.locator("button").count() else control
        opener.click(timeout=10000)
    button.click(timeout=12000)
    return sidebar


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--executable", required=True)
    parser.add_argument("--screenshots", type=Path)
    parser.add_argument("--connected", action="store_true")
    args = parser.parse_args()
    if args.screenshots:
        args.screenshots.mkdir(parents=True, exist_ok=True)

    def capture(page, filename):
        if args.screenshots:
            page.screenshot(path=str(args.screenshots / filename), animations="disabled", full_page=True)

    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    env = os.environ | {"GEMINI_API_KEY": "", "GEMINI_FREE_TIER_CONFIRMED": "false"}
    start = monotonic()
    process = subprocess.Popen(
        [sys.executable, "-B", "-m", "streamlit", "run", "app.py",
         "--server.headless", "true", "--server.address", "127.0.0.1", "--server.port", str(port),
         "--browser.gatherUsageStats", "false"],
        cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    try:
        while monotonic() - start < 25:
            if process.poll() is not None:
                raise RuntimeError("Streamlit exited before responding.")
            try:
                with urlopen(f"{url}/_stcore/health", timeout=1) as response:
                    if response.status == 200:
                        break
            except (URLError, TimeoutError):
                sleep(.15)
        else:
            raise RuntimeError("Streamlit health check timed out.")
        health_seconds = round(monotonic() - start, 3)
        viewports = {"desktop": (1440, 900), "tablet": (768, 1024), "mobile": (390, 844)}
        results = {}
        with sync_playwright() as engine:
            browser = engine.chromium.launch(executable_path=args.executable, headless=True)
            for name, (width, height) in viewports.items():
                page = browser.new_page(viewport={"width": width, "height": height},
                                        is_mobile=name == "mobile", has_touch=name != "desktop")
                errors = []
                page.on("pageerror", lambda error: errors.append(str(error)))
                tick = monotonic()
                page.goto(url)
                page.get_by_role("heading", name="Plateforme d’intelligence financière marocaine", exact=True).wait_for(timeout=35000)
                overview_seconds = round(monotonic() - tick, 3)
                page.locator(".js-plotly-plot").first.wait_for()
                if args.connected:
                    page.get_by_role("heading", name="L’essentiel du marché").wait_for()
                    if name == "desktop":
                        page.get_by_text("Couverture et audit des anomalies", exact=True).click()
                        with page.expect_download() as download:
                            page.get_by_role("button", name="Télécharger l’audit CSV").click()
                        assert download.value.suggested_filename == "audit-anomalies.csv"
                        capture(page, "08-audit-hebdomadaire.png")
                assert page.get_by_test_id("stMain").evaluate("(node) => getComputedStyle(node).backgroundColor") == "rgb(8, 15, 28)"
                if name == "desktop":
                    page.set_viewport_size({"width": width, "height": 1700})
                    page.get_by_test_id("stMain").evaluate("(node) => { node.scrollTop = 0; }")
                    capture(page, "01-tableau-de-bord.png")
                    page.set_viewport_size({"width": width, "height": height})
                    if args.connected:
                        section(page, 3).get_by_role("button", name="Laboratoire de scénarios", exact=True).click()
                        page.get_by_text("Composer un scénario sur les données validées", exact=True).click()
                        page.get_by_text("Remplacer la variation observée", exact=True).click()
                        page.get_by_text("Actif net total hypothétique", exact=True).wait_for()
                        with page.expect_download() as download:
                            page.get_by_role("button", name="Télécharger la simulation").click()
                        assert download.value.suggested_filename == "simulation-rassid.csv"
                        capture(page, "09-simulation.png")
                        section(page, 0)
                        page.get_by_role("heading", name="L’essentiel du marché").wait_for()
                if name == "tablet":
                    capture(page, "06-tableau-de-bord-tablette.png")
                if name == "mobile":
                    capture(page, "07-tableau-de-bord-mobile.png")
                assert page.title() == "RASSID AI"
                assert page.locator("link[rel~=icon]").last.get_attribute("href").startswith("data:image/svg+xml;base64,")
                mark = page.get_by_test_id("stMain").get_by_role("img", name="RASSID AI · رصيد")
                assert mark.evaluate("(node) => node.complete && node.naturalWidth > 0")
                if name == "desktop":
                    sidebar_mark = page.get_by_test_id("stSidebar").get_by_role("img", name="RASSID AI · رصيد")
                    assert sidebar_mark.evaluate("(node) => node.complete && node.naturalWidth > 0")
                    if args.connected:
                        page.get_by_role("button", name="Examiner Monétaire", exact=True).first.click()
                        page.get_by_role("heading", name="Centre d’investigation IA", exact=True).wait_for()
                        guide = page.locator("details").filter(has=page.locator("summary").get_by_text("Votre parcours d’analyse", exact=True))
                        if guide.get_attribute("open") is None:
                            guide.locator("summary").click()
                        next_step = guide.get_by_role("button", name="Vérifier les sources et la couverture", exact=True)
                        next_step.click()
                        page.get_by_role("heading", name="Qualité des données", exact=True).wait_for()
                        sidebar = section(page, 2)
                        sidebar.get_by_role("button", name="Détection des anomalies", exact=True).click()
                        page.get_by_role("button", name="Analyser l’historique mensuel", exact=True).click()
                        page.get_by_text("Couverture et audit des anomalies", exact=True).click()
                        with page.expect_download() as download:
                            page.get_by_role("button", name="Télécharger l’audit CSV").click()
                        assert download.value.suggested_filename == "audit-anomalies.csv"
                        capture(page, "10-audit-mensuel.png")
                sidebar = section(page, 1)
                sidebar.get_by_role("button", name="Analyse du marché", exact=True).wait_for()
                page.get_by_role("heading", name="Intelligence financière", exact=True).wait_for()
                assert sidebar.get_by_role("button", name="Radar de risque", exact=True).count() == 0
                if name in ("desktop", "mobile"):
                    capture(page, "02-intelligence-financiere.png" if name == "desktop" else "05-navigation-mobile.png")
                if name == "desktop":
                    sidebar.get_by_role("button", name="Analyse des corrélations", exact=True).click()
                    page.get_by_text("Examiner une paire de catégories", exact=True).wait_for()
                    expect(page.locator(".js-plotly-plot")).to_have_count(3)
                    expect(page.locator(".ytitle").filter(has_text="Corrélation glissante")).to_be_visible()
                    page.get_by_text("Chaque paire repose", exact=False).scroll_into_view_if_needed()
                    expect(page.get_by_test_id("stDataFrame").first).to_be_visible(timeout=20000)
                    if args.connected:
                        sidebar.get_by_role("button", name="Analyse historique", exact=True).click()
                        page.get_by_text("Mesure de l’évolution historique", exact=True).wait_for()
                        sidebar.get_by_role("button", name="Analyse des flux", exact=True).click()
                        page.get_by_text("Analyse approfondie des flux", exact=True).click()
                        page.get_by_text("Vérifier si le mouvement se répète", exact=False).first.wait_for()
                        sidebar.get_by_role("button", name="Analyse des portefeuilles", exact=True).click()
                        page.get_by_text("Concentration des actifs", exact=True).click()
                        page.get_by_text("part publiée la plus élevée", exact=False).wait_for()
                section(page, 2)
                if name == "mobile":
                    page.get_by_test_id("stSidebarCollapseButton").click()
                page.get_by_role("button", name="Ouvrir la surveillance", exact=True).click()
                page.get_by_role("button", name="Afficher les signaux de risque", exact=True).click()
                page.locator(".js-plotly-plot").first.wait_for()
                assert page.get_by_test_id("stMain").evaluate("(node) => getComputedStyle(node).backgroundColor") == "rgb(8, 15, 28)"
                if name == "desktop":
                    capture(page, "03-surveillance-des-risques.png")
                section(page, 3)
                page.get_by_role("heading", name="Assistant RASSID", exact=True).wait_for()
                if name == "desktop":
                    page.get_by_role("button", name="Comment évolue le marché des OPCVM ?", exact=True).click()
                    page.get_by_text("Étapes d’exécution", exact=True).wait_for()
                    page.get_by_text("Sources et preuves", exact=True).click()
                    page.set_viewport_size({"width": width, "height": 2000})
                    page.get_by_test_id("stMain").evaluate("(node) => { node.scrollTop = 0; }")
                    capture(page, "04-assistant-rassid.png")
                    page.set_viewport_size({"width": width, "height": height})
                    if args.connected:
                        sidebar.get_by_role("button", name="Analyse prédictive", exact=True).click()
                        page.get_by_role("heading", name="Erreurs en validation chronologique", exact=True).wait_for()
                section(page, 4)
                if name == "mobile":
                    page.get_by_test_id("stSidebarCollapseButton").click()
                page.get_by_role("heading", name="Rapports financiers intelligents", exact=True).wait_for()
                generate = page.get_by_role("button", name="Générer le rapport", exact=True)
                expect(generate).to_be_enabled(timeout=30000)
                if name == "desktop":
                    generate.click()
                    expect(page.get_by_role("button", name="Télécharger PDF", exact=True)).to_be_visible(timeout=30000)
                section(page, 5)
                if name == "mobile":
                    page.get_by_test_id("stSidebarCollapseButton").click()
                page.get_by_role("heading", name="Qualité des données", exact=True).wait_for()
                expect(page.get_by_test_id("stDataFrame").first).to_be_visible(timeout=20000)
                section(page, 0)
                page.get_by_role("heading", name="Plateforme d’intelligence financière marocaine", exact=True).wait_for()
                if name == "mobile":
                    page.get_by_test_id("stSidebarCollapseButton").click()
                expect(page.get_by_test_id("stException")).to_have_count(0)
                css_width, overflow = page.evaluate("[window.innerWidth, document.documentElement.scrollWidth - window.innerWidth]")
                if overflow > 2 or errors:
                    raise AssertionError(f"{name}: page overflow {overflow}px or errors {errors}")
                if args.connected and name == "desktop":
                    page.get_by_test_id("stSidebar").get_by_text("Langue", exact=True).click()
                    page.get_by_test_id("stSidebar").get_by_text("English", exact=True).click()
                    page.get_by_role("heading", name="Moroccan Financial Intelligence Platform", exact=True).wait_for()
                    page.get_by_role("heading", name="L’essentiel du marché").wait_for()
                    expect(page.get_by_test_id("stException")).to_have_count(0)
                results[name] = {"viewport": [width, height], "css_width": css_width, "overview_seconds": overview_seconds,
                                 "page_overflow_px": overflow, "visited": 6, "page_errors": len(errors)}
                page.close()
            browser.close()
        print(json.dumps({"health_seconds": health_seconds, "viewports": results}, indent=2))
    finally:
        if os.name == "nt" and process.poll() is None:
            subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
        elif process.poll() is None:
            process.terminate()
        process.wait(timeout=15)


if __name__ == "__main__":
    main()
