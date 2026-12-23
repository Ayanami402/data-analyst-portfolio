# 电商销售与广告实验分析

两项基于公开数据的分析，分别回答备货和广告预算问题。每项都提供分析报告、从原始数据开始的完整代码以及可直接离线复算的汇总表。

| 分析主题 | 业务问题 | 报告 | 实现与核查 |
|---|---|---|---|
| Olist 电商 | 11 月成交额增长来自订单量还是客单价？ | [销售增长分析](olist/report.pdf) | [SQL 对账](code/olist.sql) · [Python 分解](code/olist.py) · [完整分析](olist/analysis.py) |
| Criteo 广告 | 样本转化率显著更高，是否值得追加预算？ | [投放效果分析](criteo/report.pdf) | [Pandas 分批处理](code/criteo_batches.py) · [统计检验](code/criteo.py) · [完整分析](criteo/analysis.py) |

## 快速复算

在仓库根目录执行下列命令。默认仅读取汇总表，使用 Python 3.10 或以上版本的标准库。详细字段与原始压缩包核对方法见[复算说明](code/README.md)。

```bash
python code/olist.py
python code/criteo.py
python code/criteo_batches.py
```

## Olist · 先核对金额，再判断备货优先级

按下单时间选取 2017 年 1 月至 2018 年 7 月的已送达订单，包含首尾两月，共 **19 个月、89,860 笔订单**。商品金额不含运费，未扣退款。评价表中有 521 笔订单对应多条评价，直接左连接会多计 58,137.67 巴西雷亚尔。先汇总订单，再按答复时间选取每单最后一条评价，保留 622 笔无评价订单。逐月核对商品明细和订单事实表，19 个月均无差额。

| 2017 年 | 订单量 | 客单价（雷亚尔） | 商品成交额（雷亚尔） |
|---|---:|---:|---:|
| 10 月 | 4,478 | 144.76 | 648,247.65 |
| 11 月 | 7,289 | 135.51 | 987,765.37 |

11 月净增 **339,517.72 雷亚尔**。按两种替换顺序取平均，订单量增加贡献 393,929.73，客单价下降抵消 54,412.01。两月分别去掉成交额最高的三天后，日均成交额仍增长 35.2%。缺少活动排期和对照组，无法识别促销带来的增量。

床品餐浴、健康美容、家具装饰贡献全站净增额的 32.9%。建议先核对这三类商品的日销量、断货天数和到货周期，再区分短期补货和常规库存需求。

[逐月对账表](code/olist_monthly.csv) · [品类金额](code/olist_categories.csv) · [日成交额](code/olist_daily.csv) · [建表与查询](olist/analysis.sql) · [订单级核查](olist/audit.sql) · [数据字典](olist/dictionary.md)

## Criteo · 区分样本差异与投放增量

将 **13,979,592 条记录**分 56 批处理，按投放资格分组，保留未曝光的用户。资格组转化率为 0.3089%，对照组为 0.1938%。样本差为 **0.1152 个百分点**，双侧两比例检验 z = 28.52，p < 0.001。按记录独立近似，95% 置信区间为 0.1085 至 0.1219 个百分点，未覆盖抽样偏差及批次相关性。

公开数据合并了多轮实验并经过非均匀抽样。以组内转化者相对未转化者的入样概率比衡量抽样偏好。若资格组的抽样偏好达到对照组的 **1.596 倍**，反推的转化率差归零。实际入样概率未知，无法据此确定原始实验增量。

建议取得完整分流日志，分批次复算。若每人至多转化一次，单次贡献毛利固定，可在增量转化率的置信下限乘以单次贡献毛利高于人均增量成本时考虑加投。当前缺少成本和毛利，无法估计实际回报率。

[分批日志](code/criteo_batches.csv) · [联合频数](code/criteo_joint.csv) · [数据字典](criteo/dictionary.md)

## 从原始数据运行

测试环境为 Python 3.13.5，SQLite 3.39 以上，中文绘图可使用微软雅黑或 Noto Sans CJK SC。脚本首次运行会尝试从发布方下载并检查文件摘要。如下载需要登录，可从下方数据页取得对应版本，分别放到 `olist/raw/olist.zip` 与 `criteo/criteo.csv.gz`。各项目在本目录生成 clean 和 output，原始文件与明细均不纳入版本控制。

```bash
python -m pip install -r requirements.txt
python olist/analysis.py
python criteo/analysis.py
```

## 数据来源与使用范围

- [Olist · Brazilian E-Commerce Public Dataset v2](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce)。筛选已送达订单，按订单汇总价格，关联评价，形成月度、品类和日期汇总。
- [Diemert、Betlei、Renaudin、Amini · Criteo Uplift v2.1](https://huggingface.co/datasets/criteo/criteo-uplift)。校验分组字段，汇总频数，估计比例差并进行抽样敏感性分析。

以上数据及衍生汇总遵循 [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/)。本仓库用于非商业学习与作品展示，业务建议尚未在企业实施。
