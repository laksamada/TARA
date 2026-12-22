"""Checks and stores leave requests. They live in memory until the server restarts."""
import itertools
import json
from datetime import date

from .people import PEOPLE

NUMBERS, SAVED = itertools.count(1), {}


class Refused(ValueError):
    """The person can fix this. The message is shown on the page."""


def save(data):
    try:
        form = json.loads(data)
        name, reason = str(form["name"]), str(form["reason"]).strip()
        day = date.fromisoformat(str(form["day"]))
    except (ValueError, KeyError, TypeError):
        raise Refused("Pilih tanggal cuti dulu.") from None
    if name not in PEOPLE:
        raise Refused("Nama ini tidak ada di daftar pegawai.")
    if not reason:
        raise Refused("Alasan cuti wajib diisi.")
    number = next(NUMBERS)
    SAVED[number] = {"number": number, "name": name, "day": day.isoformat(), "reason": reason[:200]}
    return SAVED[number]


def find(number):
    return SAVED.get(number)


def latest():
    return [SAVED[number] for number in sorted(SAVED, reverse=True)[:5]]
