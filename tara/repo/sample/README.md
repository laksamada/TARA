# Sample shop

`repo/` is the repository of every sample project. `/sample/{site_key}` runs its `src/checkout.js` unchanged, so the fault that a
visitor reports is the fault that the analysis finds. This page is for whoever maintains that page.

## Loading checkout.js

| Rule | Detail |
| --- | --- |
| Address | `/sample/{site_key}/checkout.js` |
| Kind | ES module without imports. Use `<script type="module">` or `import()`. A classic script fails on `export`. |
| Export | `checkout(cart)`, synchronous |
| Argument | `{ items: { id, name, price, quantity }[], voucher: { code, percent } \| null }`, the value that `readCart()` in `repo/src/cart.js` returns. Prices are whole rupiah. |
| Result | `{ items: { id, quantity }[], subtotal, discount, total }` |
| DOM | None. The module reads and writes no elements, so the page may use any ids. |
| Network | None. The page decides what happens with the result. |

```js
const { checkout } = await import("/sample/" + siteKey + "/checkout.js");
payButton.addEventListener("click", () => {
  const order = checkout({ items, voucher: null });
  result.textContent = "Total " + order.total;
});
```

Do not add `discount` to the cart and do not catch the error. The widget records it only when it stays uncaught.
The ids in `repo/public/index.html` (`products`, `cart`, `voucher`, `pay`, `status`) belong to the shop's own page and `src/main.js`.
The sample page does not need them.

## The fault

`checkout()` still reads `cart.discount.percent`. Version 2.3.0 of the cart replaced `discount` with `voucher`. Every press of "Bayar",
with or without a voucher, throws before anything is returned:

| Browser | Message |
| --- | --- |
| Chrome, Edge | `TypeError: Cannot read properties of undefined (reading 'percent')` |
| Firefox | `TypeError: can't access property "percent", cart.discount is undefined` |
| Safari | `TypeError: undefined is not an object (evaluating 'cart.discount.percent')` |

## The other files

- `fixed/checkout.js` is served instead once a problem in the project is `released` or `verified`. With two mugs, one tea and one
  tray (Rp210.000) it returns 210000 without a voucher and 189000 with `HEMAT10`.
- `answers.json` holds the scripted diagnosis for the test kit. Its edit applied to `repo/src/checkout.js` gives exactly
  `fixed/checkout.js`. `tests/hub/test_repo_sample.py` checks this, so change the three files together.
