"""Run the Jigsaw package against a Puzzary checkout with Playwright."""
from __future__ import annotations

import base64
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path


PACKAGE_ROOT = Path(__file__).resolve().parents[1]
CORE_ROOT = Path(os.environ["PUZZARY_CORE_ROOT"]).resolve()
sys.path.insert(0, str(CORE_ROOT))
qa_root = Path(tempfile.mkdtemp(prefix="puzzary-jigsaw-live-"))
os.environ.update({
    "DATABASE_URL": f"sqlite:///{(qa_root / 'jigsaw.sqlite').as_posix()}",
    "SESSION_SECRET": "isolated-jigsaw-live-secret",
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
image = f"data:image/png;base64,{base64.b64encode(png).decode()}"
plugin = get_puzzle_type("jigsaw")
generated = plugin.generator("live", "easy", None, "jigsaw-live", {"image_data": image, "image_alt": "Test pattern", "piece_grid": "3x3"})

Base.metadata.drop_all(engine); Base.metadata.create_all(engine)
with SessionLocal() as db:
    user = User(display_name="Jigsaw Player", is_admin=True, is_active=True, session_version=1, password_hash=hash_password("Account-test-123"))
    db.add(user); db.flush(); user_id = user.id
    db.add(Puzzle(id="jigsaw-live", puzzle_type="jigsaw", title=generated.title, theme="qa", difficulty="easy", prompt=generated.prompt,
                  print_payload=generated.print_payload, play_payload=generated.play_payload, solution_payload=generated.solution_payload,
                  puzzle_metadata=generated.metadata, source="test", created_by_id=user_id))
    db.commit()

payload = base64.b64encode(json.dumps({"user_id": user_id, "session_version": 1}).encode())
cookie = TimestampSigner(SESSION_SECRET).sign(payload).decode()
base = "http://127.0.0.1:8913"
server = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8913"], cwd=CORE_ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
try:
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        context = browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
        context.add_cookies([{"name": "session", "value": cookie, "url": base}])
        for _ in range(100):
            try:
                if context.request.get(base + "/health").ok: break
            except Exception: time.sleep(.1)
        else: raise RuntimeError("Jigsaw QA server did not start")

        editor = context.new_page(); editor.set_default_timeout(5000); assert editor.goto(base + "/admin/generate").ok
        editor.locator("[data-puzzle-type]").select_option("jigsaw")
        editor.locator("[data-wizard-next]").click(); editor.locator("[data-wizard-next]").click()
        assert editor.locator(".jigsaw-editor").is_visible()
        editor.locator("[data-jigsaw-file]").set_input_files({"name": "fixture.png", "mimeType": "image/png", "buffer": png})
        editor.locator("[data-jigsaw-message]").filter(has_text="Image ready").wait_for()
        assert editor.locator('[name="gen_image_data"]').input_value().startswith("data:image/")
        assert editor.locator(".jigsaw-editor-advanced").evaluate("node => !node.open")
        editor.locator("[data-wizard-next]").click(); editor.locator("[data-wizard-next]").click()
        with editor.expect_navigation(): editor.locator("[data-wizard-submit]").click()
        assert "/puzzles/" in editor.url
        editor.close()

        page = context.new_page(); page.set_default_timeout(6000); response = page.goto(base + "/puzzles/jigsaw-live"); assert response.ok
        assert page.locator("[data-piece]").count() == 9
        page.locator('[data-piece="p1"]').click(); page.locator('[data-slot="s1-1"]').click()
        page.wait_for_timeout(300); page.reload()
        assert page.locator('[data-slot="s1-1"] [data-piece="p1"]').count() == 1
        assert page.locator(".jigsaw-status").inner_text().startswith("1 of 9")

        page.locator('[data-piece="p2"]').click(); page.locator('[data-slot="s2-2"]').click()
        assert "different position" in page.locator(".jigsaw-status").inner_text()
        page.locator('[data-piece="p2"]').drag_to(page.locator('[data-slot="s1-2"]'))
        page.wait_for_timeout(250); assert page.locator('[data-slot="s1-2"] [data-piece="p2"]').count() == 1
        page.locator('[data-slot="s1-2"] [data-piece="p2"]').click()
        page.wait_for_timeout(250); page.reload()
        assert page.locator('.jigsaw-tray [data-piece="p2"]').count() == 1
        page.locator('[data-piece="p2"]').click(); page.locator('[data-slot="s1-2"]').click()

        for index in range(3, 10):
            row = (index - 1) // 3 + 1; column = (index - 1) % 3 + 1
            page.locator(f'[data-piece="p{index}"]').click(); page.locator(f'[data-slot="s{row}-{column}"]').click()
        completion_status = page.locator(".jigsaw-status").inner_text()
        assert "Jigsaw complete" in completion_status, (completion_status, page.locator(".jigsaw-tray [data-piece]").count())
        page.wait_for_timeout(350); page.reload()
        assert page.locator(".jigsaw-tray [data-piece]").count() == 0
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        printable = context.request.get(base + "/puzzles/jigsaw-live/print/render")
        assert printable.ok and "jigsaw-print-grid" in printable.text()
        browser.close()
finally:
    if server.poll() is None:
        server.terminate(); server.wait(timeout=15)

print("Jigsaw guided upload, tap and drag placement, incorrect-position feedback, removal, persistent completion, print fallback, and mobile layout passed.")
