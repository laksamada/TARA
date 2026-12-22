# Toko Melati

A small shop for the Tara test kit. No money, no real addresses, no database.

- `server.py` answers requests. `python server.py` starts it on the port in `PORT` (5101 when empty).
- `toko/orders.py` turns a cart into an order and `toko/shipping.py` works out the courier price.
- `public/` holds the page. It shows a short message when the server cannot take the order.
- Run the tests with `python -m unittest discover tests`.

Orders of Rp200.000 or more ship for free.
