import { createServer } from "node:http";
import { readFile } from "node:fs/promises";
import { InvalidOrder, place } from "./orders.js";

const FILES = {
  "/": ["public/index.html", "text/html; charset=utf-8"],
  "/styles.css": ["public/styles.css", "text/css; charset=utf-8"],
  "/src/main.js": ["src/main.js", "text/javascript; charset=utf-8"],
  "/src/cart.js": ["src/cart.js", "text/javascript; charset=utf-8"],
  "/src/checkout.js": ["src/checkout.js", "text/javascript; charset=utf-8"],
  "/src/products.js": ["src/products.js", "text/javascript; charset=utf-8"],
};
const root = new URL("../", import.meta.url);

function send(response, status, body) {
  response.writeHead(status, { "Content-Type": "application/json" }).end(JSON.stringify(body));
}

async function body(request) {
  let text = "";
  for await (const part of request) {
    text += part;
    if (text.length > 10_000) throw new InvalidOrder("Pesanan terlalu besar.");
  }
  return JSON.parse(text);
}

const server = createServer(async (request, response) => {
  const { pathname } = new URL(request.url, "http://localhost");
  try {
    if (request.method === "POST" && pathname === "/api/orders") {
      const order = place(await body(request));
      return send(response, 201, { number: order.number, total: order.total });
    }
    const file = request.method === "GET" && Object.hasOwn(FILES, pathname) && FILES[pathname];
    if (!file) return send(response, 404, { error: "Halaman tidak ditemukan." });
    response.writeHead(200, { "Content-Type": file[1] }).end(await readFile(new URL(file[0], root)));
  } catch (error) {
    if (error instanceof InvalidOrder || error instanceof SyntaxError) return send(response, 422, { error: error.message });
    console.error(error);
    send(response, 500, { error: "Terjadi kesalahan di server." });
  }
});

server.listen(process.env.PORT ?? 3000, () => console.log("http://localhost:" + server.address().port));
