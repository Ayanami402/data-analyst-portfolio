# Criteo Uplift v2.1 字段

发布方数据卡概述与版本表述存在不同样本量。本项目核对 v2.1 文件摘要与实际行数 13,979,592，采用磁盘文件的 16 列。发布方说明每行代表用户，实验批次、原始 ID、成本、毛利和完整分流计划均不可见。

|字段|定义与处理|
|---|---|
|f0 至 f11|匿名投影数值特征，仅作组间平衡诊断，不赋予业务含义|
|treatment|随机投放资格组为 1，排除投放的对照组为 0|
|exposure|实际曝光指示，发生在分配之后，不能当处理组|
|conversion|是否转化，主指标，1 为发生|
|visit|是否访问，辅助指标，1 为发生|
|n|对应组合或分组的记录数，非曝光人数|
|conversion_rate、visit_rate、exposure_rate|对应事件数除以全部分组人数|
|smd|资格组均值减对照组均值，再除以两组样本方差平均值的平方根|
|difference、lo、hi|比例差及其 95% 区间，乘 100 为百分点|
|relative、z、p、log10p|相对差，检验统计量，双侧尾概率及其十进对数。访问率的 p 浮点下溢，请看 log10p，不能声称概率为零|

clean/events.csv.gz 只保留 4 个二元字段。output/joint.csv 是它们的联合频数，合并同类组合时须按 n 加权。

## 第三轮新增字段

- chunks 记录每批输入行数、累计行数、输入表字节和自开始读取起的秒数。design 中 per10k 是资格组减对照组的每万人差值，wald_per10k 和 newcombe_per10k 为两种 95% 区间。
- selection 表中的 s0、s1 各为组内转化者相对未转化者的入样概率比，relative_selection 等于 s1 / s0。implied 为假设下的抽样前边际转化率，diff_per_10k 为换算后差值。break_even_margin_units_per_10k 为每万人盈亏平衡成本折合多少次等额转化毛利。差值为负时没有非负盈亏平衡成本，记为空。
- test 中双侧尾概率下溢时 p 为空，保留 log10p。
