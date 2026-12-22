"""Optional end-to-end check. A fresh server process serves later CSVs with promotions disabled."""
import argparse
import hashlib
import json
import multiprocessing
import shutil
import socket
import subprocess
import tempfile
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4
from xml.etree import ElementTree
from zipfile import ZipFile

import httpx
import uvicorn

from shop.main import create_app
from workapps.storage import connect


def serve(folder, changes, ready, stopping):
    app = create_app(folder, env={"MODEL_PROVIDER": "mock", "WRITE_ENABLED": str(changes).lower()})
    assert app.state.tara.settings.write_enabled == changes
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        server = uvicorn.Server(uvicorn.Config(app, log_level="error", access_log=False))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        thread.start()
        while not server.started and thread.is_alive():
            time.sleep(.02)
        assert server.started
        ready.send(listener.getsockname()[1])
        stopping.wait(90)
        server.should_exit = True
        thread.join(10)
        assert not thread.is_alive()


@contextmanager
def running(folder, changes):
    ctx = multiprocessing.get_context("spawn")
    read, write = ctx.Pipe(duplex=False)
    stop = ctx.Event()
    child = ctx.Process(target=serve, args=(folder, changes, write, stop))
    child.start()
    write.close()
    try:
        assert read.poll(20), "Local server failed to start"
        yield f"http://127.0.0.1:{read.recv()}/api/tara/"
    finally:
        read.close()
        stop.set()
        child.join(15)
        if child.is_alive():
            child.terminate()
            child.join()
        assert child.exitcode == 0


def request(client, url, data=None, status=200):
    reply = client.get(url) if data is None else client.post(url, json=data)
    assert reply.status_code == status, (url, reply.status_code)
    return reply


def snapshot(data):
    with connect(data/"reports.db") as db:
        changes = db.execute("SELECT operation FROM reports WHERE operation IS NOT NULL").fetchall()
        assert len(changes) == 1
    with connect(data/"tara.db") as db:
        tickets = db.execute("SELECT verified,operation FROM tickets").fetchall()
        assert len(tickets) == 1 and tickets[0]["verified"] and tickets[0]["operation"] == changes[0][0]
    return changes[0][0]


def exercise(data, output):
    tables = {}
    with httpx.Client(trust_env=False) as first, httpx.Client(trust_env=False) as new:
        with running(data, True) as api:
            first.headers["x-csrf-token"] = request(first, api+"session").json()["csrf"]
            request(first, api+"projects/reports/file?period=1", status=409)
            key = request(first, api+"tickets", dict(project="reports", request_id=uuid4().hex,
                          message="Kok laporannya nggak bisa diunduh?")).json()["id"]
            for _ in range(150):
                ticket = request(first, api+"tickets/"+key).json()
                if ticket["verified"]:
                    break
                time.sleep(.1)
            assert ticket["verified"] and ticket["outcome"] == "code_fix"
            original = request(first, api+"projects/reports/file?period=1").content
        receipt = snapshot(data)
        with running(data, False) as api:
            assert request(first, api+"tickets/"+key).json()["verified"]
            code = request(first, api+"invites", {}).json()["code"]
            new.headers["x-csrf-token"] = request(new, api+"session").json()["csrf"]
            new.headers["x-csrf-token"] = request(new, api+"join", {"code":code}).json()["csrf"]
            assert request(new, api+"tickets").json() == []
            request(new, api+"tickets/"+key, status=404)
            reports = api+"projects/reports"
            for period, values in enumerate([None, ('Ruang "Biru", Denpasar\nSesi A', 2417, 260),
                                           ('Studio, São Luís & 東京', 700, 0),
                                           ('"Pagi"\nBatch B\nBogor, Jabar', 912, 134)], 1):
                if values:
                    name, visits, signups = values
                    item = dict(name=name, visits=visits, signups=signups)
                    request(new, reports+"/generate", dict(period=period-1, campaign=item))
                page = request(first, reports).json()
                assert page["period"] == period and page["release"] == "csv-2.2" and page["status"] == "ready"
                if values:
                    assert page["source"] == [[name, str(visits), str(signups)]]
                payload = request(new, reports+f"/file?period={period}").content
                assert payload == request(first, reports+f"/file?period={period}").content
                if period == 1:
                    assert payload == original
                path = output/f"laporan-{period}.csv"
                path.write_bytes(payload)
                tables[path] = [["Kampanye","Kunjungan","Pendaftaran"], *page["source"]]
            request(first, reports+"/file?period=1", status=409)
    assert snapshot(data) == receipt
    return tables


def cells(path):
    with ZipFile(path) as book:
        strings = ElementTree.fromstring(book.read("xl/sharedStrings.xml"))
        lookup = ["".join(x.itertext()) for x in strings]
        sheet = ElementTree.fromstring(book.read("xl/worksheets/sheet1.xml"))
    assert sheet.find(".//{*}f") is None
    grid = {}
    for cell in sheet.iterfind(".//{*}c"):
        value = cell.findtext("{*}v")
        if value is not None:
            grid[cell.attrib["r"]] = lookup[int(value)] if cell.get("t") == "s" else value
    return grid


def check(program, output):
    output.mkdir(exist_ok=False, parents=True)
    with tempfile.TemporaryDirectory(prefix="tara-calc-") as temp:
        root = Path(temp)
        tables = exercise(root/"data", output)
        boot = [program, "-env:UserInstallation="+(root/"profile").as_uri(), "--headless"]
        version = subprocess.check_output([*boot, "--version"], timeout=20).decode("utf-8").strip()
        subprocess.run([*boot, "--infilter=Text - txt - csv (StarCalc):44,34,76,1,1/2,0,true,false",
                        "--convert-to", "xlsx", "--outdir", output, *tables],
                       check=True, timeout=70, capture_output=True)
    records = []
    for csv, table in tables.items():
        xlsx = csv.with_suffix(".xlsx")
        wanted = {column+str(i):value for i,row in enumerate(table,1)
                  for column,value in zip("ABC", row, strict=True)}
        actual = cells(xlsx)
        assert actual == wanted, (csv.name, set(actual.items()) ^ set(wanted.items()))
        records.append(dict(period=csv.stem.split("-")[-1], cells=len(actual), rows=len(table)-1,
                            csv=hashlib.sha256(csv.read_bytes()).hexdigest(),
                            xlsx=hashlib.sha256(xlsx.read_bytes()).hexdigest()))
    result = dict(environment="Local, disposable SQLite. No provider requests.", importer=version,
                  restarted=True, promotions_after_restart=False, ticket_count=1, changes=1,
                  source_matched=True, new_user=True, initial_file_unchanged=True, files=records)
    text = json.dumps(result, ensure_ascii=False, indent=2)
    (output/"verification.json").write_text(text+"\n",encoding="utf-8")
    print(text)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Checks need assertions.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--soffice", default=shutil.which("soffice.com") or shutil.which("soffice") or
                        r"C:\Program Files\LibreOffice\program\soffice.com")
    args = parser.parse_args()
    check(args.soffice, args.output.resolve())
