# 作品集计算附件

两项公开数据分析的核心 SQL、统计脚本与汇总数据。只需 Python 3.10 或更高版本，使用标准库，可直接离线运行。文件保留原名并放在同一目录。在该目录执行下列命令。

```sh
python olist.py
python criteo.py
python criteo_batches.py
```

## 1　Olist 电商分析

[olist.sql](olist.sql) 按下单月选取 2017 年 1 月至 2018 年 7 月最终已送达订单。商品价换算为整数分，单独按订单加总。按回答时间和评价编号倒序取每单最新评价，左连接保留无评价订单。对照基准直接汇总商品明细。GMV 不含运费，未扣退款。

[月度表](olist_monthly.csv) 共 19 行。raw_cents 和 fact_cents 分别为明细与关联后成交额。no_review 与 multi_review 是无评价与多评价订单数。excess_cents 是直接左连接全部评价预计多计的分值，等于每单金额乘以额外评价数的合计。

[olist.py](olist.py) 对账并拆分增长。2017 年 11 月商品成交额比 10 月增加 339,517.72 雷亚尔。用订单量变化乘以两月平均客单价，客单价变化乘以两月平均订单量，两项贡献为 +393,929.73 和 −54,412.01 雷亚尔。该分解无法识别促销的因果效应。

[品类表](olist_categories.csv) 按商品明细归类，缺失品类记作 unknown。68 个品类的月度金额与月表一致。将各品类 11 月与 10 月的差额按降序排列，用全站净增额作分母，保留负增长品类。前三品类合计贡献用未舍入金额计算。

| 品类 | 净增额（雷亚尔） | 占全站净增额 |
| --- | ---: | ---: |
| 床品餐浴 | 41,949.93 | 12.36% |
| 健康美容 | 37,575.41 | 11.07% |
| 家具装饰 | 32,081.53 | 9.45% |
| 前三合计 | 111,606.87 | 32.9% |

[日表](olist_daily.csv) 覆盖两个月共 61 天。每月分别去掉 GMV 最高的三天，同额时优先剔除较早日期。10 月剩余 28 天，日均 19,999.84 雷亚尔。11 月剩余 27 天，日均 27,045.39 雷亚尔，环比增长 35.2%。这项敏感性检查只衡量极端日期对结果的影响，无法排除季节性、星期构成和促销等因素。

## 2　Criteo 广告实验

[criteo.py](criteo.py) 按[联合频数表](criteo_joint.csv)中的 n 加权。四列分别为投放资格、转化、访问、曝光。按资格分组并保留未曝光者。双侧两比例检验使用合并方差，95% 区间使用各组方差。公开样本差异为 0.1152 个百分点，区间为 0.1085 至 0.1219 个百分点，按独立记录近似，未计批次相关性与抽样偏差。

组内转化者相对未转化者的入样概率比记为 s。样本赔率等于原赔率乘 s。资格组与对照组 s 值之比达到样本赔率比约 1.596 时，反推边际差为零。实际抽样概率未知。若每人最多转化一次且单次毛利固定，应取得完整分流记录后判断转化率增量区间下限乘单次毛利，能否覆盖人均增量广告成本。

[分批核查](criteo_batches.py) 默认读取[原分析日志的行数列](criteo_batches.csv)，核对批次、各批行数、累计行数与联合频数合计。Pandas 每批最多读取 250,000 行，共 56 批，最后一批 229,592 行。单独核对日志只能确认内部一致性。

## 可选的原始数据核查

自行从发布页下载原数据，替换命令中的文件名。Olist 使用内存 SQLite 临时导入订单、订单明细、商品和评价四张表的必要字段，逐行核对月度、品类、日度三份汇总。Criteo 流式重算四列的联合频数。脚本会将结果与附件核对。附件不含用户或订单明细。

```sh
python olist.py --raw olist.zip
python criteo.py --raw criteo-research-uplift-v2.1.csv.gz
```

如需复核原分析的 Pandas 分块和 NumPy 计数步骤，另可使用下列命令。此可选步骤需要 pandas 与 numpy，本次核对环境为 Python 3.13.5、pandas 3.1.2 和 numpy 2.5.5。它检查所有字段、累计行数和四个标记的联合频数，不输出用户明细。

```sh
python criteo_batches.py --raw criteo-research-uplift-v2.1.csv.gz
```

- Olist，[Brazilian E-Commerce Public Dataset v2](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce)，筛选、关联、汇总与增长拆分。
- Diemert、Betlei、Renaudin、Amini，[Criteo Uplift v2.1](https://huggingface.co/datasets/criteo/criteo-uplift)，联合频数汇总、检验和抽样情景计算。

数据及其衍生汇总沿用 [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/) 许可。请保留来源、署名、变更说明与许可。
