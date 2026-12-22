"""Synthetic customer checks against a private set of Sela orders on Railway."""

import argparse
import json
import secrets
import time
from pathlib import Path
from uuid import uuid4

import httpx

from backend.config import ROOT

SITE="https://tara-production-8d7b1953.up.railway.app"
LOCAL=ROOT/".local"/"sela-private"
CATALOG={"owner":("Ayu Permata","aruna","laras"), "id":("Dara Putri","aruna","tirta"),
         "en":("Amir Pratama","aruna","tirta")}


def read(name):
    return json.loads((LOCAL/f"{name}.json").read_text(encoding="utf8"))


def save(name,data):
    tmp=LOCAL/f"{name}.tmp"
    tmp.write_text(json.dumps(data,indent=2),encoding="utf8")
    tmp.replace(LOCAL/f"{name}.json")


class Buyer:
    def __init__(self,role,*,register=False):
        self.role=role
        self.client=httpx.Client(base_url=SITE+"/api/",timeout=32,headers={"Origin":SITE})
        assert self.client.get("health").raise_for_status().json()=={"ok":True,"service":"sela"}
        self.csrf=""
        self.req("GET","state")
        who,*_=CATALOG[role]
        path=LOCAL/f"{role}.json"
        if register and not path.exists():
            data={"email":secrets.token_hex(15)+"@qa.sela.invalid","password":secrets.token_urlsafe(25),
                  "requests":{m:str(uuid4()) for m in ("lag","defect","normal")},"orders":{}}
            save(role,data)
        self.data=read(role)
        creds={k:self.data[k] for k in ["email","password"]}
        if not self.data.get("registered"):
            if not register:
                raise SystemExit("Prepare the QA account first")
            result=self.req("POST","register",dict(creds,name=who),statuses=(200,409))
            if "user" not in result:
                self.req("POST","login",creds)
            self.data["registered"]=True
            save(role,self.data)
        else:
            self.req("POST","login",creds)

    def req(self,method,path,body=None,statuses=(200,)):
        response=self.client.request(method,path,json=body,headers={"X-CSRF-Token":self.csrf})
        if response.status_code not in statuses:
            raise RuntimeError(f"{method} {path.split('/')[0]} HTTP {response.status_code}")
        data=response.json()
        if isinstance(data,dict) and "csrf" in data:
            self.csrf=data["csrf"]
        return data

    def checkout(self,mode,sku,recipient):
        if mode in self.data["orders"]:
            return self.data["orders"][mode]
        products=self.req("GET","products")
        item=next(p for p in products if p["id"]==sku)
        entry={"product_id":sku,"quantity":1}
        self.req("PUT","cart",entry)
        body={"request_id":self.data["requests"][mode],"items":[dict(entry,price=item["price"])],
              "recipient":recipient,"address":"Jalan Contoh 17, Bandung","phone":"080000000000","delivery":"regular"}
        order=self.req("POST","orders",body)
        assert self.req("POST","orders",body)["id"]==order["id"]
        assert order["total"]==item["price"]+20000 and order["status"]=="processing"
        self.data["orders"][mode]=order["id"]
        save(self.role,self.data)
        return order["id"]

    def close(self):
        self.req("POST","logout",{})
        self.client.close()


def setup():
    LOCAL.mkdir(parents=True,exist_ok=True)
    batch={}
    for role,(who,first,second) in CATALOG.items():
        c=Buyer(role,register=True)
        for mode,sku in [("lag",first),("defect",second)]+([("normal","piring")] if role=="owner" else []):
            batch[c.checkout(mode,sku,who)]=mode
        assert len(c.req("GET","orders"))==len(c.data["orders"])
        c.close()
        print(role,"cart, duplicate checkout and owned history OK")
    assert len(batch)==7
    print("Synthetic orders",len(batch))


def verify():
    summary={"site":SITE,"checked":time.time(),"accounts":{}}
    for role in CATALOG:
        c=Buyer(role)
        rows=c.req("GET","orders")
        assert {x["id"] for x in rows}==set(c.data["orders"].values())
        other=read("owner" if role!="owner" else "id")["orders"]["lag"]
        c.req("GET","orders/"+other,statuses=(404,))
        statuses={}
        for mode,ref in c.data["orders"].items():
            order=c.req("GET","orders/"+ref)
            statuses[mode]=order["status"]
            assert order["history"][-1]["status"]==order["status"]
        if role != "owner":
            before=len(c.req("GET","help"))
            c.req("POST","help",{"message":"Ongkirnya berapa?", "page":"home",
                                 "request_id":str(uuid4())},statuses=(422,))
            assert len(c.req("GET","help"))==before
        existing=c.req("GET","help")
        summary["accounts"][role]={"distinct_orders":len(rows),"orders":statuses,"denied_other_order":True,
                                    "conversations":[[t["status"],bool(t["jira_key"])] for t in existing]}
        c.close()
        print(role,statuses,"isolation verified")
    assert all(status == "shipped" for account in summary["accounts"].values()
               for status in account["orders"].values())
    return summary


def note():
    owner=read("owner")
    content=f"""Akun uji pribadi untuk Sela

Buka {SITE}/#akun
Email    {owner['email']}
Sandi    {owner['password']}

Gunakan data rekaan. Tidak ada pembayaran atau kiriman barang fisik.
Untuk melaporkan gangguan, buka halaman yang bermasalah dan pilih “Laporkan kendala situs”.
Di ponsel, ketuk ikon Tara atau buka menu. Pilih “Riwayat” untuk membaca tanggapan tim IT.
Informasi produk atau pesanan tersedia melalui Panduan belanja di bagian bawah halaman.

Portal khusus insiden aplikasi
{SITE}/tara/

Portal mempunyai sesi uji tersendiri. Buka Laporan mingguan, lalu laporkan unduhan yang gagal.
Setelah perbaikan terverifikasi, buat laporan berikutnya dan periksa berkas yang baru.
"""
    (LOCAL/"Akses-Sela.txt").write_text(content,encoding="utf-8-sig")


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("action",choices=["prepare","verify","note"])
    parser.add_argument("--output",type=Path)
    args=parser.parse_args()
    if args.action=="prepare":
        setup()
    elif args.action=="note":
        note()
    else:
        summary=verify()
        if args.output:
            with args.output.open("x",encoding="utf8") as fp:
                json.dump(summary,fp,indent=2)
