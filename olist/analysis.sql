-- 先把商品和评价各自降到一单一行，避免多对多连接。
DROP VIEW IF EXISTS audit_orders;
DROP VIEW IF EXISTS scope_check;
CREATE INDEX IF NOT EXISTS rev_order_time ON reviews(order_id,review_answer_timestamp DESC,review_id DESC);
CREATE UNIQUE INDEX IF NOT EXISTS review_pair ON reviews(order_id,review_id);
CREATE UNIQUE INDEX IF NOT EXISTS item_pair ON items(order_id,order_item_id);
DROP TABLE IF EXISTS fact;
CREATE TABLE fact AS
WITH basket AS (
 SELECT order_id, SUM(cents) AS cents, COUNT(*) AS units FROM items GROUP BY order_id
), ranked AS (
 SELECT order_id, review_id, review_score, review_answer_timestamp,
 ROW_NUMBER() OVER (PARTITION BY order_id ORDER BY review_answer_timestamp DESC, review_id DESC) AS rn
 FROM reviews
)
SELECT o.order_id, c.customer_unique_id AS buyer, c.customer_state AS state,
 date(o.order_purchase_timestamp) AS purchased, b.cents, b.units, r.review_id AS selected_review,r.review_score AS score,
 date(r.review_answer_timestamp) AS answered,
 date(o.order_delivered_customer_date) AS delivered,
 CAST(julianday(date(o.order_delivered_customer_date))-julianday(date(o.order_purchase_timestamp)) AS INTEGER) AS transit,
 CAST(julianday(date(o.order_delivered_customer_date))-julianday(date(o.order_estimated_delivery_date)) AS INTEGER) AS delay
FROM orders o JOIN customers c USING(customer_id) JOIN basket b USING(order_id)
LEFT JOIN ranked r ON o.order_id=r.order_id AND r.rn=1
WHERE o.order_status='delivered' AND o.order_purchase_timestamp>='2017-01-01'
AND o.order_purchase_timestamp<'2018-08-01';
CREATE UNIQUE INDEX fact_id ON fact(order_id);
CREATE INDEX buyer_idx ON fact(buyer);
DROP VIEW IF EXISTS categories;
CREATE VIEW categories AS
SELECT COALESCE(p.product_category_name,'unknown') AS category, COUNT(DISTINCT i.order_id) AS orders,
 SUM(i.cents)/100.0 AS gmv
FROM items i JOIN fact f USING(order_id) JOIN products p USING(product_id)
GROUP BY 1 ORDER BY gmv DESC;
DROP VIEW IF EXISTS rfm;
CREATE VIEW rfm AS
SELECT buyer, CAST(julianday('2018-08-01')-julianday(MAX(purchased)) AS INTEGER) AS recency,
 COUNT(*) AS frequency, SUM(cents)/100.0 AS monetary
FROM fact GROUP BY buyer;
