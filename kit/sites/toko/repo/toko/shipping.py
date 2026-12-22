"""Courier prices in whole rupiah."""
FREE_FROM = 200_000
COURIERS = {
    "Palu": [("reguler", 12_000), ("kilat", 21_000)],
    "Makassar": [("reguler", 18_000), ("kilat", 34_000)],
    "Manado": [("reguler", 19_000)],
}


def shipping_cost(subtotal, city):
    """The cheapest courier for the city. Orders of FREE_FROM or more need no courier price."""
    couriers = [] if subtotal >= FREE_FROM else COURIERS[city]
    return min(price for _, price in couriers)
