from pathlib import Path
import tempfile, threading, time, sys, os, uuid
import uvicorn
from shop.main import create_app
from shop.commerce import advance
from playwright.sync_api import sync_playwright
from contextlib import contextmanager
port=int(os.environ.get("STORE_TEST_PORT","8246"))
base = f"http://127.0.0.1:{port}/"
work = Path('.local/store-check')
work.mkdir(parents=True, exist_ok=True)
@contextmanager
def browser(jira=None):
    with tempfile.TemporaryDirectory(dir=work) as data:
        app = create_app(data,jira=jira,env={"MODEL_PROVIDER":"mock","WRITE_ENABLED":"true"})
        server = uvicorn.Server(uvicorn.Config(app,host="127.0.0.1",port=port,log_level="error"))
        thread = threading.Thread(target=server.run,daemon=True)
        thread.start()
        for _ in range(100):
            if server.started: break
            time.sleep(.025)
        assert server.started
        try:
            with sync_playwright() as pw:
                b = pw.chromium.launch()
                p = b.new_page(viewport={"width":1440,"height":900})
                p.set_default_timeout(5500)
                p.on("pageerror",lambda err: print("PAGE ERROR",err))
                p.on("response",lambda r: print(r.status,r.url) if r.status>=400 and not "webp" in r.url else None)
                p.on("console",lambda m: print(m.type,m.text) if m.type in ("error","warning") and "404" not in m.text else None)
                try:
                    p.goto(base)
                    p.get_by_test_id("hero").wait_for()
                    yield b,p,Path(data)/"sela.db"
                except Exception as e:
                    p.screenshot(path=work/"bad.png")
                    print(p.locator("body").inner_text())
                    raise
                finally:
                    b.close()
        finally:
            server.should_exit=True
            thread.join(5)
def shot(p,name,w=None,h=None,full=False):
    if w:p.set_viewport_size({"width":w,"height":h})
    p.evaluate("document.fonts.ready")
    p.wait_for_timeout(180)
    p.screenshot(path=work/(name+".png"),full_page=full)
if __name__=="__main__":
    with browser() as (b,p,path):
        shot(p,'desk')
        shot(p,'phone',390,844)
        shot(p,'tablet',820,1000)
        p.get_by_test_id('hero').click()
        p.get_by_test_id('add-to-cart').wait_for()
        shot(p,'detail',1366,900)
        p.get_by_test_id('add-to-cart').click()
        p.get_by_role('link',name="Lihat keranjang").last.click()
        p.get_by_test_id('checkout').wait_for()
        shot(p,'cart')
        p.get_by_test_id('checkout').click()
        p.get_by_test_id('auth-toggle').click()
        shot(p,'auth')




