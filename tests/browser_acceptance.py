"""Optional real-browser smoke test using a locally installed Chromium browser."""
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

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--executable", required=True)
    args = parser.parse_args()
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
        viewports = {"desktop": (1440, 900), "tablet": (820, 1180), "mobile": (390, 844)}
        results = {}
        with sync_playwright() as engine:
            browser = engine.chromium.launch(executable_path=args.executable, headless=True)
            for name, (width, height) in viewports.items():
                tab = browser.new_page(viewport={"width": width, "height": height},
                                       is_mobile=name == "mobile", has_touch=name != "desktop")
                problems = []
                tab.on("pageerror", lambda error: problems.append(str(error)))
                tick = monotonic()
                tab.goto(url)
                tab.get_by_role("tab", name="Overview", exact=True).wait_for(timeout=35000)
                panel = tab.get_by_role("tabpanel").filter(visible=True)
                panel.get_by_text("Latest observation", exact=False).first.wait_for(timeout=35000)
                overview_seconds = round(monotonic() - tick, 3)
                tab.get_by_role("tab", name="Data Quality Center", exact=True).click()
                panel.get_by_text("Validated historical dataset", exact=False).first.wait_for()
                tab.get_by_role("button", name="Download coverage inventory", exact=True).wait_for()
                tab.get_by_role("tab", name="Financial Reports", exact=True).click()
                tab.get_by_role("button", name="Generate report", exact=True).wait_for()
                tab.get_by_role("tab", name="Executive Dashboard", exact=True).click()
                tab.get_by_text("Latest weekly report", exact=True).wait_for()
                css_width, overflow = tab.evaluate(
                    "[window.innerWidth, document.documentElement.scrollWidth - window.innerWidth]"
                )
                if overflow > 2 or problems:
                    raise AssertionError(f"{name}: horizontal page overflow {overflow}px or errors {problems}")
                results[name] = {"viewport": [width, height], "css_width": css_width, "overview_seconds": overview_seconds,
                                 "page_overflow_px": overflow, "visited": 4, "page_errors": len(problems)}
                tab.close()
            browser.close()
        metrics = {"health_seconds": health_seconds, "viewports": results}
        if os.name == "nt":
            output = subprocess.check_output(
                ["powershell", "-NoProfile", "-Command",
                 f"$live = Get-NetTCPConnection -LocalPort {port} -State Listen | Select-Object -First 1; "
                 "(Get-Process -Id $live.OwningProcess).WorkingSet64"],
                text=True,
            )
            metrics["server_working_set_bytes"] = int(output.strip())
        print(json.dumps(metrics, indent=2))
    finally:
        if os.name == "nt" and process.poll() is None:
            subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
        elif process.poll() is None:
            process.terminate()
        process.wait(timeout=15)


if __name__ == "__main__":
    main()
