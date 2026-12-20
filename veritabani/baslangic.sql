-- SqlDeneLLM v3 — PostgreSQL 16 Laboratuvar Şeması (4 Tablo, 15 Sütun, 3 Foreign Key)
-- Tüm Hakları Saklıdır (c) 2026 Seydi Eryılmaz (@seydivakkas)

CREATE SCHEMA IF NOT EXISTS lab;

-- 1. Müşteriler tablosu (3 sütun)
CREATE TABLE IF NOT EXISTS lab.customers (
    customer_id INTEGER PRIMARY KEY,
    customer_name TEXT NOT NULL,
    city TEXT NOT NULL
);

-- 2. Ürünler tablosu (3 sütun)
CREATE TABLE IF NOT EXISTS lab.products (
    product_id INTEGER PRIMARY KEY,
    product_name TEXT NOT NULL,
    unit_cost NUMERIC(12, 2) NOT NULL CHECK (unit_cost >= 0)
);

-- 3. Siparişler tablosu (4 sütun)
CREATE TABLE IF NOT EXISTS lab.orders (
    order_id INTEGER PRIMARY KEY,
    customer_id INTEGER NOT NULL REFERENCES lab.customers(customer_id),
    order_date DATE NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('completed', 'cancelled', 'returned'))
);

-- 4. Sipariş Kalemleri tablosu (5 sütun)
CREATE TABLE IF NOT EXISTS lab.order_items (
    item_id INTEGER PRIMARY KEY,
    order_id INTEGER NOT NULL REFERENCES lab.orders(order_id),
    product_id INTEGER NOT NULL REFERENCES lab.products(product_id),
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    net_amount NUMERIC(12, 2) NOT NULL CHECK (net_amount >= 0)
);

-- Performans için indeksler
CREATE INDEX IF NOT EXISTS idx_orders_customer_id ON lab.orders(customer_id);
CREATE INDEX IF NOT EXISTS idx_orders_order_date ON lab.orders(order_date);
CREATE INDEX IF NOT EXISTS idx_orders_status ON lab.orders(status);
CREATE INDEX IF NOT EXISTS idx_order_items_order_id ON lab.order_items(order_id);
CREATE INDEX IF NOT EXISTS idx_order_items_product_id ON lab.order_items(product_id);

-- Başlangıç örnek verileri (8 müşteri, 8 ürün, 16 sipariş, 24 sipariş kalemi)
INSERT INTO lab.customers (customer_id, customer_name, city) VALUES
    (1, 'Müşteri 01', 'Trabzon'),
    (2, 'Müşteri 02', 'Gaziantep'),
    (3, 'Müşteri 03', 'İstanbul'),
    (4, 'Müşteri 04', 'Ankara'),
    (5, 'Müşteri 05', 'İzmir'),
    (6, 'Müşteri 06', 'Bursa'),
    (7, 'Müşteri 07', 'Samsun'),
    (8, 'Müşteri 08', 'Erzurum')
ON CONFLICT (customer_id) DO NOTHING;

INSERT INTO lab.products (product_id, product_name, unit_cost) VALUES
    (1, 'Laptop', 120.00),
    (2, 'Monitör', 180.00),
    (3, 'Klavye', 240.00),
    (4, 'Fare', 300.00),
    (5, 'Kulaklık', 360.00),
    (6, 'Tablet', 420.00),
    (7, 'Yazıcı', 480.00),
    (8, 'Disk', 540.00)
ON CONFLICT (product_id) DO NOTHING;

INSERT INTO lab.orders (order_id, customer_id, order_date, status) VALUES
    (101, 1, '2026-04-02', 'completed'),
    (102, 2, '2026-04-05', 'completed'),
    (103, 3, '2026-04-08', 'completed'),
    (104, 4, '2026-04-10', 'completed'),
    (105, 1, '2026-04-12', 'cancelled'),
    (106, 5, '2026-05-03', 'completed'),
    (107, 6, '2026-05-07', 'completed'),
    (108, 7, '2026-05-11', 'returned'),
    (109, 8, '2026-06-04', 'completed'),
    (110, 3, '2026-06-14', 'completed'),
    (111, 4, '2026-11-02', 'completed'),
    (112, 2, '2026-11-05', 'completed'),
    (113, 1, '2026-11-08', 'completed'),
    (114, 7, '2026-11-10', 'completed'),
    (115, 8, '2026-11-12', 'completed'),
    (116, 5, '2026-11-15', 'cancelled')
ON CONFLICT (order_id) DO NOTHING;

INSERT INTO lab.order_items (item_id, order_id, product_id, quantity, net_amount) VALUES
    (1001, 101, 1, 2, 400.00),
    (1002, 101, 2, 1, 300.00),
    (1003, 102, 3, 3, 1200.00),
    (1004, 103, 4, 2, 1000.00),
    (1005, 104, 5, 4, 2400.00),
    (1006, 104, 6, 2, 1400.00),
    (1007, 105, 7, 5, 4000.00),
    (1008, 106, 8, 2, 1800.00),
    (1009, 107, 1, 3, 600.00),
    (1010, 108, 2, 2, 600.00),
    (1011, 109, 3, 4, 1600.00),
    (1012, 110, 7, 3, 2400.00),
    (1013, 111, 8, 5, 4500.00),
    (1014, 111, 6, 2, 1400.00),
    (1015, 112, 5, 3, 1800.00),
    (1016, 113, 4, 4, 2000.00),
    (1017, 114, 7, 3, 2400.00),
    (1018, 115, 8, 2, 1800.00),
    (1019, 116, 1, 6, 1200.00),
    (1020, 110, 2, 2, 600.00)
ON CONFLICT (item_id) DO NOTHING;

-- Salt okunur uygulama kullanıcısı (parolayı kurulum sonrası ALTER ROLE ile ortamdan atayın)
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'sqldene_reader') THEN
        CREATE ROLE sqldene_reader WITH LOGIN;
    END IF;
END
$$;

GRANT CONNECT ON DATABASE sqldene TO sqldene_reader;
GRANT USAGE ON SCHEMA lab TO sqldene_reader;
GRANT SELECT ON ALL TABLES IN SCHEMA lab TO sqldene_reader;
ALTER DEFAULT PRIVILEGES IN SCHEMA lab GRANT SELECT ON TABLES TO sqldene_reader;
