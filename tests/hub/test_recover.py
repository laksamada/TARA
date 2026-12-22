"""The operator command that makes a reset link on the server."""
import re

import pytest

from tara.core.settings import Settings
from tara.hub.recover import main

from .test_hub_helpers import HUB, PASSWORD, shop, world  # noqa: F401


@pytest.fixture
def recover(shop):
    def run(email):
        said = []
        status = main([email], settings=shop.settings, clock=lambda: shop.now, out=said.append)
        return status, "\n".join(said)
    return run


def test_the_only_owner_gets_back_in(shop, recover):
    status, said = recover(" Ani@Contoh.id ")
    code = re.search(re.escape(HUB) + r"/#/sandi/(\S{43})\n", said)[1]
    assert status == 0 and shop.one("SELECT count(*) FROM resets WHERE digest=?", code) == 0
    session = shop.guest().ok("POST", "/resets/" + code, {"password": "kata sandi baru"})
    assert session["user"]["id"] == "US-Ani" and session["role"] == "owner"
    shop.owner.no(401, "GET", "/projects")
    shop.guest().no(401, "POST", "/login", {"email": "ani@contoh.id", "password": PASSWORD})
    shop.guest().no(404, "POST", "/resets/" + code, {"password": "kata sandi lain"})
    assert tuple(shop.one("SELECT actor,target FROM audit WHERE action='member.reset'")) == ("Pengelola server", "US-Ani")
    assert code not in shop.one("SELECT group_concat(detail||target) FROM audit")


def test_a_link_expires_and_replaces_the_one_before(shop, recover):
    first, second = (recover("ani@contoh.id")[1].split("/#/sandi/")[1].split()[0] for _ in range(2))
    shop.guest().no(404, "POST", "/resets/" + first, {"password": "kata sandi baru"})
    shop.now += 24 * 3600 + 1
    shop.guest().no(404, "POST", "/resets/" + second, {"password": "kata sandi baru"})


def test_accounts_without_a_usable_link_are_reported(shop, recover):
    assert recover("tidak@ada.id") == (1, "No account uses that email.")
    shop.org("B")
    shop.run("INSERT INTO memberships VALUES('B','US-Ani','owner',NULL,1)")
    assert recover("ani@contoh.id")[0] == 1 and "several organisations" in recover("ani@contoh.id")[1]
    shop.run("DELETE FROM memberships WHERE user_id='US-Citra'")
    assert recover("citra@contoh.id")[0] == 1 and "invitation" in recover("citra@contoh.id")[1]
    assert shop.one("SELECT count(*) FROM resets") == 0


def test_a_wrong_folder_does_not_get_a_new_database(tmp_path):
    said = []
    assert main(["ani@contoh.id"], settings=Settings(tmp_path / "none"), out=said.append) == 1
    assert "TARA_DATA_DIR" in said[0] and not (tmp_path / "none").exists()
