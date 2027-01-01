"""Take the still picture of each step-by-step diagram page for the project READMEs.
Usage:
  python scripts/shoot_pages.py   # write projects/<project>/images/diagram.png
Each picture is the page in headless Chrome at its last step, with every step's icon and
caption shown and the explanations closed. The README shows it as a link to the page.
Run scripts/build_pages.py first so the pages hold the latest numbers.
"""
from __future__ import annotations
import importlib.util
import sys
from pathlib import Path
REPO = Path(__file__).resolve().parents[1]
DOCS = REPO / "docs"
_spec = importlib.util.spec_from_file_location("build_pages", REPO / "scripts" / "build_pages.py")
bp = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bp)
WIDTH = 860
MARGIN = 16
def shoot(page, project_dir: Path) -> Path:
    page.goto((DOCS / project_dir.name / "index.html").as_uri())
    page.keyboard.press("End")
    # The last step opens its explanation; close it so only the icons and captions show.
    page.click(".step.current .node")
    page.evaluate("window.scrollTo(0, 0)")
    page.wait_for_timeout(300)
    top = page.locator("h1").bounding_box()
    flow = page.locator(".flow").bounding_box()
    # Start just above the title, below the links at the top of the page, and stop
    # above the line over the Next and Back buttons.
    y0 = top["y"] - 10
    clip = {"x": flow["x"] - MARGIN, "y": y0,
            "width": flow["width"] + 2 * MARGIN, "height": flow["y"] + flow["height"] + 20 - y0}
    out = project_dir / "images" / "diagram.png"
    page.screenshot(path=str(out), clip=clip)
    return out
def main() -> int:
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome")
        page = browser.new_page(viewport={"width": WIDTH, "height": 4000}, device_scale_factor=2,
                                reduced_motion="reduce")
        for project_dir in bp.project_dirs():
            print(f"{shoot(page, project_dir).relative_to(REPO)} written")
        browser.close()
    return 0
if __name__ == "__main__":
    sys.exit(main())
