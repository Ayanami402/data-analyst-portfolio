# 字段与口径

压缩包共九表。本分析只读取下列五表，未使用支付、卖家、地理坐标和品类翻译表。保留源文件英文拼写。各列数据类型、唯一数、缺失量及整表重复数见 output/profile.csv。

|SQLite 表与粒度|关键字段|其他字段|
|---|---|---|
|orders 每单|order_id 订单主键，customer_id 订单客户键，order_status 最终状态|order_purchase_timestamp 下单，order_approved_at 批准，order_delivered_carrier_date 承运交接，order_delivered_customer_date 签收，order_estimated_delivery_date 承诺送达|
|customers 每个订单客户|customer_id 主键，customer_unique_id 跨单买家标识|customer_zip_code_prefix 邮编前缀，customer_city 城市，customer_state 州代码|
|items 每件|order_id 与 order_item_id 联合键，product_id 商品，seller_id 卖家|price 商品价，freight_value 运费，均为巴西雷亚尔。shipping_limit_date 发货期限，cents 为商品金额分值|
|products 每商品|product_id，product_category_name 葡语品类|product_name_lenght 和 product_description_lenght 为名称、描述长度，product_photos_qty 图片数，product_weight_g 重量，product_length_cm、product_height_cm、product_width_cm 为尺寸|
|reviews 每条反馈|review_id 评价标识可重复，order_id，review_score 1–5 星|review_creation_date 创建时间，review_answer_timestamp 回答时间，review_comment_title 标题，review_comment_message 正文|

fact / order_fact.csv 一单一行。buyer 和 state 对应跨单买家与州。purchased、delivered、answered 为按原始时间截取的日期。cents 为订单商品总价分值，units 为件数，score 取最后评价，回答时间并列按评价标识倒序取首行。transit 为签收日减购买日，delay 为签收日减承诺日，均用自然日。金额汇总保留未评价订单。

buyers.csv 一人一行。recency 为 2018-08-01 距最后下单日的天数，frequency 是窗口内订单数，monetary 是累计雷亚尔。segment 先按是否至少两单分，再按最近 90 天内是否下单分，近期只买一次者按全体金额上四分位细分。沉默仅表示距最后下单超过 90 天。

## 第三轮新增字段

- fact.selected_review 为该订单最新作答的评价编号。缺评价为 NULL。scope_check 独立汇总原始商品金额。audit_orders.failed 标记订单缺失、无商品、金额、日期或评价不一致。
- reconciliation 的金额为分，diff 为订单表减商品明细。bridge 的金额为雷亚尔，volume 和 ticket 为两项变动贡献，vol_pp 和 ticket_pp 单位为百分点，growth 是小数比例。
- trim 中两个月按日额降序分别剔除 trim_oct 和 trim_nov 天。category_bridge 中 share 为品类净增额占全站净增额比例，可能为负。
