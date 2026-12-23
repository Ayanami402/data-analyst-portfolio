-- Olist v2 | SQLite 3.25+。字段定义和许可见 README.md。
-- cents 为商品单价的整数分。按下单月统计，不含运费，不扣退款。
WITH scope AS (
    SELECT order_id, substr(order_purchase_timestamp, 1, 7) AS month
    FROM orders
    WHERE order_status = 'delivered'
      AND order_purchase_timestamp >= '2017-01-01'
      AND order_purchase_timestamp < '2018-08-01'
), baseline AS (
    SELECT month, SUM(i.cents) AS raw_cents
    FROM scope JOIN items AS i USING(order_id)
    GROUP BY month
), basket AS (
    SELECT order_id, SUM(cents) AS cents FROM items GROUP BY order_id
), ranked AS (
    SELECT order_id, review_id,
           ROW_NUMBER() OVER (
               PARTITION BY order_id
               ORDER BY review_answer_timestamp DESC, review_id DESC
           ) AS rn,
           COUNT(*) OVER (PARTITION BY order_id) AS n_reviews
    FROM reviews
), ledger AS (
    SELECT month, COUNT(*) AS orders, SUM(b.cents) AS fact_cents,
           SUM(r.review_id IS NULL) AS no_review,
           SUM(CASE WHEN r.n_reviews > 1 THEN 1 ELSE 0 END) AS multi_review,
           SUM(b.cents * (COALESCE(r.n_reviews, 1) - 1)) AS excess_cents
    FROM scope JOIN basket AS b USING(order_id)
    LEFT JOIN ranked AS r ON scope.order_id = r.order_id AND r.rn = 1
    GROUP BY month
)
SELECT month, orders, raw_cents, fact_cents, no_review, multi_review, excess_cents
FROM ledger JOIN baseline USING(month)
ORDER BY month;
