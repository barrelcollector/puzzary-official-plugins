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
puzzle_svg = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 300 300"><rect width="300" height="300" fill="#246"/><circle cx="150" cy="150" r="105" fill="#e95"/><path d="M0 250L100 100L200 230L300 80V300H0Z" fill="#7c9"/></svg>'
puzzle_image = f"data:image/svg+xml;base64,{base64.b64encode(puzzle_svg).decode()}"
plugin = get_puzzle_type("jigsaw")
generated = plugin.generator("live", "easy", None, "jigsaw-live", {"image_data": puzzle_image, "image_alt": "Test pattern", "piece_grid": "3x3", "edge_style": "traditional", "edge_complexity": "bold", "show_reference": "shown", "reference_opacity": 45})
rectangular = plugin.generator("rectangular", "easy", None, "jigsaw-rect", {"image_data": puzzle_image, "image_alt": "Rectangular test pattern", "piece_grid": "3x3", "edge_style": "rectangular", "show_reference": "hidden"})

Base.metadata.drop_all(engine); Base.metadata.create_all(engine)
with SessionLocal() as db:
    user = User(display_name="Jigsaw Player", is_admin=True, is_active=True, session_version=1, password_hash=hash_password("Account-test-123"))
    db.add(user); db.flush(); user_id = user.id
    db.add(Puzzle(id="jigsaw-live", puzzle_type="jigsaw", title=generated.title, theme="qa", difficulty="easy", prompt=generated.prompt,
                  print_payload=generated.print_payload, play_payload=generated.play_payload, solution_payload=generated.solution_payload,
                  puzzle_metadata=generated.metadata, source="test", created_by_id=user_id))
    db.add(Puzzle(id="jigsaw-rect", puzzle_type="jigsaw", title=rectangular.title, theme="qa", difficulty="easy", prompt=rectangular.prompt,
                  print_payload=rectangular.print_payload, play_payload=rectangular.play_payload, solution_payload=rectangular.solution_payload,
                  puzzle_metadata=rectangular.metadata, source="test", created_by_id=user_id))
    db.commit()

payload = base64.b64encode(json.dumps({"user_id": user_id, "session_version": 1}).encode())
cookie = TimestampSigner(SESSION_SECRET).sign(payload).decode()
base = "http://127.0.0.1:8913"
server = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8913"], cwd=CORE_ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
try:
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        context = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True)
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
        assert "/puzzles/" in editor.url, (editor.url, editor.locator("body").inner_text()[:2000])
        editor.close()

        page = context.new_page(); page.set_default_timeout(6000)
        page.add_init_script("""DataTransfer.prototype.__originalSetDragImage = DataTransfer.prototype.setDragImage; DataTransfer.prototype.setDragImage = function(element,x,y) { const context=element.getContext?.('2d'); const pixels=context?.getImageData(0,0,element.width,element.height).data || []; let visible=0; for(let index=3;index<pixels.length;index+=4) if(pixels[index]) { visible++; break; } window.__jigsawDragImage={tag:element.tagName,width:element.width,height:element.height,x,y,visible}; return this.__originalSetDragImage(element,x,y); };""")
        response = page.goto(base + "/puzzles/jigsaw-live"); assert response.ok
        assert page.locator("[data-piece]").count() == 9
        assert page.locator(".jigsaw-drag-preview").count() == 9
        assert page.locator(".jigsaw-drag-preview").evaluate_all("nodes => nodes.every(node => getComputedStyle(node).display === 'none')")
        assert page.locator("[data-jigsaw-image]").is_visible()
        assert page.locator("[data-jigsaw-reference-toggle]").get_attribute("aria-pressed") == "true"
        assert page.locator("[data-jigsaw-reference-opacity]").input_value() == "45"
        assert float(page.locator(".jigsaw-board").evaluate("node => getComputedStyle(node).getPropertyValue('--reference-opacity').trim()")) == .45
        page.locator("[data-jigsaw-reference-toggle]").click(); assert page.locator("[data-jigsaw-image]").is_hidden()
        page.locator("[data-jigsaw-reference-toggle]").click(); page.locator("[data-jigsaw-reference-opacity]").fill("70")
        page.locator("[data-jigsaw-reference-opacity]").dispatch_event("input")
        page.reload(); assert page.locator("[data-jigsaw-reference-opacity]").input_value() == "70"
        piece_mask = page.locator('[data-piece="p1"]').evaluate("node => node.style.getPropertyValue('--piece-mask')")
        assert "data:image/svg+xml" in piece_mask and "preserveAspectRatio%3D%22none%22" in piece_mask
        board_box = page.locator(".jigsaw-board").bounding_box(); assert board_box
        assert board_box["x"] >= 0 and board_box["x"] + board_box["width"] <= 390
        assert board_box["y"] + board_box["height"] <= 844
        assert len(page.locator(".jigsaw-tray").evaluate("node => getComputedStyle(node).gridTemplateColumns.split(' ')")) == 3
        assert page.locator(".jigsaw-tray").evaluate("node => getComputedStyle(node).maxHeight") == "288px"
        page.locator('[data-piece="p1"]').click(); page.locator('[data-slot="s1-1"]').click()
        page.wait_for_timeout(300); page.reload()
        assert page.locator('[data-slot="s1-1"] [data-piece="p1"]').count() == 1
        assert page.locator('[data-slot="s1-1"]').evaluate("node => node.classList.contains('is-filled')")
        assert page.locator('[data-piece="p1"]').evaluate("node => getComputedStyle(node).opacity") == "0"
        assert page.locator("[data-jigsaw-assembled]").evaluate("node => node.width >= node.clientWidth * 1.9")
        assert page.locator("[data-jigsaw-assembled]").evaluate("node => [...node.getContext('2d').getImageData(0,0,node.width,node.height).data].some((value,index) => index % 4 === 3 && value > 0)")
        assert page.locator(".jigsaw-status").inner_text().startswith("1 of 9")

        page.locator('[data-piece="p2"]').click(); page.locator('[data-slot="s2-2"]').click()
        assert "different position" in page.locator(".jigsaw-status").inner_text()
        data_transfer = page.evaluate_handle("new DataTransfer()")
        page.locator('[data-piece="p2"]').dispatch_event("dragstart", {"dataTransfer": data_transfer, "clientX": 120, "clientY": 400})
        page.locator('[data-piece="p2"]').dispatch_event("drag", {"dataTransfer": data_transfer, "clientX": 210, "clientY": 330})
        active_preview = page.locator('.jigsaw-drag-preview.is-active')
        assert active_preview.count() == 1
        assert active_preview.evaluate("node => getComputedStyle(node).zIndex") == "1000"
        active_box = active_preview.bounding_box(); assert active_box
        assert abs((active_box["x"] + active_box["width"] / 2) - 210) <= 2
        assert abs((active_box["y"] + active_box["height"] / 2) - 330) <= 2
        page.locator('[data-piece="p2"]').dispatch_event("dragend", {"dataTransfer": data_transfer})
        assert page.locator('.jigsaw-drag-preview.is-active').count() == 0
        assert page.locator(".jigsaw-drag-preview").evaluate_all("nodes => nodes.every(node => getComputedStyle(node).display === 'none')")
        page.locator('[data-piece="p2"]').drag_to(page.locator('[data-slot="s1-2"]'))
        drag_image = page.evaluate("window.__jigsawDragImage")
        assert drag_image["tag"] == "CANVAS"
        assert drag_image["visible"] == 0 and drag_image["width"] == drag_image["height"] == 1
        assert page.locator(".jigsaw-drag-preview").count() == 9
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
        seam_alpha = page.locator("[data-jigsaw-assembled]").evaluate("""node => { const context=node.getContext('2d'), data=context.getImageData(0,0,node.width,node.height).data; const xs=[Math.round(node.width/3),Math.round(node.width*2/3)], ys=[Math.round(node.height/3),Math.round(node.height*2/3)]; const values=[]; for(const x of xs) for(let y=4;y<node.height-4;y++) values.push(data[(y*node.width+x)*4+3]); for(const y of ys) for(let x=4;x<node.width-4;x++) values.push(data[(y*node.width+x)*4+3]); return {minimum:Math.min(...values),low:values.filter(value => value < 245).length,total:values.length}; }""")
        assert seam_alpha["minimum"] >= 245, seam_alpha
        page.wait_for_timeout(350); page.reload()
        assert page.locator(".jigsaw-tray [data-piece]").count() == 0
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        printable = context.request.get(base + "/puzzles/jigsaw-live/print/render")
        assert printable.ok and "jigsaw-print-paths" in printable.text()
        rect_page = context.new_page(); rect_page.set_default_timeout(6000); assert rect_page.goto(base + "/puzzles/jigsaw-rect").ok
        assert rect_page.locator("[data-jigsaw-reference-toggle]").count() == 0
        for index in range(1, 10):
            row = (index - 1) // 3 + 1; column = (index - 1) % 3 + 1
            rect_page.locator(f'[data-piece="p{index}"]').click(); rect_page.locator(f'[data-slot="s{row}-{column}"]').click()
        rect_alpha = rect_page.locator("[data-jigsaw-assembled]").evaluate("""node => { const data=node.getContext('2d').getImageData(0,0,node.width,node.height).data; const values=[]; for(const x of [Math.round(node.width/3),Math.round(node.width*2/3)]) for(let y=4;y<node.height-4;y++) values.push(data[(y*node.width+x)*4+3]); return Math.min(...values); }""")
        assert rect_alpha >= 245, rect_alpha
        assert "jigsaw-print-grid" in context.request.get(base + "/puzzles/jigsaw-rect/print/render").text()
        rect_page.close()
        browser.close()
finally:
    if server.poll() is None:
        server.terminate(); server.wait(timeout=15)

print("Jigsaw varied geometry, seamless 2x-DPR assembly, persisted reference overlay, drag placement, completion, print paths, and mobile layout passed.")
