-- 独立路径只读取订单与商品行，保留所有符合状态和日期的订单（含可能缺商品者）
DROP VIEW IF EXISTS scope_check;
CREATE VIEW scope_check AS
SELECT o.order_id,date(o.order_purchase_timestamp) AS day,COUNT(i.order_item_id) AS n_items,
       SUM(i.cents) AS baseline
FROM orders o LEFT JOIN items i USING(order_id)
WHERE o.order_status='delivered' AND o.order_purchase_timestamp>='2017-01-01'
  AND o.order_purchase_timestamp<'2018-08-01'
GROUP BY o.order_id;
DROP VIEW IF EXISTS audit_orders;
CREATE VIEW audit_orders AS
WITH counts AS (
 SELECT order_id,COUNT(*) AS n_reviews FROM reviews GROUP BY order_id
), expected AS (
 SELECT order_id,review_id,review_score FROM reviews r
 WHERE NOT EXISTS (
   SELECT 1 FROM reviews z WHERE z.order_id=r.order_id AND
    (z.review_answer_timestamp,z.review_id)>(r.review_answer_timestamp,r.review_id))
)
SELECT coalesce(s.order_id,f.order_id) AS order_id,substr(s.day,1,7) AS month,
  s.baseline,f.cents,s.n_items,coalesce(c.n_reviews,0) AS n_reviews,
  (s.order_id IS NULL OR f.order_id IS NULL OR s.n_items=0 OR s.baseline IS NOT f.cents
   OR s.day IS NOT f.purchased OR f.selected_review IS NOT e.review_id OR f.score IS NOT e.review_score) AS failed
FROM scope_check s FULL OUTER JOIN fact f USING(order_id)
LEFT JOIN counts c ON c.order_id=s.order_id
LEFT JOIN expected e ON e.order_id=s.order_id;
