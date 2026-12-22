"""The confirmation shown after a leave request was stored."""
from .people import PEOPLE


def write(request):
    person = PEOPLE[request["name"]]
    approver = PEOPLE[person["approver"]]["role"]
    return {"text": f"Pengajuan nomor {request['number']} untuk {request['name']} tersimpan. "
                    f"Menunggu persetujuan {approver.lower()}."}
