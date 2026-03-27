-- ==========================================================================
-- Legacy SQL Queries — DBR 12.2 patterns
-- Contains ANSI violations, removed functions, deprecated syntax
-- ==========================================================================

-- ANSI violations: arithmetic overflow risk
SELECT
    order_id,
    quantity * price AS total,
    quantity + tax_amount AS taxed_quantity,
    (revenue - cost) / units AS margin_per_unit,
    CAST(large_decimal_col AS INT) AS truncated,
    CAST(string_col AS DOUBLE) AS parsed_double,
    CAST('not_a_number' AS INT) AS will_fail_ansi
FROM orders;

-- Removed function: input_file_name()
SELECT
    input_file_name() AS source_file,
    *
FROM raw_events;

-- Bang operator as NOT
SELECT * FROM customers WHERE email IS ! NULL;
SELECT * FROM orders WHERE status ! IN ('cancelled', 'refunded');
SELECT * FROM products WHERE price ! BETWEEN 0 AND 1000;

IF ! EXISTS (SELECT 1 FROM audit_log WHERE event_date = current_date())
    INSERT INTO audit_log VALUES (current_date(), 'daily_check');

-- element_at without try
SELECT
    element_at(tags, 1) AS first_tag,
    element_at(attributes, 'color') AS color,
    element_at(scores, -1) AS last_score
FROM products;

-- format_string with potential 0-based indexing
SELECT format_string('Order %s: %d items at $%.2f', order_id, quantity, price) FROM orders;

-- to_binary without try
SELECT to_binary(hex_column, 'hex') AS decoded FROM encoded_data;

-- CREATE TABLE without USING
CREATE TABLE IF NOT EXISTS staging_orders (
    order_id STRING,
    customer_id INT,
    amount DOUBLE,
    order_date DATE
);

CREATE TABLE reporting.daily_summary (
    summary_date DATE,
    total_revenue DECIMAL(18,2),
    order_count INT
);

-- Hive SerDe tables
CREATE TABLE legacy_csv_data (
    id STRING,
    name STRING,
    value DOUBLE
)
ROW FORMAT DELIMITED
FIELDS TERMINATED BY ','
STORED AS TEXTFILE
LOCATION '/mnt/legacy/csv_data/';

CREATE TABLE legacy_orc_data (
    id STRING,
    payload STRING
)
STORED AS ORC;

-- lz4raw codec
SET spark.sql.parquet.compression.codec = lz4raw;

-- MERGE with type mismatches (ANSI will catch)
MERGE INTO target t
USING source s
ON t.id = s.id
WHEN MATCHED THEN UPDATE SET
    t.amount = CAST(s.amount_string AS DECIMAL(10,2)),
    t.quantity = s.quantity + 1
WHEN NOT MATCHED THEN INSERT (id, amount, quantity)
VALUES (s.id, CAST(s.amount_string AS DECIMAL(10,2)), s.quantity * 2);

-- CONVERT TO DELTA
CONVERT TO DELTA parquet.`/mnt/legacy/parquet_table/`;

-- Delta table feature activation (irreversible protocol upgrade)
ALTER TABLE main.production.events SET TBLPROPERTIES (
    'delta.enableDeletionVectors' = 'true'
);
ALTER TABLE main.production.events SET TBLPROPERTIES (
    'delta.enableChangeDataFeed' = 'true'
);

-- encode/decode with potentially unsupported charset
SELECT encode(name, 'UTF-32BE') FROM customers;
SELECT decode(binary_col, 'Shift_JIS') FROM japanese_data;

-- CREATE VIEW with column types (removed in 15.4+)
CREATE OR REPLACE VIEW revenue_summary (
    region STRING,
    total_revenue DECIMAL(18,2) NOT NULL,
    order_count INT DEFAULT 0
) AS
SELECT region, SUM(revenue), COUNT(*)
FROM orders
GROUP BY region;

-- Recursive CTE with ANSI implications
WITH RECURSIVE org_hierarchy AS (
    SELECT emp_id, manager_id, name, 1 AS level
    FROM employees WHERE manager_id IS NULL
    UNION ALL
    SELECT e.emp_id, e.manager_id, e.name, h.level + 1
    FROM employees e
    JOIN org_hierarchy h ON e.manager_id = h.emp_id
)
SELECT * FROM org_hierarchy;

-- Subquery with ANSI arithmetic
SELECT
    customer_id,
    total_spend,
    CAST(total_spend / order_count AS INT) AS avg_order,
    total_spend - (discount_amount * tax_rate) AS net_revenue
FROM (
    SELECT customer_id,
           SUM(amount) AS total_spend,
           COUNT(*) AS order_count,
           SUM(discount) AS discount_amount,
           0.08 AS tax_rate
    FROM orders
    WHERE status ! IN ('void', 'test')
    GROUP BY customer_id
);

-- Legacy configs via SQL SET
SET spark.sql.legacy.parquet.int96RebaseModeInWrite = CORRECTED;
SET spark.sql.legacy.parquet.datetimeRebaseModeInRead = CORRECTED;
SET spark.sql.legacy.avro.datetimeRebaseModeInWrite = CORRECTED;
SET spark.sql.legacy.ctePrecedencePolicy = EXCEPTION;
