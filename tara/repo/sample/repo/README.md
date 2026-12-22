# Toko contoh

A small shop without a framework. It exists to practise with Tara. No money is involved.

```sh
npm start     # http://localhost:3000
npm test
```

| Path | Purpose |
| --- | --- |
| `server/index.js` | Serves the page and accepts `POST /api/orders` |
| `server/orders.js` | Checks an order against the price list and stores it in memory |
| `public/` | The page and its styles |
| `src/products.js` | Price list |
| `src/cart.js` | Cart contents and voucher |
| `src/checkout.js` | Turns a cart into an order |
| `src/main.js` | Connects the page to the cart and the checkout |

## Changes

- **2.3.0** The cart keeps the voucher itself. `readCart()` returns `voucher`, which is `null` when none is used. It replaces
  the old `discount` object that was always present.
- **2.2.0** The server recalculates every total.
