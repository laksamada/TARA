"""Private operator commands. Keep the application volume and this CLI off the public web."""

import argparse
import json
import re
import sqlite3
import time

from .commerce import connection, iso
from .helpdesk import encode, message
from .jira import Jira
from .main import service_config
from .triage import scrub


def review(path, cid=None):
    with connection(path) as db:
        if not cid:
            return [dict(r) for r in db.execute(
                "SELECT id,page,reason,updated FROM conversations WHERE status='review' ORDER BY updated LIMIT 150")]
        row = db.execute("""SELECT id,status,page,reason,messages,evidence,proposed,checks,incident
                           FROM conversations WHERE id=?""", (cid,)).fetchone()
        if not row:
            raise ValueError("No report with this reference")
        return {k: (json.loads(v) if v and k in {"messages","evidence","proposed","checks"} else v)
                for k,v in dict(row).items()}


def answer(path, cid, response, initials):
    response = " ".join(response.split())
    if not 3 <= len(response) <= 600 or response!=scrub(response):
        raise ValueError("Reply must be 3 to 600 characters, without private details, links or tokens")
    if not re.fullmatch(r"[A-Za-z0-9_.-]{2,24}",initials):
        raise ValueError("Use a short staff handle")
    with connection(path, write=True) as db:
        item = db.execute("SELECT messages FROM conversations WHERE id=? AND status='review'",(cid,)).fetchone()
        if not item:
            raise ValueError("This item is not awaiting human review")
        lines = json.loads(item["messages"])+[message("tara","Pesan dari tim Sela. "+response)]
        db.execute("""UPDATE conversations SET status='answered',messages=?,updated=?,reason=?
                    WHERE id=?""",(encode(lines),time.time(),"STAFF_"+initials,cid))


def stock(path, product, quantity):
    if not 0 <= quantity <= 1000000:
        raise ValueError("Out of stock range")
    with connection(path,write=True) as db:
        if not db.execute("UPDATE products SET stock=? WHERE id=? AND active=1",
                          (quantity,product)).rowcount:
            raise ValueError("No active product")


def main():
    p=argparse.ArgumentParser(description=__doc__)
    commands=p.add_subparsers(dest="task",required=True)
    for name in ("pending","orders","check-jira","integrity"):
        commands.add_parser(name)
    commands.add_parser("show").add_argument("case")
    response=commands.add_parser("answer")
    response.add_argument("case")
    response.add_argument("--staff",required=True)
    response.add_argument("--text",required=True)
    inventory=commands.add_parser("stock")
    inventory.add_argument("product")
    inventory.add_argument("quantity",type=int)
    args=p.parse_args()
    data,env=service_config()
    orders=data/"sela.db"
    reports=data/"conversations.db"
    if args.task=="check-jira":
        print(encode(Jira.from_env(env,data/"jira.db").preflight()))
        return
    if not orders.is_file() or not reports.is_file():
        p.error("Start Sela with the intended DATA_DIR first")
    try:
        if args.task in {"pending","show"}:
            print(json.dumps(review(reports,getattr(args,"case",None)),ensure_ascii=True,indent=2))
        elif args.task=="answer":
            answer(reports,args.case,args.text,args.staff)
        elif args.task=="stock":
            stock(orders,args.product,args.quantity)
        elif args.task=="integrity":
            for path in (orders,reports,data/"jira.db",data/"usage.db"):
                if path.is_file():
                    with connection(path) as db:
                        if db.execute("PRAGMA integrity_check").fetchall()[0][0]!="ok" or db.execute(
                                "PRAGMA foreign_key_check").fetchone():
                            raise ValueError(f"DB check failed: {path.name}")
                        print(path.name, "ok")
        else:
            with connection(orders) as db:
                for row in db.execute("""SELECT id,delivery,created FROM orders
                                      WHERE status='processing' ORDER BY created LIMIT 100"""):
                    print(row["id"],row["delivery"],iso(row["created"]))
    except (ValueError, sqlite3.Error) as exc:
        p.error(str(exc))


if __name__=="__main__":
    main()
