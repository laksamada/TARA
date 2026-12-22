"""Checks a cart and turns it into an order."""
import itertools
import json

from . import catalog
from .shipping import shipping_cost

NUMBERS = itertools.count(1001)


class Refused(ValueError):
    """The customer can fix this. The message is shown on the page."""


def read(data):
    try:
        cart = json.loads(data)
        items = [(str(item["id"]), int(item["quantity"])) for item in cart["items"]]
        city = str(cart["city"])
    except (ValueError, KeyError, TypeError):
        raise Refused("Isi keranjang tidak bisa dibaca.") from None
    items = [(product, quantity) for product, quantity in items if quantity]
    if not items:
        raise Refused("Pilih minimal satu barang.")
    if city not in catalog.CITIES or any(catalog.price(p) is None or not 0 < q <= 20 for p, q in items):
        raise Refused("Barang atau kota ini tidak tersedia.")
    return items, city


def place(data):
    items, city = read(data)
    subtotal = sum(catalog.price(product) * quantity for product, quantity in items)
    shipping = shipping_cost(subtotal, city)
    return {"number": f"TM-{next(NUMBERS)}", "subtotal": subtotal, "shipping": shipping, "total": subtotal + shipping}
