"""What the shop sells and where it delivers. Prices are whole rupiah."""
PRODUCTS = [
    {"id": "kopi", "name": "Kopi Toraja 250 g", "price": 78_000, "quantity": 2},
    {"id": "gelas", "name": "Gelas keramik", "price": 45_000, "quantity": 1},
    {"id": "nampan", "name": "Nampan rotan", "price": 88_000, "quantity": 0},
]
CITIES = {"Palu", "Makassar", "Manado"}


def price(product_id):
    return next((item["price"] for item in PRODUCTS if item["id"] == product_id), None)
