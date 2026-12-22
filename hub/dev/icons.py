"""Draw the app icons from public/mark.svg. Run from the repo root after changing the mark."""
import os
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(ROOT / ".local/browsers"))
PUBLIC = ROOT / "hub/public"
MARK = (PUBLIC / "mark.svg").read_text(encoding="utf8").replace("#214ed7", "#ffffff")
PAGE = """<style>body{{margin:0}}div{{width:100vw;height:100vh;display:grid;place-items:center;
background:#214ed7;border-radius:{radius}}}svg{{width:{mark}%;height:{mark}%}}</style><div>{svg}</div>"""


def run():
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        # The maskable icon keeps the mark inside the 80% safe circle and fills the corners.
        for name, size, radius, mark in (("tara-192", 192, "22%", 68), ("tara-512", 512, "22%", 68),
                                         ("tara-maskable-512", 512, "0", 52)):
            page = browser.new_page(viewport={"width": size, "height": size})
            page.set_content(PAGE.format(radius=radius, mark=mark, svg=MARK))
            page.screenshot(path=PUBLIC / "icons" / f"{name}.png", omit_background=True)
            page.close()
        browser.close()


if __name__ == "__main__":
    run()
