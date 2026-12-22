"""Exercise a local technical report and a private IT response."""

from flow import browser, checkout, expect, scan, scans, send, shot
from shop.commerce import advance, connection
from shop.ops import answer, review


with browser() as (browser_instance, page, path):
    get = page.get_by_test_id
    reports = path.parent / "conversations.db"
    order = checkout(page, "regular", True)
    advance(path, order, qa=True)
    page.reload()
    expect(get("order-status")).to_have_text("Dalam perjalanan")
    get("order-help").click()
    send(page, "Tombol di bawah ketutup saat dibuka di HP.")
    expect(get("help-status")).to_have_text("Perlu pemeriksaan tim")
    queued, = review(reports)
    assert queued["page"] == "order" and queued["reason"] == "NEEDS_REVIEW"
    assert not page.locator("dialog").get_by_text("Nomor laporan").count()
    expect(get("order-status")).to_have_text("Dalam perjalanan")
    scan(page, "queued")
    response = "Kami sedang memeriksa posisi tombol di layar ponsel."
    answer(reports, queued["id"], response, "IT")
    get("help-history").click()
    get("thread-" + queued["id"]).click()
    expect(get("help-status")).to_have_text("Terjawab")
    expect(page.locator("dialog")).to_contain_text(response)
    expect(get("order-status")).to_have_text("Dalam perjalanan")
    assert review(reports) == []
    shot(page, "local-it-review")
    scan(page, "staff reply")

    get("help-new").click()
    get("help-input").fill("Tolong ganti alamat pesanan")
    get("help-submit").click()
    expect(page.locator("dialog .error")).to_contain_text("Panduan belanja")
    assert not get("help-status").count()
    send(page, "<script>window.wrong=1</script> Tombol macet. " + "teks " * 145)
    assert not page.evaluate("Boolean(window.wrong)")
    assert page.locator("dialog script").count() == 0
    page.set_viewport_size({"width": 320, "height": 650})
    scan(page, "long report")
    get("help-history").click()
    expect(page.locator(".chat-history button")).to_have_count(2)
    scan(page, "history on 320")
    with connection(path.parent / "jira.db") as db:
        assert db.execute("SELECT count(*) FROM jira_outbox").fetchone()[0] == 0
    print("Private review, store diversion, untrusted text and order integrity passed.", len(scans), "scans")


