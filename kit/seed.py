"""First contents of the kit: two accounts and one site that is ready to use. The other site is left to the tester."""
import secrets
import time

from tara.core import flow
from tara.core.web import new_id
from tara.hub import accounts, projects, samples

from .process import SITES

PEOPLE = (("owner", "Pemilik", "Rani Wijaya", "pemilik@contoh.test"),
          ("developer", "Developer", "Bagas Pratama", "developer@contoh.test"))
NOTE = ("Alasan cuti wajib diisi",
        "Formulir cuti menolak pengajuan yang alasannya kosong, dan pengajuan itu belum tersimpan. "
        "Tulis alasan singkat, misalnya keperluan keluarga, lalu kirim lagi.")


def seed(db, sites, settings, accounts_file):
    """Fill an empty database. Returns False when there already are accounts."""
    with db.read() as connection:
        if connection.execute("SELECT 1 FROM users LIMIT 1").fetchone():
            return False
    made = {role: secrets.token_urlsafe(12) for role, *_ in PEOPLE}
    hashed = {role: accounts.fresh(password) for role, password in made.items()}
    now, org, office = time.time(), new_id("OR"), next(site for site in SITES if site.id == "b")
    # Written first: a password that nobody can read would leave the kit without a way in.
    lines = [f"{label}\n  Email       {email}\n  Kata sandi  {made[role]}\n" for role, label, _, email in PEOPLE]
    accounts_file.write_text(f"Akun paket uji Tara. Masuk di {settings.hub_origin}\n\n" + "\n".join(lines), encoding="utf-8")
    with db.write() as connection:
        connection.execute("INSERT INTO orgs VALUES(?,'Nusantara Digital',?)", (org, now))
        ids = {}
        for role, _, name, email in PEOPLE:
            ids[role] = accounts.add_user(connection, now, email, name, hashed[role])
            connection.execute("INSERT INTO memberships VALUES(?,?,?,NULL,?)", (org, ids[role], role, now))
        samples.create(connection, now, org, ids["owner"], settings.intake_origin)
        project = projects.create(connection, now, org, ids["owner"], office.name, sites.url(office))
        connection.execute("INSERT INTO notes VALUES(?,?,?,?,?)", (new_id("NT"), project, *NOTE, now))
        connection.execute("INSERT INTO repos VALUES(?,'local',NULL,NULL,?,'main',?,?)", (project, office.repo, ids["owner"], now))
        connection.execute("UPDATE projects SET code_access='cloud' WHERE id=?", (project,))
        flow.audit(connection, now, org, "org.create", org, "Paket uji disiapkan.")
        key = connection.execute("SELECT site_key FROM projects WHERE id=?", (project,)).fetchone()["site_key"]
    sites.tag(office).write_text(f'<script src="{settings.intake_origin}/widget/v1.js" data-site="{key}" crossorigin async></script>',
                                 encoding="utf-8", newline="")
    return True
