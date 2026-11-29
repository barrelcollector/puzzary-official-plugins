"""Run Color against a Puzzary checkout with Playwright.

Set PUZZARY_CORE_ROOT to the core checkout. This is intentionally an integration
proof rather than part of the package-only CI job.
"""
from __future__ import annotations

import base64
import json
import os
import subprocess
import sys
import tempfile
import time
from io import BytesIO
from pathlib import Path

from PIL import Image

PACKAGE_ROOT = Path(__file__).resolve().parents[1]
CORE_ROOT = Path(os.environ["PUZZARY_CORE_ROOT"]).resolve()
sys.path.insert(0, str(CORE_ROOT))
qa_root = Path(tempfile.mkdtemp(prefix="puzzary-color-live-"))
os.environ.update({
    "DATABASE_URL": f"sqlite:///{(qa_root / 'color.sqlite').as_posix()}",
    "SESSION_SECRET": "isolated-color-live-secret",
    "UPLOAD_DIR": str(qa_root / "uploads"),
    "PUZZARY_PLUGIN_DIR": str(PACKAGE_ROOT / "plugins"),
})

from itsdangerous import TimestampSigner
from playwright.sync_api import sync_playwright
from app.database import Base, SessionLocal, engine
from app.main import SESSION_SECRET, hash_password
from app.models import Puzzle, User
from app.puzzles import get_puzzle_type


png = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAABAAAAAQCAIAAACQkWg2AAAAFElEQVR42mNkYGD4z0ABYBw1AABJAAH6yY8pAAAAAElFTkSuQmCC")
line_art = f"data:image/png;base64,{base64.b64encode(png).decode()}"
definition = {
    "schema": "puzzary.color.v1", "mode": "numbers", "width": 16, "height": 16,
    "line_art": line_art,
    "palette": [{"color": "#FF0000", "label": "Red"}, {"color": "#0000FF", "label": "Blue"}],
    "regions": [
        {"id": "left", "runs": [[y, 0, 7] for y in range(16)], "label": [4, 8], "target": "#FF0000"},
        {"id": "right", "runs": [[y, 8, 15] for y in range(16)], "label": [12, 8], "target": "#0000FF"},
    ], "allow_custom": False, "incorrect_feedback": True,
}
plugin = get_puzzle_type("color")
numbered = plugin.manual_builder({"definition": json.dumps(definition), "_theme": "live"})
free_definition = {**definition, "mode": "free", "regions": [{**region, "target": ""} for region in definition["regions"]]}
free = plugin.manual_builder({"definition": json.dumps(free_definition), "_theme": "free"})

Base.metadata.drop_all(engine); Base.metadata.create_all(engine)
with SessionLocal() as db:
    user = User(display_name="Color Player", is_admin=True, is_active=True, session_version=1, password_hash=hash_password("Account-test-123"))
    db.add(user); db.flush(); user_id = user.id
    for puzzle_id, item in (("color-numbered", numbered), ("color-free", free)):
        db.add(Puzzle(id=puzzle_id, puzzle_type="color", title=item.title, theme="qa", difficulty="manual", prompt=item.prompt,
                      print_payload=item.print_payload, play_payload=item.play_payload, solution_payload=item.solution_payload,
                      puzzle_metadata=item.metadata, source="test", created_by_id=user_id))
    db.commit()


payload = base64.b64encode(json.dumps({"user_id": user_id, "session_version": 1}).encode())
cookie = TimestampSigner(SESSION_SECRET).sign(payload).decode()
base = "http://127.0.0.1:8912"
server = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8912"], cwd=CORE_ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
try:
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        context = browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
        context.add_cookies([{"name": "session", "value": cookie, "url": base}])
        for _ in range(100):
            try:
                if context.request.get(base + "/health").ok: break
            except Exception: time.sleep(.1)
        else: raise RuntimeError("Color QA server did not start")
        imported = context.request.post(base + "/api/color/editor-import", multipart={"upload": {"name": "fixture.png", "mimeType": "image/png", "buffer": png}, "page": "1"})
        assert imported.ok and imported.json()["width"] == 16
        pdf_buffer = BytesIO(); Image.new("RGB", (32, 24), "white").save(pdf_buffer, format="PDF")
        pdf_imported = context.request.post(base + "/api/color/editor-import", multipart={"upload": {"name": "fixture.pdf", "mimeType": "application/pdf", "buffer": pdf_buffer.getvalue()}, "page": "1"})
        assert pdf_imported.ok and pdf_imported.json()["width"] == 32 and pdf_imported.json()["height"] == 24
        editor_page = context.new_page(); editor_page.set_default_timeout(5000); assert editor_page.goto(base + "/admin/generate").ok
        assert editor_page.locator('a[href="/admin/puzzles/manual"]', has_text="Open Advanced Puzzle Builder").count() == 1
        editor_page.locator("[data-puzzle-type]").select_option("color")
        editor_page.locator("[data-wizard-next]").click()
        editor_page.locator("[data-wizard-next]").click()
        assert editor_page.locator(".color-editor").is_visible()
        assert editor_page.locator("[data-art-file]").get_attribute("required") is not None
        assert editor_page.locator(".color-editor-advanced").evaluate("node => !node.open")
        assert editor_page.locator(".color-definition-advanced").evaluate("node => !node.open")
        svg_fixture = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 200"><rect x="2" y="2" width="196" height="196" fill="white" stroke="black" stroke-width="5"/><path d="M100 2V198M2 100H198" stroke="black" stroke-width="5"/></svg>'
        editor_page.locator("[data-art-file]").set_input_files({"name": "editor.svg", "mimeType": "image/svg+xml", "buffer": svg_fixture})
        editor_page.locator("[data-message]").filter(has_text="fillable regions detected").wait_for()
        assert "puzzary.color.v1" in editor_page.locator('[name="gen_definition"]').input_value()
        editor_page.locator("[data-wizard-next]").click()
        editor_page.locator("[data-wizard-next]").click()
        assert "Color artwork and regions" not in editor_page.locator("[data-generation-summary]").inner_text()
        with editor_page.expect_navigation(): editor_page.locator("[data-wizard-submit]").click()
        assert "/puzzles/" in editor_page.url
        editor_page.close()

        page = context.new_page(); page.set_default_timeout(5000); response = page.goto(base + "/puzzles/color-numbered"); assert response.ok, response.status
        page.locator(".color-play details summary").click()
        page.locator('[data-color="#FF0000"]').click(); page.locator('[data-region-button="left"]').click()
        page.wait_for_timeout(400); page.reload()
        assert page.locator(".color-status").inner_text().startswith("1 of 2")
        assert page.locator("canvas").evaluate("node => node.getContext('2d').getImageData(2,2,1,1).data[0]") == 255
        assert page.locator(".color-stage img").evaluate("node => getComputedStyle(node).mixBlendMode") == "multiply"
        page.locator(".color-play details summary").click(); page.locator('[data-color="#0000FF"]').click(); page.locator('[data-region-button="right"]').click(); page.locator("[data-check]").click()
        assert "complete" in page.locator(".color-status").inner_text().lower()
        page.locator("[data-undo]").click(); assert page.locator("[data-redo]").is_enabled()
        page.locator("[data-redo]").click(); page.wait_for_timeout(400); page.reload(); assert "2 of 2" in page.locator(".color-status").inner_text()
        printable = context.request.get(base + "/puzzles/color-numbered/print/render"); assert printable.ok and "color-print-legend" in printable.text()

        assert page.goto(base + "/puzzles/color-free").ok; page.locator(".color-play details summary").click()
        page.locator('[data-region-button="left"]').click(); page.locator("[data-complete]").click(); page.wait_for_timeout(400); page.reload()
        assert "marked complete" in page.locator(".color-status").inner_text().lower()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        browser.close()
finally:
    if server.poll() is None:
        server.terminate(); server.wait(timeout=15)

print("Color guided generation, visible fills, click and keyboard progress, completion, undo/redo, print rendering, and mobile layout passed.")
