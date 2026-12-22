PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;
BEGIN IMMEDIATE;

CREATE TABLE IF NOT EXISTS customers (
    id TEXT PRIMARY KEY NOT NULL,
    created REAL NOT NULL,
    name TEXT,
    email TEXT UNIQUE,
    salt BLOB,
    password_hash BLOB,
    merged_into TEXT REFERENCES customers(id),
    CHECK ((email IS NULL AND name IS NULL AND salt IS NULL AND password_hash IS NULL)
        OR (email IS NOT NULL AND name IS NOT NULL AND salt IS NOT NULL AND password_hash IS NOT NULL
            AND merged_into IS NULL))
);
CREATE INDEX IF NOT EXISTS guest_links ON customers(merged_into) WHERE merged_into IS NOT NULL;

CREATE TABLE IF NOT EXISTS sessions (
    digest BLOB PRIMARY KEY NOT NULL,
    owner TEXT NOT NULL REFERENCES customers(id) ON DELETE CASCADE,
    csrf TEXT NOT NULL,
    expires REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS session_expiry ON sessions(expires);
CREATE INDEX IF NOT EXISTS session_owner ON sessions(owner);

CREATE TABLE IF NOT EXISTS rate_limits (
    digest BLOB PRIMARY KEY NOT NULL,
    expires REAL NOT NULL,
    hits INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS rate_expiry ON rate_limits(expires);

CREATE TABLE IF NOT EXISTS products (
    id TEXT PRIMARY KEY NOT NULL,
    details TEXT NOT NULL,
    price INTEGER NOT NULL CHECK(price > 0),
    stock INTEGER NOT NULL CHECK(stock >= 0),
    position INTEGER NOT NULL,
    active INTEGER NOT NULL CHECK(active IN (0,1))
);

CREATE TABLE IF NOT EXISTS cart (
    owner TEXT NOT NULL REFERENCES customers ON DELETE CASCADE,
    product_id TEXT NOT NULL REFERENCES products,
    quantity INTEGER NOT NULL CHECK(quantity BETWEEN 1 AND 10),
    PRIMARY KEY(owner, product_id)
);

CREATE TABLE IF NOT EXISTS favorites (
    owner TEXT NOT NULL REFERENCES customers ON DELETE CASCADE,
    product_id TEXT NOT NULL REFERENCES products,
    PRIMARY KEY(owner, product_id)
);

CREATE TABLE IF NOT EXISTS orders (
    id TEXT PRIMARY KEY NOT NULL,
    owner TEXT NOT NULL REFERENCES customers,
    request_id TEXT NOT NULL,
    fingerprint BLOB NOT NULL,
    created REAL NOT NULL,
    recipient TEXT NOT NULL,
    phone TEXT NOT NULL,
    address TEXT NOT NULL,
    delivery TEXT NOT NULL CHECK(delivery IN ('pickup','regular')),
    shipping INTEGER NOT NULL CHECK(shipping >= 0),
    total INTEGER NOT NULL CHECK(total > 0),
    revision INTEGER NOT NULL CHECK(revision > 0),
    status TEXT NOT NULL CHECK(status IN ('processing','ready','shipped','received','cancelled')),
    UNIQUE(owner,request_id)
);
CREATE INDEX IF NOT EXISTS order_history ON orders(owner,created DESC);

CREATE TABLE IF NOT EXISTS order_items (
    order_id TEXT NOT NULL REFERENCES orders,
    product_id TEXT NOT NULL REFERENCES products,
    quantity INTEGER NOT NULL CHECK(quantity BETWEEN 1 AND 10),
    price INTEGER NOT NULL CHECK(price > 0),
    name TEXT NOT NULL,
    image TEXT NOT NULL,
    PRIMARY KEY(order_id,product_id)
);

CREATE TABLE IF NOT EXISTS order_events (
    order_id TEXT NOT NULL REFERENCES orders,
    revision INTEGER NOT NULL CHECK(revision > 0),
    status TEXT NOT NULL CHECK(status IN ('processing','ready','shipped','received','cancelled')),
    at REAL NOT NULL,
    PRIMARY KEY(order_id,revision)
);

-- Leave v1 projection and receipt tables intact for historical audit only.
PRAGMA user_version=2;
COMMIT;
