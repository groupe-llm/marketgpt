"""Browser acceptance journey against the built app; optional system Chromium + playwright."""

import argparse
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from contextlib import contextmanager
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


@contextmanager
def server(command, env):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    process = subprocess.Popen([*command, str(port)], env=env)
    url = f"http://127.0.0.1:{port}/"
    try:
        for _ in range(150):
            try:
                with urllib.request.urlopen(url, timeout=0.3):
                    break
            except OSError:
                if process.poll() is not None:
                    raise RuntimeError("Server exited") from None
                time.sleep(0.1)
        yield url
    finally:
        process.terminate()
        process.wait(timeout=10)


def test(root, shots):
    shots.mkdir(exist_ok=True, parents=True)
    env = {**os.environ, "HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1"}
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=os.environ.get("CHROMIUM") or shutil.which("chromium"),
            args=["--no-sandbox"],
        )
        page = browser.new_page(viewport={"width": 1440, "height": 1080}, reduced_motion="reduce")
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.route(
            "**/*",
            lambda route: (
                route.continue_()
                if route.request.url.startswith(("http://127.0.0.1:", "blob:", "data:"))
                else route.abort()
            ),
        )

        def click(text):
            page.get_by_role("button", name=text, exact=True).click()

        with server([sys.executable, "packages/evaluation/tests/browser_fixture.py"], env) as url:
            page.goto(url + "#lab")
            click("Expériences")
            page.get_by_label("Nom de l'expérience").fill("Synthetic validation fixture")
            page.get_by_label("Séances", exact=True).select_option("20")
            click("Vérifier les prérequis")
            click("Lancer l'expérience")
            expect(page.locator(".meta strong")).to_have_text("Terminée", timeout=60000)
            page.screenshot(path=shots / "experiments.png")
            click("Vue d'ensemble")
            expect(page.get_by_text("Performances comparées")).to_be_visible()
            page.locator("canvas").first.wait_for()
            expect(page.get_by_text("Repli depuis le sommet", exact=True).last).to_be_visible()
            expect(page.get_by_text("Exposition réalisée à la clôture")).to_be_visible()
            overview = page.locator(".chart-frame").first
            overview.get_by_role("button", name="20 s.", exact=True).click()
            with page.expect_download() as exported:
                overview.get_by_role("button", name="CSV", exact=True).click()
            csv_path = root / "chart.csv"
            exported.value.save_as(csv_path)
            assert len(csv_path.read_text().splitlines()) == 22
            with page.expect_download() as image:
                overview.get_by_role("button", name="PNG", exact=True).click()
            png_path = root / "chart.png"
            image.value.save_as(png_path)
            assert png_path.read_bytes().startswith(bytes.fromhex("89504e470d0a1a0a"))
            click("Mode présentation")
            expect(overview.get_by_role("button", name="PNG", exact=True)).to_have_count(0)
            click("Mode recherche")
            page.screenshot(path=shots / "overview.png")
            click("Qualité des réponses")
            expect(page.get_by_text("Mêmes indices, même portefeuille")).to_be_visible()
            page.screenshot(path=shots / "intelligence.png")
            click("Rejouer les décisions")
            click("Suivante →")
            expect(page.get_by_role("button", name="Révéler le résultat observé")).to_be_visible()
            assert page.get_by_text("Clôture suivante", exact=True).count() == 0
            page.screenshot(path=shots / "replay-before.png")
            click("Révéler le résultat observé")
            expect(page.get_by_text("Parts échangées")).to_be_visible()
            expect(page.get_by_text("Clôture suivante", exact=True)).to_have_count(1)
            page.locator(".outcome").scroll_into_view_if_needed()
            page.screenshot(path=shots / "replay-after.png")
            click("Passer à la séance suivante →")
            expect(page.get_by_role("button", name="Révéler le résultat observé")).to_be_visible()
            assert page.get_by_text("Clôture suivante", exact=True).count() == 0
            with page.expect_download() as downloaded:
                click("Exporter")
            bundle = root / "saved.json"
            downloaded.value.save_as(bundle)
        env.update(
            MARKETGPT_ARCHIVE=str(root / "absent.json"),
            MARKETGPT_LAB_DB=str(root / "defence.sqlite3"),
            MARKETGPT_TRAIN_CONFIG=str(root / "absent-model.json"),
        )
        with server(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "marketgpt_api.offline:app",
                "--host",
                "127.0.0.1",
                "--port",
            ],
            env,
        ) as url:
            page.goto(url + "#lab")
            page.locator("input[type=file]").set_input_files(bundle)
            expect(page.get_by_text("Bundle importé", exact=True)).to_be_visible()
            click("Rejouer les décisions")
            click("Révéler le résultat observé")
            expect(page.get_by_text("Parts échangées")).to_be_visible()
            page.reload()
            expect(page.get_by_text("Bundle importé", exact=True)).to_be_visible()
            page.set_viewport_size({"width": 390, "height": 844})
            click("Rejouer les décisions")
            click("Révéler le résultat observé")
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            page.screenshot(path=shots / "offline-mobile.png")
            response = page.request.post(url + "api/research/experiments", data={})
            assert response.status in (404, 405)
        browser.close()
        assert not errors, errors


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--screenshots", type=Path, required=True)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        test(Path(tmp), args.screenshots)
    print("PASS · creation through offline import, reload and mobile replay")
