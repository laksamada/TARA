"""View exact video frames and review the motion between the title poses."""
import argparse
import base64
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from functools import partial
from threading import Thread
from pathlib import Path
import os

from playwright.sync_api import sync_playwright

HERE=Path(__file__).resolve().parent
os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH",str(HERE.parent/".local/browsers"))
OUT=HERE.parent/".local/film-qa"

class Assets(SimpleHTTPRequestHandler):
    protocol_version="HTTP/1.1"
    def log_message(self,*args):
        pass
    def handle(self):
        try:
            super().handle()
        except (ConnectionAbortedError,ConnectionResetError,BrokenPipeError):
            pass  # Chromium stops reading the WAV after the metadata for stills.


def sample(times, width, columns, dest):
    with ThreadingHTTPServer(("127.0.0.1",0),partial(Assets,directory=str(HERE))) as server, sync_playwright() as p:
        Thread(target=server.serve_forever,daemon=True).start()
        browser=p.chromium.launch()
        page=browser.new_page(viewport={"width":1920,"height":1080},device_scale_factor=1)
        page.on("pageerror",lambda exc:print("PAGE",str(exc)[:250]))
        page.on("console",lambda msg:print("Browser",msg.text[:150]) if msg.type=="error" else None)
        page.goto(f"http://127.0.0.1:{server.server_port}/",wait_until="domcontentloaded")
        page.wait_for_function("window.filmReady===true",timeout=45000)
        page.evaluate("""([w,cols,rows])=>{
          const grid=document.createElement("canvas")
          grid.width=w*cols; grid.height=Math.round(w*9/16)*rows
          const c=grid.getContext("2d")
          c.imageSmoothingEnabled=true;c.imageSmoothingQuality="high"
          window.drawPanel=([t,i,labels])=>{
            window.renderFrame(t)
            const x=(i%cols)*w, h=Math.round(w*9/16),y=Math.floor(i/cols)*h
            c.drawImage(document.querySelector("canvas"),x,y,w,h)
            if(labels){
               c.font="12px monospace";c.fillStyle="#0008";c.fillRect(x,y,50,17)
               c.fillStyle="#fff";c.fillText(t.toFixed(2),x+5,y+12)
            }
          }
          window.sheet=()=>grid.toDataURL("image/png").split(",")[1]
        }""",[width,columns,(len(times)+columns-1)//columns])
        for i,t in enumerate(times):
            page.evaluate("p=>drawPanel(p)",[t,i,len(times)>1])
        dest.parent.mkdir(exist_ok=True,parents=True)
        dest.write_bytes(base64.b64decode(page.evaluate("sheet()")))
        browser.close()
        server.shutdown()


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("times")
    p.add_argument("--width",type=int,default=448)
    p.add_argument("--columns",type=int,default=3)
    p.add_argument("--name",default="poses")
    args=p.parse_args()
    times=list(map(float,args.times.split(",")))
    sample(times,args.width,min(args.columns,len(times)),OUT/(args.name+".png"))
