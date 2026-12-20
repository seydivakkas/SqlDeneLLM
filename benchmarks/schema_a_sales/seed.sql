-- Benchmark Schema A Seed (küçük deterministik doğrulama verisi)
TRUNCATE lab.order_items, lab.orders, lab.products, lab.customers RESTART IDENTITY CASCADE;

INSERT INTO lab.customers (customer_id, customer_name, city) VALUES
    (1, 'Müşteri 01', 'Trabzon'),
    (2, 'Müşteri 02', 'Gaziantep'),
    (3, 'Müşteri 03', 'İstanbul'),
    (4, 'Müşteri 04', 'Ankara');

INSERT INTO lab.products (product_id, product_name, unit_cost) VALUES
    (1, 'Laptop', 120.00),
    (2, 'Monitör', 180.00),
    (3, 'Klavye', 240.00);

INSERT INTO lab.orders (order_id, customer_id, order_date, status) VALUES
    (1, 1, '2026-04-05', 'completed'),
    (2, 2, '2026-04-12', 'completed'),
    (3, 3, '2026-05-03', 'cancelled'),
    (4, 3, '2026-05-15', 'completed'),
    (5, 4, '2026-06-08', 'returned');

INSERT INTO lab.order_items (item_id, order_id, product_id, quantity, net_amount) VALUES
    (1, 1, 1, 2, 400.00),
    (2, 2, 2, 3, 900.00),
    (3, 3, 1, 1, 200.00),
    (4, 4, 3, 4, 1600.00),
    (5, 5, 2, 1, 300.00);
