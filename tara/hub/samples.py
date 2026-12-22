"""The sample project every organisation starts with."""
from tara.core import flow
from tara.core.web import digest, new_id, token

from .projects import create as create_project

NOTE = ("Isi keranjang berbeda di perangkat lain",
        "Keranjang disimpan di perangkat yang kamu pakai. Kalau pindah dari komputer ke ponsel, "
        "pilih lagi barangnya di ponsel. Pesanan yang sudah dibayar tetap aman.")
MESSAGE = "Tadi saya pilih barang di komputer, tapi waktu buka di ponsel keranjangnya kosong."


def create(db, now, org_id, user_id, origin=None):
    """Runs inside the sign-up transaction. The example has no problem record, because a released problem
    in this project would switch the sample shop to its repaired script."""
    project = create_project(db, now, org_id, user_id, "Toko contoh", origin, sample=True)
    db.execute("""INSERT INTO repos(project_id,kind,name,branch,connected_by,created)
                  VALUES(?,'sample','toko-contoh','main',?,?)""", (project, user_id, now))
    note, ticket = new_id("NT"), new_id("TK")
    db.execute("INSERT INTO notes VALUES(?,?,?,?,?)", (note, project, *NOTE, now))
    nonce = token()
    # Nobody receives this receipt, so the example cannot be answered from outside.
    db.execute("""INSERT INTO tickets(id,org_id,project_id,nonce,input_hash,receipt,message,reporter_name,test,created,updated)
                  VALUES(?,?,?,?,?,?,?,'Contoh pelapor',1,?,?)""",
               (ticket, org_id, project, nonce, digest(MESSAGE), digest(token()), MESSAGE, now, now))
    flow.event(db, now, org_id, "received", "Laporan contoh.", ticket=ticket)
    flow.set_ticket(db, now, ticket, "explained", kind="note", answer=NOTE[1], note=note)
    flow.event(db, now, org_id, "explained", f"Dijawab dengan catatan \"{NOTE[0]}\".", ticket=ticket)
    db.execute("INSERT INTO reads VALUES(?,?,?)", (user_id, ticket, now))
    return project
