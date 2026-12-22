"""Print the shop wordmark and handling marks for the two boxes."""
import base64
import os
import re
from pathlib import Path

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(ROOT / ".local" / "browsers"))
shared = (ROOT / "storefront/components/Shared.tsx").read_text("utf8")
wordmark = shared.split("export function Wordmark()")[1].split("</svg>")[0]
paths = re.findall(r' d="([^"]+)"', wordmark)
assert len(paths) == 4
(HERE / "print").mkdir(exist_ok=True)
with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page()
    result = page.evaluate(r"""paths=>{
        const sheet = document.createElement('canvas')
        const c = sheet.getContext('2d')
        const png = ()=>sheet.toDataURL('image/png').split(',')[1];
        const files = {};
        for (const [variant,ink] of [['kraft','#1034bf'],['ultra','#fffff8']]) {
            sheet.width=1600; sheet.height=610;
            c.setTransform(14.93,0,0,14.93,1,-15)
            c.fillStyle=ink;
            paths.forEach(d=>c.fill(new Path2D(d),'evenodd'));
            files[variant]=png();
            sheet.width=1024; sheet.height=300;
            c.setTransform(1,0,0,1,0,0);
            c.fillStyle=ink;c.strokeStyle=ink;c.lineWidth=12
            for(const x of [73,391,709]) {
                c.beginPath(); c.roundRect(x,20,257,257,26); c.stroke()
            }
            c.fill(new Path2D('M151 61 L107 127 H134 V209 H167 V127 H194 Z M250 61 L207 127 H234 V209 H267 V127 H294 Z M107 227 H294 V244 H107Z'))
            c.fill(new Path2D('M441 79H599 Q599 151 534 161 V218 H576 V232 H464 V218 H507 V161 Q441 151 441 79Z'))
            c.fill(new Path2D('M734 149 Q745 78 829 72 V56 H846 V72 Q927 78 941 149 Q908 130 870 149 Q837 130 804 149 Q773 130 734 149Z'))
            c.lineWidth=16;c.beginPath();c.moveTo(837,96);c.lineTo(837,207);c.bezierCurveTo(837,250,898,250,898,204);c.stroke();
            files[variant+'-handle']=png();
        }
        sheet.width=1000;sheet.height=660;
        c.setTransform(1,0,0,1,0,0)
        c.fillStyle='#ffffff';c.fillRect(0,0,1000,660);
        c.fillStyle='#101014';c.strokeStyle='#101014';c.lineWidth=7;
        c.fillRect(46,42,183,184);
        c.fillStyle='white';c.font='bold 150px Arial';c.fillText('S',85,188)
        c.fillStyle='#101014';c.font='bold 76px Arial';c.fillText('BDG',262,137)
        c.font='bold 38px Arial';c.fillText('SELA STUDIO',263,194);
        c.save();c.translate(744,95);c.scale(1.96,1.96);paths.forEach(d=>c.fill(new Path2D(d),'evenodd'));c.restore()
        c.fillRect(51,263,902,5);
        c.font='bold 35px Arial';c.fillText('SERVICE    REG',51,322);c.fillText('1 / 1',875,322);
        let x=51,i=0,bars=[2,1,1,2,3,1,1,1,4,2,1,1,2,1,3,2,2,2,1,1,2,4,3,1,1,1,2,3,1,2,1,2,3,1]
        while(x<946){c.fillRect(x,366,bars[i++%bars.length]*4,161); x+=(bars[(i-1)%bars.length]+bars[i++%bars.length])*4}
        c.font='34px monospace';c.letterSpacing='13px';c.fillText('SELA  1376  2805  1394  09',52,588);
        files.label=png();
        return files;
    }""",paths)
    for key, data in result.items():
        (HERE / "print" / (key+".png")).write_bytes(base64.b64decode(data))
    browser.close()
