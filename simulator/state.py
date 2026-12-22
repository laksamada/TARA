import csv
import io
import json
from dataclasses import asdict
from sqlite3 import Connection, Row

from .fixtures import Issue, Job, Page, Record, performance


TRANSIENT_ERRORS = {"UPSTREAM_TIMEOUT", "STORAGE_BUSY", "GATEWAY_BUSY", "QUEUE_TIMEOUT"}
ORDER_FIELDS = {"shipment", "address", "delivery", "note", "recipient"}
SERVICES = {"export": "exports", "order": "orders"}
RELEASES = {"niaga": "niaga-4.8.2", "people": "ruang-2.6.1", "expense": ""}
PUBLIC = ("ref", "site", "kind", "title", "subtitle", "status", "value", "detail", "period", "downloadable")
CSV_COLUMNS = ("Referensi", "Laporan", "Periode", "Tanggal", "Kunjungan", "Pesanan")


def insert_page(db: Connection, space: str, position: int, page: Page, now: float):
    data = page.data
    details = asdict(data) if isinstance(data, Issue) else {}
    writable = page.site == "niaga" and isinstance(data, (Job, Record))
    db.execute(
        """INSERT INTO pages(space, ref, position, kind, site, title, subtitle, period, details, fault, writable)
           VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
        (space, page.ref, position, page.kind, page.site, page.title, page.subtitle,
         page.period, json.dumps(details), page.fault, writable),
    )
    db.executemany("INSERT INTO readers VALUES(?,?,?)", [(space, actor, page.ref) for actor in page.actors])
    if isinstance(data, Job):
        for number in range(1, data.attempts + 1):
            db.execute(
                "INSERT INTO job_runs VALUES(?,?,?,?,?,?,?,?)",
                (space, page.ref, number, data.status, data.error, True, True, now - 60 * (data.attempts - number)),
            )
        db.executemany(
            "INSERT INTO campaign_days VALUES(?,?,?,?,?,?)",
            [(space, page.ref, i, day["day"], day["visits"], day["orders"])
             for i, day in enumerate(performance(page.period))],
        )
        if data.status == "SUCCEEDED":
            store_file(db, space, page.ref, data.attempts, now)
    elif isinstance(data, Record):
        db.execute(
            "INSERT INTO source_records VALUES(?,?,?,?,?)",
            (space, page.ref, data.field, data.source_version, data.original),
        )
        frozen = page.fault in ("rendering", "frozen_view")
        db.execute(
            "INSERT INTO replicas(space, ref, version, value, view_override) VALUES(?,?,?,?,?)",
            (space, page.ref, data.replica_version,
             data.original if page.fault == "rendering" else data.displayed,
             data.displayed if frozen else None),
        )
    elif page.ref == "leave-confirm":
        db.execute("INSERT INTO leave_requests VALUES(?,?,?,?)", (space, "CT-2049", page.ref, now))


def days(db: Connection, space: str, ref: str) -> list[dict]:
    rows = db.execute(
        "SELECT day, visits, orders FROM campaign_days WHERE space=? AND ref=? ORDER BY position",
        (space, ref),
    )
    return [dict(row) for row in rows]


def store_file(db: Connection, space: str, ref: str, attempt: int, available_at: float):
    report = db.execute("SELECT * FROM pages WHERE space=? AND ref=?", (space, ref)).fetchone()
    stream = io.StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerow(CSV_COLUMNS)
    entries = days(db, space, ref)
    if report["fault"] == "partial":
        entries = entries[:1]
    for day in entries:
        writer.writerow((ref, report["title"], report["period"], day["day"], day["visits"], day["orders"]))
    db.execute("INSERT INTO exports VALUES(?,?,?,?,?,?)",
               (space, ref, attempt, report["period"], stream.getvalue(), available_at))


def complete_file(db: Connection, page: Row, file: Row) -> bool:
    if file["period"] != page["period"] or not file["body"]:
        return False
    expected = days(db, page["space"], page["ref"])
    try:
        reader = csv.DictReader(io.StringIO(file["body"], newline=""), strict=True)
        if reader.fieldnames != list(CSV_COLUMNS):
            return False
        records = list(reader)
    except csv.Error:
        return False
    if not expected or len(records) != len(expected):
        return False
    for actual, day in zip(records, expected):
        if actual != {
            "Referensi": page["ref"], "Laporan": page["title"], "Periode": page["period"],
            "Tanggal": day["day"], "Kunjungan": str(day["visits"]), "Pesanan": str(day["orders"]),
        }:
            return False
    return True


def export_state(db: Connection, page: Row, now: float) -> dict:
    args = (page["space"], page["ref"])
    runs = db.execute("SELECT * FROM job_runs WHERE space=? AND ref=? ORDER BY attempt", args).fetchall()
    latest = runs[-1]
    files = db.execute("SELECT * FROM exports WHERE space=? AND ref=?", args).fetchall()
    running = any(run["status"] == "RUNNING" for run in runs)
    transient = latest["error"] in TRANSIENT_ERRORS
    status, signal = "FAILED", "TRANSIENT_FAILURE" if transient else "BLOCKED"
    value, detail = "Unduhan gagal", "Laporan belum bisa diunduh. Coba lagi nanti."
    observation = f"Percobaan {latest['attempt']} gagal ({latest['error']}). Ada {len(files)} hasil tersimpan."
    if running:
        status, signal = "RUNNING", "ACTIVE_JOB"
        value, detail = "Sedang diproses", "Laporan sedang disiapkan."
        observation = "Proses ekspor masih aktif. Percobaan lain akan menghasilkan duplikat."
    elif latest["status"] == "SUCCEEDED":
        if len(files) != 1 or files[0]["attempt"] != latest["attempt"] or not complete_file(db, page, files[0]):
            signal = "PARTIAL_OUTPUT"
            value, detail = "Laporan belum lengkap", "Sebagian isi laporan belum tersedia."
            observation = "Proses selesai, tetapi hasil tidak cocok dengan data kampanye dan periode."
        elif files[0]["available_at"] > now:
            status, signal = "RUNNING", "PENDING"
            value, detail = "Sedang diproses", "Laporan belum siap diunduh."
            observation = "Berkas lengkap tersimpan, tetapi belum tersedia untuk diunduh."
        else:
            status, signal = "READY", "COMPLETE"
            value, detail = "Siap diunduh", "Laporan lengkap tersedia dalam format CSV."
            observation = "Satu berkas tersedia. Isi, referensi dan periode sesuai dengan laporan sumber."
    return {
        "version": str(latest["attempt"]), "attempts": len(runs), "output_count": len(files),
        "status": status, "signal": signal, "value": value, "detail": detail, "observation": observation,
        "downloadable": status == "READY", "running": running, "transient": transient,
        "dependency_ok": bool(latest["dependency_ok"]), "retry_safe": bool(latest["retry_safe"]),
        "error": latest["error"], "job_status": latest["status"],
    }


def record_state(db: Connection, page: Row) -> dict:
    args = (page["space"], page["ref"])
    source = db.execute("SELECT * FROM source_records WHERE space=? AND ref=?", args).fetchone()
    copy = db.execute("SELECT * FROM replicas WHERE space=? AND ref=?", args).fetchone()
    value = copy["value"] if copy["view_override"] is None else copy["view_override"]
    conflict = bool(copy["local_edits"] or copy["busy"] or copy["version"] > source["version"])
    same = source["version"] == copy["version"]
    if same and source["value"] != copy["value"]:
        conflict = True
    signal, observation = "IN_SYNC", "Sumber, salinan dan tampilan sesuai."
    reproduction = ""
    if conflict:
        signal, observation = "CONFLICT", "Versi atau perubahan lain bertentangan dengan sinkronisasi."
    elif not same:
        signal = "VERSION_LAG"
        observation = f"Versi sumber {source['version']}. Salinan halaman masih versi {copy['version']}."
    elif value != source["value"]:
        if page["fault"] == "rendering":
            signal, observation = "CODE_DEFECT", "Halaman merender status lama meski kedua versi data sama."
            reproduction = "Buka detail pesanan dan muat ulang. Status lama tetap muncul pada rilis ini."
        else:
            signal, observation = "VIEW_LAG", "Kedua versi data sesuai. Tampilan masih memuat nilai lama."
    return {
        "version": f"{source['version']}:{copy['version']}",
        "source_version": source["version"], "replica_version": copy["version"],
        "source_value": source["value"], "replica_value": copy["value"], "value": value,
        "field": source["field"], "conflict": conflict, "running": bool(copy["busy"]),
        "local_edits": bool(copy["local_edits"]), "signal": signal, "observation": observation,
        "reproduction": reproduction, "status": "AVAILABLE" if signal == "IN_SYNC" else "STALE",
        "detail": "Data sudah diperbarui." if signal == "IN_SYNC" else "Pembaruan terakhir pukul 08.35 WIB.",
    }


def snapshot(db: Connection, page: Row, now: float) -> dict:
    kind = page["kind"]
    state = {
        "ref": page["ref"], "site": page["site"], "kind": kind, "title": page["title"],
        "subtitle": page["subtitle"], "period": page["period"], "service": SERVICES.get(kind, kind),
        "release": RELEASES[page["site"]], "component": page["ref"] if kind == "leave" else kind,
        "writable": bool(page["writable"]), "version": "1", "downloadable": False,
        "reproduction": "", "running": False, "retry_safe": False, "transient": False,
        "dependency_ok": False, "conflict": False, "attempts": 0, "output_count": 0,
        "source_version": None, "replica_version": None, "source_value": "", "replica_value": "",
    }
    if kind == "export":
        state.update(export_state(db, page, now))
    elif kind in ("order", "directory") and page["fault"] != "denied":
        state.update(record_state(db, page))
    else:
        state.update(json.loads(page["details"]))
        if page["ref"] == "leave-confirm":
            count = db.execute(
                "SELECT count(*) FROM leave_requests WHERE space=? AND ref=?",
                (page["space"], page["ref"]),
            ).fetchone()[0]
            state["submission_count"] = count
            if count == 1:
                state["observation"] = "Pengajuan tersimpan sekali. " + state["observation"]
            else:
                state["signal"] = "CONFLICT"
                state["conflict"] = True
                state["observation"] = "Jumlah pengajuan tidak sesuai. Periksa riwayat sebelum mengirim ulang."
    state["defect"] = state["signal"] == "CODE_DEFECT"
    return state
