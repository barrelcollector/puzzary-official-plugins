"""Run Jigsaw with Playwright. Set PUZZARY_JIGSAW_WEBKIT=1 to also test WebKit touch taps."""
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
from playwright.sync_api import expect, sync_playwright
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
    peer = User(display_name="Jigsaw Peer", is_admin=True, is_active=True, session_version=1, password_hash=hash_password("Account-test-456"))
    db.add_all([user, peer]); db.flush(); user_id = user.id; peer_id = peer.id
    db.add(Puzzle(id="jigsaw-live", puzzle_type="jigsaw", title=generated.title, theme="qa", difficulty="easy", prompt=generated.prompt,
                  print_payload=generated.print_payload, play_payload=generated.play_payload, solution_payload=generated.solution_payload,
                  puzzle_metadata=generated.metadata, source="test", created_by_id=user_id))
    db.add(Puzzle(id="jigsaw-rect", puzzle_type="jigsaw", title=rectangular.title, theme="qa", difficulty="easy", prompt=rectangular.prompt,
                  print_payload=rectangular.print_payload, play_payload=rectangular.play_payload, solution_payload=rectangular.solution_payload,
                  puzzle_metadata=rectangular.metadata, source="test", created_by_id=user_id))
    db.commit()

def session_cookie(account_id):
    payload = base64.b64encode(json.dumps({"user_id": account_id, "session_version": 1}).encode())
    return TimestampSigner(SESSION_SECRET).sign(payload).decode()
base = "http://127.0.0.1:8913"
server = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8913"], cwd=CORE_ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
try:
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        context = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True)
        context.add_cookies([{"name": "session", "value": session_cookie(user_id), "url": base}])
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
        placed_size = page.locator('[data-slot="s1-1"]').bounding_box()
        tray_size = page.locator('[data-piece="p1"]').bounding_box()
        preview_size = page.locator('[data-piece-preview="p1"]').evaluate(
            "node => ({width: node.width, height: node.height})"
        )
        for dimension in ("width", "height"):
            assert abs(tray_size[dimension] - placed_size[dimension] * 1.2) < 1
            assert abs(tray_size[dimension] - preview_size[dimension]) < 1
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
        page.locator('[data-piece="p2"]').scroll_into_view_if_needed()
        page.evaluate("y => window.scrollBy(0, y - 80)", page.locator('[data-slot="s1-2"]').bounding_box()["y"])
        page.evaluate("delete window.__jigsawDragImage")
        page.locator('[data-piece="p2"]').drag_to(page.locator('[data-slot="s1-2"]'))
        drag_image = page.evaluate("window.__jigsawDragImage")
        assert drag_image["tag"] == "CANVAS"
        assert drag_image["visible"] == 0 and drag_image["width"] == drag_image["height"] == 1
        assert page.locator(".jigsaw-drag-preview").count() == 9
        page.wait_for_timeout(250); assert page.locator('[data-slot="s1-2"] [data-piece="p2"]').count() == 1, page.locator(".jigsaw-status").inner_text()
        page.locator('[data-slot="s1-2"] [data-piece="p2"]').click()
        page.wait_for_timeout(250); page.reload()
        assert page.locator('.jigsaw-tray [data-piece="p2"]').count() == 1
        page.locator('[data-piece="p2"]').click(); page.locator('[data-slot="s1-2"]').click()

        # Use browser-level touch input so native scrolling and pointer
        # capture participate in the test, including compatibility clicks.
        touch = context.new_cdp_session(page)

        def touch_at(kind, *points):
            touch.send("Input.dispatchTouchEvent", {
                "type": kind,
                "touchPoints": [{"x": x, "y": y, "id": index} for index, (x, y) in enumerate(points)],
            })

        def center(selector):
            box = page.locator(selector).bounding_box()
            assert box
            return box["x"] + box["width"] / 2, box["y"] + box["height"] / 2

        piece3 = page.locator('[data-piece="p3"]')
        piece3.scroll_into_view_if_needed()
        page.evaluate("y => window.scrollBy(0, y - 80)", center('[data-slot="s1-3"]')[1])
        start = center('[data-piece="p3"]')
        target = center('[data-slot="s1-3"]')
        assert all(0 < y < 844 for _, y in (start, target)), (start, target)
        touch_at("touchStart", start)
        assert piece3.get_attribute("draggable") == "false"
        assert piece3.evaluate("""node => !node.dispatchEvent(
            new MouseEvent('contextmenu', {bubbles: true, cancelable: true}))""")
        touch_at("touchMove", target)
        assert active_preview.is_visible()
        assert page.locator('[data-slot="s1-3"]').evaluate("node => node.classList.contains('is-target')")
        touch_at("touchCancel")
        assert not active_preview.count()
        assert page.locator('.jigsaw-tray [data-piece="p3"]').count() == 1
        assert not page.locator(".jigsaw-slot.is-target").count()

        touch_at("touchStart", start)
        touch_at("touchMove", target)
        touch_at("touchStart", target, (target[0] - 45, target[1]))
        assert not active_preview.count()
        touch_at("touchEnd")
        assert page.locator('.jigsaw-tray [data-piece="p3"]').count() == 1

        touch_at("touchStart", start)
        touch_at("touchMove", target)
        expect(active_preview).to_be_visible()
        page.evaluate("window.dispatchEvent(new PageTransitionEvent('pagehide', {persisted: true}))")
        expect(active_preview).to_have_count(0)
        touch_at("touchEnd")
        expect(page.locator('.jigsaw-tray [data-piece="p3"]')).to_have_count(1)

        before_pan = page.evaluate("window.scrollY")
        touch_at("touchStart", target)
        touch_at("touchMove", (target[0], target[1] - 25))
        touch_at("touchMove", (target[0], target[1] - 50))
        touch_at("touchEnd")
        page.wait_for_function("previous => window.scrollY > previous", arg=before_pan)
        expect(page.locator('.jigsaw-tray [data-piece="p3"]')).to_have_count(1)

        page.locator("[data-puzzle-focus-toggle]").click()
        assert page.locator("body").evaluate("node => node.classList.contains('puzzle-focus-mode')")
        piece3.scroll_into_view_if_needed()
        start = center('[data-piece="p3"]')
        previous_scroll = page.evaluate("window.scrollY")
        touch_at("touchStart", start)
        touch_at("touchMove", (start[0], 20))
        page.wait_for_function("previous => window.scrollY < previous", arg=previous_scroll)
        touch_at("touchCancel")
        assert not active_preview.count()
        assert page.locator('.jigsaw-tray [data-piece="p3"]').count() == 1

        piece3.scroll_into_view_if_needed()
        page.evaluate("y => window.scrollBy(0, y - 80)", center('[data-slot="s1-3"]')[1])
        start = center('[data-piece="p3"]')
        target = center('[data-slot="s1-3"]')
        touch.send("Emulation.setPageScaleFactor", {"pageScaleFactor": 1.15})
        viewport = page.evaluate("({scale:visualViewport.scale, x:visualViewport.offsetLeft, y:visualViewport.offsetTop})")
        assert viewport["scale"] > 1

        def viewport_point(point):
            return point[0] - viewport["x"], point[1] - viewport["y"]

        touch_at("touchStart", viewport_point(start))
        touch_at("touchMove", viewport_point(target))
        preview = active_preview.bounding_box()
        assert preview and abs(preview["x"] + preview["width"] / 2 - target[0]) < 2
        touch_at("touchEnd")
        assert not active_preview.count()
        assert page.locator('[data-slot="s1-3"] [data-piece="p3"]').count() == 1
        touch.send("Emulation.setPageScaleFactor", {"pageScaleFactor": 1})

        page.locator('[data-piece="p4"]').tap()
        expect(page.locator('[data-piece="p4"]')).to_have_attribute("aria-pressed", "true")
        page.locator('[data-slot="s2-1"]').tap()
        expect(page.locator('[data-slot="s2-1"] [data-piece="p4"]')).to_have_count(1)
        page.locator("[data-puzzle-focus-toggle]").click()

        for index in range(5, 10):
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
        rect_piece = rect_page.locator('[data-piece="p1"]').bounding_box()
        rect_slot = rect_page.locator('[data-slot="s1-1"]').bounding_box()
        for dimension in ("width", "height"):
            assert abs(rect_piece[dimension] - rect_slot[dimension]) < 1
        for index in range(1, 10):
            row = (index - 1) // 3 + 1; column = (index - 1) % 3 + 1
            rect_page.locator(f'[data-piece="p{index}"]').click(); rect_page.locator(f'[data-slot="s{row}-{column}"]').click()
        rect_alpha = rect_page.locator("[data-jigsaw-assembled]").evaluate("""node => { const data=node.getContext('2d').getImageData(0,0,node.width,node.height).data; const values=[]; for(const x of [Math.round(node.width/3),Math.round(node.width*2/3)]) for(let y=4;y<node.height-4;y++) values.push(data[(y*node.width+x)*4+3]); return Math.min(...values); }""")
        assert rect_alpha >= 245, rect_alpha
        assert "jigsaw-print-grid" in context.request.get(base + "/puzzles/jigsaw-rect/print/render").text()
        rect_page.close()

        created = context.request.post(base + "/api/puzzles/jigsaw-rect/groups", data={
            "participant_limit": 2, "approval_required": False, "allow_guests": False,
            "password": "", "remove_password": False, "public_lobby": False, "puzzle_options": {},
        })
        assert created.ok, created.text()
        group = created.json()
        peer_context = browser.new_context(viewport={"width": 1180, "height": 900})
        peer_context.add_cookies([{"name": "session", "value": session_cookie(peer_id), "url": base}])
        joined = peer_context.request.post(base + "/api/groups/join", data={"code": group["code"]})
        assert joined.ok, joined.text()
        peer_page = peer_context.new_page()
        assert page.goto(base + group["url"]).ok
        assert peer_page.goto(base + joined.json()["url"]).ok
        page.locator('.jigsaw-tray [data-piece="p1"]').scroll_into_view_if_needed()
        page.evaluate("y => window.scrollBy(0, y - 80)", center('[data-slot="s1-1"]')[1])
        start = center('[data-piece="p1"]')
        target = center('[data-slot="s1-1"]')
        touch_at("touchStart", start)
        touch_at("touchMove", target)
        touch_at("touchEnd")
        shared_piece = '[data-slot="s1-1"] [data-piece="p1"]'
        expect(page.locator(shared_piece)).to_have_count(1)
        expect(peer_page.locator(shared_piece)).to_have_count(1, timeout=8000)

        piece2 = page.locator('.jigsaw-tray [data-piece="p2"]')
        piece2.scroll_into_view_if_needed()
        page.evaluate("y => window.scrollBy(0, y - 80)", center('[data-slot="s1-2"]')[1])
        start = center('[data-piece="p2"]')
        target = center('[data-slot="s1-2"]')
        touch_at("touchStart", start)
        touch_at("touchMove", target)
        expect(active_preview).to_be_visible()
        paused = peer_context.request.post(base + f"/api/groups/{group['id']}/settings", data={
            "participant_limit": 2, "edits_paused": True,
        })
        assert paused.ok, paused.text()
        expect(page.locator("#group-status")).to_contain_text("Shared edits are paused")
        expect(active_preview).to_have_count(0)
        touch_at("touchEnd")
        expect(piece2).to_have_count(1)
        resumed = peer_context.request.post(base + f"/api/groups/{group['id']}/settings", data={
            "participant_limit": 2, "edits_paused": False,
        })
        assert resumed.ok, resumed.text()
        expect(page.locator("#group-status")).not_to_contain_text("Shared edits are paused")
        start = center('[data-piece="p2"]')
        target = center('[data-slot="s1-2"]')
        touch_at("touchStart", start)
        touch_at("touchMove", target)
        touch_at("touchEnd")
        expect(peer_page.locator('[data-slot="s1-2"] [data-piece="p2"]')).to_have_count(1)
        browser.close()

        if os.getenv("PUZZARY_JIGSAW_WEBKIT") == "1":
            webkit = playwright.webkit.launch()
            safari = webkit.new_context(**playwright.devices["iPhone 13"])
            safari.add_cookies([{"name": "session", "value": session_cookie(peer_id), "url": base}])
            mobile = safari.new_page()
            assert mobile.goto(base + "/puzzles/jigsaw-live").ok
            mobile.locator('[data-piece="p1"]').tap()
            expect(mobile.locator('[data-piece="p1"]')).to_have_attribute("aria-pressed", "true")
            mobile.locator('[data-slot="s1-1"]').tap()
            expect(mobile.locator('[data-slot="s1-1"] [data-piece="p1"]')).to_have_count(1)
            webkit.close()
            print("WebKit with iPhone viewport and touch input passed tap-to-place.")
finally:
    if server.poll() is None:
        server.terminate(); server.wait(timeout=15)

print("Jigsaw touch dragging, zoomed drops, cancellation, navigation, second-finger interruption, edge scrolling, Focus Mode, tap placement, mouse dragging, Group Solve pause, persistence, and print passed.")
