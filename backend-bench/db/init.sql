CREATE TABLE items (
    id    SERIAL PRIMARY KEY,
    name  TEXT    NOT NULL,
    price INTEGER NOT NULL
);
INSERT INTO items (name, price)
SELECT 'item-' || g, (g * 37) % 10000 FROM generate_series(1, 10000) g;
ANALYZE items;
