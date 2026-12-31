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

from PIL import Image, ImageDraw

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


png_buffer = BytesIO()
line_fixture = Image.new("RGB", (16, 16), "white")
line_draw = ImageDraw.Draw(line_fixture)
for x in (6, 10):
    line_draw.line((x, 0, x, 15), fill="black", width=1)
line_fixture.save(png_buffer, format="PNG")
png = png_buffer.getvalue()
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
verify_exports = bool(getattr(plugin, "image_exports", ()))
numbered = plugin.manual_builder({"definition": json.dumps(definition), "_theme": "live"})
free_definition = {**definition, "mode": "free", "regions": [{**region, "target": ""} for region in definition["regions"]]}
free = plugin.manual_builder({"definition": json.dumps(free_definition), "_theme": "free"})
landscape_buffer = BytesIO()
line_fixture.resize((32, 16)).save(landscape_buffer, format="PNG")
landscape_line_art = f"data:image/png;base64,{base64.b64encode(landscape_buffer.getvalue()).decode()}"
landscape_definition = {
    **free_definition, "width": 32, "line_art": landscape_line_art,
    "regions": [
        {"id": "left", "runs": [[y, 0, 15] for y in range(16)], "label": [8, 8], "target": ""},
        {"id": "right", "runs": [[y, 16, 31] for y in range(16)], "label": [24, 8], "target": ""},
    ],
}
landscape = plugin.manual_builder({"definition": json.dumps(landscape_definition), "_theme": "landscape"})
progressive_art = Image.new("RGB", (16, 16), "white")
progressive_draw = ImageDraw.Draw(progressive_art)
progressive_draw.rectangle((6, 0, 9, 15), fill="black")
progressive_draw.point((7, 1), fill="white")
progressive_draw.line((12, 0, 12, 15), fill="black")
progressive_draw.line((9, 4, 12, 4), fill="black")
progressive_buffer = BytesIO()
progressive_art.save(progressive_buffer, format="PNG")
progressive_definition = {
    **definition,
    "line_art": f"data:image/png;base64,{base64.b64encode(progressive_buffer.getvalue()).decode()}",
    "regions": [
        {"id": "back", "runs": [[y, 0, 3] for y in range(16)], "label": [2, 8], "background": True},
        {"id": "a", "runs": [[y, 4, 6] for y in range(16)], "label": [5, 8], "target": "#FF0000"},
        {"id": "b", "runs": [[y, 10, 11] for y in range(16)], "label": [10, 8], "target": "#0000FF"},
        {"id": "c", "runs": [[y, 13, 15] for y in range(16)], "label": [14, 8], "target": "#FF0000"},
    ],
    "background": {"customizable": True, "default": {"kind": "color", "value": "#00FF00"}},
    "progressive": {"enabled": True, "rule": "adjacent", "starting_region_ids": ["a"]},
}
progressive = plugin.manual_builder({"definition": json.dumps(progressive_definition), "_theme": "progressive"})

Base.metadata.drop_all(engine); Base.metadata.create_all(engine)
with SessionLocal() as db:
    user = User(display_name="Color Player", is_admin=True, is_active=True, session_version=1, password_hash=hash_password("Account-test-123"))
    peer = User(display_name="Color Peer", is_admin=True, is_active=True, session_version=1, password_hash=hash_password("Account-test-456"))
    restricted = User(display_name="Color Restricted", is_active=True, session_version=1,
                      permissions_initialized=True, permission_overrides={"library.view": True, "puzzles.play": True})
    db.add_all([user, peer, restricted]); db.flush()
    user_id, peer_id, restricted_id = user.id, peer.id, restricted.id
    for puzzle_id, item in (("color-numbered", numbered), ("color-free", free), ("color-landscape", landscape), ("color-progressive", progressive)):
        db.add(Puzzle(id=puzzle_id, puzzle_type="color", title=item.title, theme="qa", difficulty="manual", prompt=item.prompt,
                      print_payload=item.print_payload, play_payload=item.play_payload, solution_payload=item.solution_payload,
                      puzzle_metadata=item.metadata, source="test", created_by_id=user_id))
    db.commit()


def session_cookie(account_id: int) -> str:
    payload = base64.b64encode(json.dumps({"user_id": account_id, "session_version": 1}).encode())
    return TimestampSigner(SESSION_SECRET).sign(payload).decode()


cookie = session_cookie(user_id)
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
        assert editor_page.locator('a[data-creation-mode="manual"]', has_text="Advanced / Manual").count() == 1
        editor_page.locator("[data-puzzle-type]").select_option("color")
        editor_page.locator("[data-wizard-next]").click()
        editor_page.locator("[data-wizard-next]").click()
        assert editor_page.locator(".color-editor").is_visible()
        assert editor_page.locator("[data-art-file]").get_attribute("required") is not None
        assert editor_page.locator(".color-editor-advanced").first.evaluate("node => !node.open")
        assert editor_page.locator(".color-definition-advanced").evaluate("node => !node.open")
        svg_fixture = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 200"><rect x="2" y="2" width="196" height="196" fill="white" stroke="black" stroke-width="5"/><path d="M100 2V198M2 100H198" stroke="black" stroke-width="5"/></svg>'
        editor_fixture = os.environ.get("PUZZARY_COLOR_EDITOR_FIXTURE")
        editor_page.locator("[data-art-file]").set_input_files(
            editor_fixture or {"name": "editor.svg", "mimeType": "image/svg+xml", "buffer": svg_fixture}
        )
        editor_page.locator("[data-message]").filter(has_text="regions detected").wait_for()
        assert "puzzary.color.v1" in editor_page.locator('[name="gen_definition"]').input_value()
        enclosed = editor_page.locator('[name="gen_definition"]').evaluate("""field => new Promise((resolve, reject) => {
            const definition=JSON.parse(field.value), image=new Image();
            image.onload=()=>{const canvas=document.createElement('canvas');canvas.width=definition.width;canvas.height=definition.height;const context=canvas.getContext('2d');context.drawImage(image,0,0);const points=[[0,0],[definition.width-1,0],[0,definition.height-1],[definition.width-1,definition.height-1]];resolve(points.every(([x,y])=>context.getImageData(x,y,1,1).data[0]<20));};
            image.onerror=reject;image.src=definition.line_art;
        })""")
        assert enclosed, "The generated Color line art did not retain its closed outer edge"
        editor_page.locator("[data-wizard-next]").click()
        editor_page.locator("[data-wizard-next]").click()
        assert "Color artwork and regions" not in editor_page.locator("[data-generation-summary]").inner_text()
        with editor_page.expect_navigation(): editor_page.locator("[data-wizard-submit]").click()
        assert "/puzzles/" in editor_page.url
        editor_page.close()

        def fetch_artwork(target_page, expected_size=(16, 16)):
            target_page.get_by_role("button", name="Export", exact=True).click()
            dialog = target_page.get_by_role("dialog", name="Export puzzle")
            with target_page.expect_download() as download:
                dialog.get_by_role("button", name="Download artwork (PNG)").click()
            assert download.value.suggested_filename.endswith("-artwork.png")
            with Image.open(download.value.path()) as image:
                assert image.size == expected_size
                result = image.convert("RGB")
            dialog.get_by_role("button", name="Close").click()
            return result

        page = context.new_page(); page.set_default_timeout(5000); response = page.goto(base + "/puzzles/color-numbered"); assert response.ok, response.status
        if verify_exports:
            contracts = context.request.get(base + "/api/puzzle-types").json()["puzzle_types"]
            color_exports = next(item["exports"] for item in contracts if item["slug"] == "color")
            assert {entry["format"] for entry in color_exports} == {"print", "pdf", "png"}
            assert next(entry for entry in color_exports if entry["format"] == "png")["offline"] is True
            restricted_context = browser.new_context()
            restricted_context.add_cookies([{"name": "session", "value": session_cookie(restricted_id), "url": base}])
            restricted_page = restricted_context.new_page()
            assert restricted_page.goto(base + "/puzzles/color-numbered").ok
            assert restricted_page.locator("[data-puzzle-export-open]").count() == 0
            assert restricted_context.request.get(base + "/puzzles/color-numbered/print").status == 403
            restricted_context.close()

            page.get_by_role("button", name="Export", exact=True).click()
            dialog = page.get_by_role("dialog", name="Export puzzle")
            assert dialog.get_by_role("button", name="Download artwork (PNG)").is_disabled()
            assert "Complete the artwork" in dialog.get_by_role("status").inner_text()
            assert dialog.get_by_role("link", name="Print or download PDF").is_visible()
            page.keyboard.press("Escape")
            assert page.get_by_role("button", name="Export", exact=True).evaluate("node => node === document.activeElement")

        page.locator(".color-play details summary").click()
        page.locator('[data-color="#FF0000"]').click(); page.locator('[data-region-button="left"]').click()
        page.wait_for_timeout(400); page.reload()
        assert page.locator(".color-status").inner_text().startswith("1 of 2")
        assert page.locator("canvas:not([data-line-canvas])").evaluate("node => node.getContext('2d').getImageData(2,2,1,1).data[0]") == 255
        assert page.locator("canvas:not([data-line-canvas])").evaluate("node => Array.from(node.getContext('2d').getImageData(6,8,1,1).data).slice(0,3)") == [0, 0, 0]
        assert page.locator(".color-stage img").is_hidden()
        assert page.locator("canvas[data-line-canvas]").is_hidden()
        page.locator(".color-play details summary").click(); page.locator('[data-color="#0000FF"]').click(); page.locator('[data-region-button="right"]').click(); page.locator("[data-check]").click()
        assert "complete" in page.locator(".color-status").inner_text().lower()
        page.locator("[data-undo]").click(); assert page.locator("[data-redo]").is_enabled()
        page.locator("[data-redo]").click(); page.wait_for_timeout(400); page.reload(); assert "2 of 2" in page.locator(".color-status").inner_text()
        printable = context.request.get(base + "/puzzles/color-numbered/print/render"); assert printable.ok and "color-print-legend" in printable.text()
        if verify_exports:
            image = fetch_artwork(page)
            assert image.getpixel((4, 8)) == (255, 0, 0), "The region label must be absent"
            assert image.getpixel((12, 8)) == (0, 0, 255)
            assert image.getpixel((6, 8)) == (0, 0, 0)


        assert page.goto(base + "/puzzles/color-free").ok; page.locator(".color-play details summary").click()
        page.locator('[data-region-button="left"]').click(); page.locator("[data-complete]").click(); page.wait_for_timeout(400); page.reload()
        assert "marked complete" in page.locator(".color-status").inner_text().lower()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")

        assert page.goto(base + "/puzzles/color-landscape").ok
        wrap_box = page.locator(".color-stage-wrap").bounding_box()
        stage_box = page.locator(".color-stage").bounding_box()
        assert abs(wrap_box["height"] - stage_box["height"]) < 2, (wrap_box, stage_box)
        assert abs(wrap_box["width"] / wrap_box["height"] - 2) < .05, wrap_box
        page.set_viewport_size({"width": 844, "height": 390})
        wrap_box = page.locator(".color-stage-wrap").bounding_box()
        stage_box = page.locator(".color-stage").bounding_box()
        assert abs(wrap_box["height"] - stage_box["height"]) < 2, (wrap_box, stage_box)
        assert abs(wrap_box["width"] / wrap_box["height"] - 2) < .05, wrap_box
        page.set_viewport_size({"width": 390, "height": 844})
        if verify_exports:
            page.locator(".color-play details summary").click()
            page.locator('[data-region-button="left"]').click()
            page.locator("[data-complete]").click()
            page.locator("[data-zoom-in]").click()
            assert fetch_artwork(page, (32, 16)).getpixel((3, 8)) == (255, 0, 0)

        assert page.goto(base + "/puzzles/color-progressive").ok
        assert page.locator('[data-region-button]:not([hidden])').count() == 1
        assert "1 of 3 regions revealed" in page.locator(".color-status").inner_text()
        assert page.locator("canvas:not([data-line-canvas])").evaluate("node => Array.from(node.getContext('2d').getImageData(1,8,1,1).data).slice(0,3)") == [0, 255, 0]
        outline_pixels = page.locator("canvas:not([data-line-canvas])").evaluate(
            "node => [6,7,8,9].map(x => Array.from(node.getContext('2d').getImageData(x,8,1,1).data).slice(0,3))"
        )
        assert outline_pixels == [[0, 0, 0]] * 4, outline_pixels
        assert page.locator("canvas:not([data-line-canvas])").evaluate(
            "node => node.getContext('2d').getImageData(7,1,1,1).data[0]"
        ) == 255, "The reveal mask should preserve white pixels in the original artwork"
        assert page.locator("canvas:not([data-line-canvas])").evaluate(
            "node => [11,12].map(x => node.getContext('2d').getImageData(x,4,1,1).data[0])"
        ) == [255, 255], "The connected stroke must stay hidden beyond the revealed boundary"
        assert page.locator("canvas:not([data-line-canvas])").evaluate("node => Array.from(node.getContext('2d').getImageData(10,8,1,1).data).slice(0,3)") == [255, 255, 255]
        assert page.locator("canvas:not([data-line-canvas])").evaluate("node => Array.from(node.getContext('2d').getImageData(6,8,1,1).data).slice(0,3)") == [0, 0, 0]
        page.locator("[data-background-color]").fill("#abcdef"); page.locator("[data-background-apply-color]").click()
        page.wait_for_timeout(400); page.reload()
        assert page.locator("canvas:not([data-line-canvas])").evaluate("node => Array.from(node.getContext('2d').getImageData(1,8,1,1).data).slice(0,3)") == [171, 205, 239]
        page.locator(".color-play details summary").click(); page.locator('[data-color="#FF0000"]').click(); page.locator('[data-region-button="a"]').click()
        assert page.locator('[data-region-button]:not([hidden])').count() == 2
        assert page.locator("canvas:not([data-line-canvas])").evaluate("node => Array.from(node.getContext('2d').getImageData(5,8,1,1).data).slice(0,3)") == [255, 0, 0]
        painted_outline = page.locator("canvas:not([data-line-canvas])").evaluate(
            "node => [6,7,8,9].map(x => Array.from(node.getContext('2d').getImageData(x,8,1,1).data).slice(0,3))"
        )
        assert painted_outline == outline_pixels
        assert page.locator("canvas:not([data-line-canvas])").evaluate("node => Array.from(node.getContext('2d').getImageData(12,8,1,1).data).slice(0,3)") == [0, 0, 0]
        assert page.locator(".color-stage img").is_hidden()
        assert page.locator("canvas[data-line-canvas]").is_hidden()
        before_zoom = page.locator("[data-zoom]").input_value()
        page.locator(".color-stage-wrap").dispatch_event("wheel", {"deltaY": -120, "clientX": 160, "clientY": 420})
        assert page.locator("[data-zoom]").input_value() != before_zoom
        page.locator("[data-pan]").click(); page.locator("canvas:not([data-line-canvas])").click(position={"x": 10, "y": 10})
        page.wait_for_timeout(400); page.reload()
        assert "1 of 3" in page.locator(".color-status").inner_text()
        current_print = context.request.get(base + "/puzzles/color-progressive/print/render?mode=current")
        assert current_print.ok and "#ABCDEF" in current_print.text() and 'data-color-region="a"' in current_print.text()

        if verify_exports:
            page.locator(".color-play details summary").click()
            page.locator('[data-color="#0000FF"]').click()
            page.locator('[data-region-button="b"]').click()
            page.locator('[data-color="#FF0000"]').click()
            with page.expect_response(lambda response: response.url.endswith("/color-progressive/progress") and response.request.method == "POST"):
                page.locator('[data-region-button="c"]').click()
            image = fetch_artwork(page)
            assert image.getpixel((1, 8)) == (171, 205, 239)
            assert image.getpixel((10, 8)) == (0, 0, 255)
            assert image.getpixel((12, 8)) == (0, 0, 0)

            image_background = BytesIO()
            Image.new("RGB", (24, 12), (12, 45, 76)).save(image_background, format="PNG")
            with page.expect_response(lambda response: response.url.endswith("/color-progressive/progress") and response.request.method == "POST"):
                page.locator("[data-background-image]").set_input_files({
                    "name": "background.png", "mimeType": "image/png", "buffer": image_background.getvalue(),
                })
            image = fetch_artwork(page)
            assert all(abs(actual - expected) <= 3 for actual, expected in zip(image.getpixel((1, 8)), (12, 45, 76)))
            assert image.getpixel((10, 8)) == (0, 0, 255)

            # Load the same completed artwork from the service-worker cache.
            page.wait_for_function("navigator.serviceWorker.ready")
            page.wait_for_function("Boolean(navigator.serviceWorker.controller)")
            page.locator("[data-offline-download]").click()
            page.wait_for_function("document.querySelector('[data-offline-download]').dataset.downloaded === 'true'")
            context.set_offline(True)
            try:
                page.goto(base + "/puzzles/color-progressive", wait_until="domcontentloaded")
                assert "Offline copy" in page.locator(".puzzle-head").inner_text()
                assert page.locator("[data-puzzle-print-link]").count() == 0
                assert fetch_artwork(page).tobytes() == image.tobytes()
            finally:
                context.set_offline(False)

        def assert_pointer_alignment(puzzle_id: str) -> None:
            created = context.request.post(base + f"/api/puzzles/{puzzle_id}/groups", data={
                "participant_limit": 2, "approval_required": False, "allow_guests": False,
                "password": "", "remove_password": False, "public_lobby": False, "puzzle_options": {},
            })
            assert created.ok, created.text()
            group = created.json()
            peer_context = browser.new_context(viewport={"width": 1180, "height": 900}, device_scale_factor=2)
            peer_context.add_cookies([{"name": "session", "value": session_cookie(peer_id), "url": base}])
            joined = peer_context.request.post(base + "/api/groups/join", data={"code": group["code"]})
            assert joined.ok, joined.text()
            host_page = context.new_page(); peer_page = peer_context.new_page()
            host_page.set_default_timeout(7000); peer_page.set_default_timeout(7000)
            assert host_page.goto(base + group["url"]).ok
            assert peer_page.goto(base + joined.json()["url"]).ok
            host_page.locator(".color-stage-wrap").scroll_into_view_if_needed()
            peer_page.locator(".color-stage-wrap").scroll_into_view_if_needed()
            host_page.locator("[data-zoom]").evaluate("node => {node.value='200'; node.dispatchEvent(new Event('input',{bubbles:true}));}")
            peer_page.locator("[data-zoom]").evaluate("node => {node.value='125'; node.dispatchEvent(new Event('input',{bubbles:true}));}")
            normalized = {"x": .35, "y": .3}

            def center_point(target_page) -> dict:
                return target_page.locator(".color-stage-wrap").evaluate("""(wrap, point) => {
                    const canvas=wrap.querySelector('canvas');
                    wrap.scrollLeft=Math.max(0,canvas.scrollWidth*point.x-wrap.clientWidth/2);
                    wrap.scrollTop=Math.max(0,canvas.scrollHeight*point.y-wrap.clientHeight/2);
                    const box=canvas.getBoundingClientRect();
                    return {x:box.left+box.width*point.x,y:box.top+box.height*point.y};
                }""", normalized)

            host_point = center_point(host_page); center_point(peer_page)
            host_page.mouse.move(host_point["x"], host_point["y"])
            pointer = peer_page.locator(f'.group-player-pointer[data-user="{user_id}"]')
            pointer.wait_for(state="visible")
            peer_page.wait_for_timeout(350)

            def assert_near_expected() -> None:
                expected = peer_page.locator(".color-stage canvas:not([data-line-canvas])").evaluate("""(canvas, point) => {
                    const box=canvas.getBoundingClientRect();
                    return {x:box.left+box.width*point.x,y:box.top+box.height*point.y};
                }""", normalized)
                actual = pointer.bounding_box()
                assert actual is not None
                assert abs(actual["x"] - expected["x"]) < 5, (puzzle_id, actual, expected)
                assert abs(actual["y"] - expected["y"]) < 5, (puzzle_id, actual, expected)

            assert_near_expected()
            peer_page.locator("[data-zoom]").evaluate("node => {node.value='200'; node.dispatchEvent(new Event('input',{bubbles:true}));}")
            center_point(peer_page); peer_page.set_viewport_size({"width": 760, "height": 720}); center_point(peer_page)
            peer_page.wait_for_timeout(350); assert_near_expected()
            peer_page.locator(".color-stage-wrap").evaluate("wrap => {wrap.scrollLeft=wrap.scrollWidth-wrap.clientWidth;}")
            pointer.wait_for(state="hidden")
            center_point(peer_page); pointer.wait_for(state="visible"); peer_page.wait_for_timeout(200); assert_near_expected()
            if verify_exports and puzzle_id == "color-free":
                host_page.locator(".color-play details summary").click()
                host_page.locator('[data-region-button="left"]').click()
                host_page.locator("[data-complete]").click()
                peer_page.wait_for_function("document.querySelector('.color-status').textContent.includes('marked complete')")
                assert fetch_artwork(peer_page).getpixel((2, 8)) == (255, 0, 0)
            host_page.close(); peer_page.close(); peer_context.close()

        assert_pointer_alignment("color-numbered")
        assert_pointer_alignment("color-free")
        browser.close()
finally:
    if server.poll() is None:
        server.terminate(); server.wait(timeout=15)

if verify_exports:
    print("Artwork PNG downloads passed for numbered, free, Group Solve, and offline play, including dimensions, fills, outlines and background.")
print("Color guided generation, visible fills, click and keyboard progress, completion, undo/redo, print rendering, mobile layout, and two-client artwork cursor alignment passed.")
