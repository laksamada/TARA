"""Render the storefront's native canvas animation at fixed times for visual review."""

import argparse
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]


def render(folder, size, fps, mode):
    art=(ROOT/"storefront/lib/tara-art.mjs").read_text(encoding="utf8").replace("export ","")
    folder.mkdir(exist_ok=True,parents=True)
    with sync_playwright() as pw:
        browser=pw.chromium.launch()
        page=browser.new_page(viewport={"width":size,"height":size})
        page.set_content(f'<body style="margin:0;background:#faf9f6"><canvas width="{size}" height="{size}" style="display:block"></canvas></body>')
        page.add_script_tag(content=art)
        page.evaluate("""() => {
             const c=document.querySelector('canvas').getContext('2d')
             window.frame = ([gesture,time]) => {
                c.clearRect(0,0,c.canvas.width,c.canvas.height)
                drawTara(c,gesture,time)
             }
        }""")
        def shot(gesture,time,name):
            page.evaluate("args=>window.frame(args)",[gesture,time])
            page.screenshot(path=str(folder/name))
        if mode=="proof":
            for name,ts in {"wave":[0,.166,.424,.69,.944,1.26,1.62,2.006],
                            "thinking":[.3,.82,1.43,2.24],"success":[.164,.55,.922,1.23]}.items():
                for j,t in enumerate(ts):
                    shot(name,t,f"{name}-{j}.png")
        else:
            i=0
            for name in ("wave","thinking","success"):
                d=page.evaluate("name=>duration[name]",name)
                for f in range(round(d*fps)):
                    i+=1
                    shot(name,f/fps,f"{i:04d}.png")
        browser.close()


if __name__=="__main__":
    a=argparse.ArgumentParser()
    a.add_argument("--dir",type=Path,default=ROOT/".local/art")
    a.add_argument("--size",type=int,default=680)
    a.add_argument("--fps",type=int,default=60)
    a.add_argument("--mode",choices=["motion","proof"],default="proof")
    args=a.parse_args()
    render(args.dir,args.size,args.fps,args.mode)
