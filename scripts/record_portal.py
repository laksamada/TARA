"""Capture a real Tara session against a temporary local app, including a simulated operator approval."""
import asyncio
import base64
import csv
import hashlib
import io
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from playwright.async_api import async_playwright, expect

from portal.check_ui import server
from workapps.storage import connect

ROOT = Path(__file__).resolve().parents[1]
if (ROOT/".local/browsers").is_dir():
    os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(ROOT/".local/browsers"))
ENTRY = ['Festival "Sore", Palu\nSesi B', "373", "51"]


class Capture:
    def __init__(self, folder, page):
        self.folder, self.page = folder, page
        self.ticks, self.cues, self.events = [], [], []

    async def start(self):
        self.session = await self.page.context.new_cdp_session(self.page)
        self.session.on("Page.screencastFrame", self.frame)
        await self.session.send("Page.startScreencast", dict(format="jpeg", quality=97,
                                maxWidth=1920, maxHeight=1080, everyNthFrame=1))
        for _ in range(100):
            if self.ticks:
                return
            await asyncio.sleep(.03)
        raise TimeoutError("No screen frames")

    async def frame(self, event):
        tick = event["metadata"]["timestamp"]
        path = self.folder/f"{len(self.ticks):05d}.jpg"
        path.write_bytes(base64.b64decode(event["data"]))
        self.ticks.append(tick)
        await self.session.send("Page.screencastFrameAck", {"sessionId":event["sessionId"]})

    def now(self):
        return round(time.time()-self.ticks[0], 3)

    def say(self, text):
        self.cues.append([self.now(), text])
        print(f"{self.now():.2f}",text,flush=True)

    async def stop(self, proof):
        end = self.now()
        await self.session.send("Page.stopScreencast")
        await asyncio.sleep(.12)
        ticks = [*self.ticks, self.ticks[0]+end]
        manifest = ["ffconcat version 1.0"]
        for i in range(len(self.ticks)):
            duration = max(.001,ticks[i+1]-ticks[i])
            manifest.extend([f"file '{i:05d}.jpg'","option framerate 1000",f"duration {duration:.5f}"])
        manifest.extend([f"file '{len(self.ticks)-1:05d}.jpg'", "option framerate 1000"])
        (self.folder/"frames.txt").write_text("\n".join(manifest)+"\n",encoding="ascii")
        result = dict(duration=end, frames=len(self.ticks), captions=self.cues, clicks=self.events, proof=proof)
        (self.folder/"take.json").write_text(json.dumps(result,indent=2,ensure_ascii=False),encoding="utf8")
        print("Frames",len(self.ticks),"seconds",end)

    async def scroll(self, node, top=150):
        await self.page.evaluate("([el,top])=>window.scrollBy({top:el.getBoundingClientRect().top-top,behavior:'smooth'})",
                                 [await node.element_handle(), top])
        await asyncio.sleep(.83)

    async def pointer(self, node, fx=.5, fy=.5):
        await node.wait_for()
        box = await node.bounding_box()
        if box["y"] < 35 or box["y"]+box["height"] > 1030:
            await self.scroll(node,375)
            box = await node.bounding_box()
        x,y = (box["x"]+box["width"]*fx, box["y"]+box["height"]*fy)
        await self.page.evaluate("([x,y])=>window.cursorTo(x,y)",[x,y])
        await self.page.mouse.move(x,y)
        return x,y

    async def click(self, node, fx=.58, fy=.52):
        x,y = await self.pointer(node,fx,fy)
        self.events.append(self.now())
        await self.page.evaluate("window.flash()")
        await self.page.mouse.click(x,y,delay=74)
        await asyncio.sleep(.23)

    async def type(self, node, content, speed=48):
        await self.click(node,.23,.49)
        await self.page.keyboard.type(content,delay=speed)
        await asyncio.sleep(.3)

    async def evidence(self, section, title, lines, footer, hold):
        await self.page.evaluate("items=>window.viewTrace(...items)",[section,title,lines,footer])
        await asyncio.sleep(hold)
        await self.page.evaluate("window.closeTrace()")
        await asyncio.sleep(.28)


def operator(engine, *args):
    assert engine.path.resolve().parent.is_relative_to(ROOT/"portal/.local")
    env = dict(os.environ, DATA_DIR=str(engine.path.parent), WRITE_ENABLED="true", MODEL_PROVIDER="mock",
               OPENROUTER_API_KEY="", JIRA_API_TOKEN="", JIRA_BASE_URL="", JIRA_PROJECT_KEY="", JIRA_EMAIL="",
               JIRA_CLOUD_ID="", JIRA_ISSUE_TYPE="", PYTHONIOENCODING="utf-8")
    data = subprocess.check_output([sys.executable,"-B","-m","tara.ops",*args], cwd=ROOT, env=env,
                                   timeout=20, encoding="utf8")
    return json.loads(data)


async def run(url, engine, folder):
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(args=["--disable-background-networking"])
        p = await browser.new_page(viewport=dict(width=1920,height=1080), device_scale_factor=1,
                                   locale="id-ID", timezone_id="Asia/Jakarta", service_workers="block")
        p.set_default_timeout(10500)
        await p.route("**/*", lambda r: r.continue_() if r.request.url.startswith(url.split("/tara/")[0]+"/") else r.abort())
        g = p.get_by_test_id
        await p.goto(url+"#app/reports")
        expect_status = lambda text: expect(g("ticket-status")).to_have_text(text,timeout=12000)
        await expect(g("download-csv")).to_be_disabled()
        await p.evaluate((ROOT/"launch/proof.js").read_text(encoding="utf-8"))
        await p.evaluate("document.fonts.ready")
        await asyncio.sleep(.4)
        take = Capture(folder,p)
        await take.start()
        take.say("Ekspor gagal. Versi lama merusak isi berkas.")
        await asyncio.sleep(1.95)
        await take.click(g("report-current"))
        take.say("Pelapor menjelaskan gejala yang terlihat.")
        await take.type(g("report-input"),"Kok laporannya nggak bisa diunduh?",42)
        await asyncio.sleep(.34)
        await take.click(g("report-submit"))
        await expect_status("Terverifikasi")
        report_key = p.url.split("/")[-1]
        ticket = operator(engine,"show",report_key)
        assert ticket["verified"] and ticket["outcome"] == "code_fix"
        take.say("Tara memeriksa ekspor dan menguji perubahan yang diizinkan.")
        await asyncio.sleep(2.25)
        await take.scroll(g("step-code"), 38)
        take.say("Koma di dalam nama ikut terbaca sebagai batas kolom.")
        await asyncio.sleep(3.1)
        await take.scroll(g("step-verify").last,245)
        take.say("Satu versi baru berlaku untuk seluruh ruang kerja.")
        await asyncio.sleep(2.18)
        await take.click(p.get_by_role("link",name="Buka aplikasi"))
        await expect(g("download-csv")).to_be_enabled()
        take.say("Sekarang kita coba data yang berbeda.")
        await asyncio.sleep(.8)
        await take.click(g("custom-toggle"))
        await take.scroll(p.locator(".campaign-form"),190)
        take.say("Nama kampanye memuat petik, koma dan dua baris teks.")
        for field, text in zip(("name","visits","signups"),ENTRY,strict=True):
            await take.type(p.locator(f'.campaign-form [name="{field}"]'),text,57)
        await asyncio.sleep(.3)
        await take.click(g("generate-custom"))
        await expect(p.locator(".file-title")).to_contain_text("Periode 2")
        await expect(g("source-data")).to_be_visible()
        await take.scroll(g("file-status"),144)
        take.say("Hasil unduhan harus sama dengan data sumber.")
        await asyncio.sleep(1.46)
        async with p.expect_download() as pending:
            await take.click(g("download-csv"))
        download = await pending.value
        data = (await download.path()).read_bytes()
        rows = list(csv.reader(io.StringIO(data.decode("utf-8-sig"),newline=""),strict=True))
        assert rows == [["Kampanye","Kunjungan","Pendaftaran"], ENTRY]
        with connect(engine.projects["reports"].path) as db:
            release = db.execute("SELECT writer FROM reports WHERE operation IS NOT NULL").fetchall()
            assert len(release)==1 and release[0][0]=="csv-2.2"
        await asyncio.sleep(.53)
        take.say("Pembaca CSV menemukan tiga kolom dan semua nilai cocok.")
        result_lines = []
        for column, cell in zip(*rows):
            chunks = cell.splitlines()
            result_lines.append(f"{column:<15}{chunks[0]}")
            result_lines.extend(" "*15 + part for part in chunks[1:])
        await take.evidence("Pemeriksaan lokal  /  csv.reader", download.suggested_filename,
                            result_lines,
                            f"{len(rows)-1} baris   ·   {len(rows[0])} kolom   ·   Sesuai sumber",3.25)
        await take.click(g("app-forms"))
        take.say("Di formulir, pilihan dokumen wajib diisi.")
        await take.click(g("forms-submit"))
        await expect(g("forms-error")).to_contain_text("Pilih dokumen")
        await asyncio.sleep(1.68)
        await take.pointer(g("forms-topic"),.86,.57)
        await g("forms-topic").select_option("Panduan merek")
        await asyncio.sleep(.56)
        await take.click(g("forms-submit"))
        await expect(g("forms-error")).to_contain_text("Halaman konfirmasi gagal")
        old_id = await g("forms-error").locator(".ref").inner_text()
        take.say("Setelah dokumen dipilih, halaman konfirmasi gagal dimuat.")
        await asyncio.sleep(1.64)
        await take.click(g("report-current"))
        await take.type(g("report-input"),"Kok habis klik Kirim malah error?",41)
        await asyncio.sleep(.52)
        await take.click(g("report-submit"))
        await expect_status("Perlu pengembang")
        form_key=p.url.split("/")[-1]
        problem=await g("problem-id").inner_text()
        before=operator(engine,"show",form_key)
        assert not before["verified"] and before["status"]=="developer"
        take.say("Pengajuan sudah tersimpan. Tara tidak mengirim ulang.")
        await asyncio.sleep(2.05)
        await take.scroll(g("step-log"),45)
        take.say("Kode membaca ticket_id. Layanan menyimpan request_id.")
        await asyncio.sleep(3.03)
        show=await asyncio.to_thread(operator,engine,"show",problem)
        review=show["review"]
        assert show["problem"]==problem and review["tests_passed"]
        take.say("Pengembang membandingkan kandidat rilis dengan kode yang gagal.")
        await take.evidence("Konsol lokal  /  "+problem, "Perubahan untuk ditinjau",
                            review["diff"][3:],review["candidate"]+"   ·   Uji kandidat lulus   ·   Belum aktif",4.7)
        with connect(engine.projects["forms"].path) as db:
            assert db.execute("SELECT count(*) FROM submissions").fetchone()[0]==1
        take.say("Simulasi lokal. Operator menyetujui rilis setelah pengujian.")
        approved=await asyncio.to_thread(operator,engine,"release-forms",problem,"--release",review["candidate"],
                                         "--approved-change","QA-176")
        assert approved["verified"] and approved["changed"]==1
        with connect(engine.projects["forms"].path) as db:
            saved=db.execute("SELECT request_id FROM submissions").fetchall()
            assert len(saved)==1 and saved[0][0]==old_id
        await take.evidence("Simulasi lokal  /  QA-176","Persetujuan pengembang",
                            ["python -m tara.ops release-forms "+problem,
                             "    --release "+approved["release"]+" --approved-change QA-176",
                             "",json.dumps(approved)],"Satu pengajuan tersimpan   ·   Tanpa kirim ulang",3.26)
        await take.click(g("refresh-ticket"))
        await expect_status("Ditutup tim")
        await take.scroll(g("step-human"),178)
        take.say("Tiket ditutup setelah rilis dan pengajuan terverifikasi.")
        await asyncio.sleep(2.41)
        await take.click(p.get_by_role("link",name="Buka aplikasi"))
        await expect(g("forms-confirmation")).to_contain_text(old_id)
        take.say("Nomor pengajuan awal tetap sama.")
        await asyncio.sleep(2.15)
        await take.click(g("forms-new"))
        await take.pointer(g("forms-topic"),.83)
        await g("forms-topic").select_option("Materi presentasi")
        await asyncio.sleep(.55)
        await take.click(g("forms-submit"))
        await expect(g("forms-confirmation")).to_contain_text("tersimpan")
        latest=(await g("forms-confirmation").inner_text()).split()[1]
        assert latest != old_id and latest.startswith("FM-")
        take.say("Pengajuan baru juga berhasil dan mendapat nomor sendiri.")
        await asyncio.sleep(3.2)
        with connect(engine.projects["forms"].path) as db:
            saved={s[0] for s in db.execute("SELECT request_id FROM submissions")}
            assert saved=={old_id,latest}
        await take.stop(dict(origin="Temporary local portal, offline rules, simulated human approval. No Jira publication.",
                             chromium=browser.version, export_ticket=report_key, outcome=ticket["outcome"],writer=release[0][0],
                             report=download.suggested_filename, checked_data=rows, digest=hashlib.sha256(data).hexdigest(),
                             form_ticket=form_key, problem=problem, review=review, approved=approved,
                             original_request=old_id, later_request=latest, submissions=len(saved)))
        await browser.close()


if __name__ == "__main__":
    base = ROOT/".local/proof"
    base.mkdir(parents=True,exist_ok=True)
    take_folder = Path(tempfile.mkdtemp(dir=base,prefix="take-"))
    print(take_folder, flush=True)
    with server() as (address, app_engine):
        asyncio.run(run(address,app_engine,take_folder))
