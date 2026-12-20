-- Benchmark Schema A: Satış (lab) — Sızıntısız 23 Temiz Senaryo Şeması
CREATE SCHEMA IF NOT EXISTS lab;

CREATE TABLE IF NOT EXISTS lab.customers (
    customer_id INT PRIMARY KEY,
    customer_name TEXT NOT NULL,
    city TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS lab.products (
    product_id INT PRIMARY KEY,
    product_name TEXT NOT NULL,
    unit_cost NUMERIC(12, 2) NOT NULL
);

CREATE TABLE IF NOT EXISTS lab.orders (
    order_id INT PRIMARY KEY,
    customer_id INT NOT NULL REFERENCES lab.customers(customer_id),
    order_date DATE NOT NULL,
    status TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS lab.order_items (
    item_id INT PRIMARY KEY,
    order_id INT NOT NULL REFERENCES lab.orders(order_id),
    product_id INT NOT NULL REFERENCES lab.products(product_id),
    quantity INT NOT NULL,
    net_amount NUMERIC(12, 2) NOT NULL
);
