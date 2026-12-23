"""Criteo Uplift v2.1 | 以投放资格为分组单位。数据及改动说明见 README.md。"""
import argparse
import csv
import gzip
import math
from collections import Counter
from pathlib import Path
from statistics import NormalDist


def read_counts(source):
    """四个二元标记共 16 种组合。逐行累加，内存不随样本数增长。"""
    counts = Counter()
    with gzip.open(source, 'rb') as f:
        if not next(f).strip().endswith(b'treatment,conversion,visit,exposure'):
            raise ValueError('请检查数据版本与字段顺序')
        for line in f:
            counts[tuple(line.rstrip().rsplit(b',', 4)[1:])] += 1
    return {tuple(map(int, key)): n for key, n in counts.items()}


def estimate(counts):
    n, x, seen = [0, 0], [0, 0], [0, 0]
    for (group, converted, visit, exposure), freq in counts.items():
        if any(v not in (0, 1) for v in (group, converted, visit, exposure)) or freq < 1:
            raise ValueError('无效的二元标记或频数')
        n[group] += freq
        x[group] += converted * freq
        seen[group] += exposure * freq
    if seen[0]:
        raise ValueError('需核查对照组曝光记录')
    # ITT 口径保留未曝光者。零假设下合并方差，Wald 区间分别估计两组方差。
    a, b = (x[i] / n[i] for i in (0, 1))
    diff = b - a
    pooled = sum(x) / sum(n)
    z = diff / math.sqrt(pooled * (1-pooled) * (1/n[0] + 1/n[1]))
    p = math.erfc(abs(z) / math.sqrt(2))
    se = math.sqrt(a*(1-a)/n[0] + b*(1-b)/n[1])
    h = NormalDist().inv_cdf(0.975) * se
    print(f'公开样本 {sum(n):,} 行，资格组曝光率 {seen[1]/n[1]:.2%}')
    print(f'资格组 {x[1]:,}/{n[1]:,} = {b:.4%}，对照组 {x[0]:,}/{n[0]:,} = {a:.4%}')
    print(f'转化率差 {100*diff:.4f} 个百分点，每万人差 {10000*diff:.2f} 人')
    print(f'95% 区间 [{100*(diff-h):.4f}, {100*(diff+h):.4f}] 个百分点')
    print(f'双侧检验 z = {z:.2f}, p = {p:.3g}（独立记录近似）')

    # s 为转化者相对未转化者的入样概率比。样本赔率 = 抽样前赔率 × s。
    threshold = (b/(1-b)) / (a/(1-a))
    print(f'反推边际差归零所需的 s1/s0 = {threshold:.3f}，实际抽样机制未知')
    for s0, s1 in [(1, 1), (2, 2), (1, threshold), (1, 2)]:
        implied = b/(b+s1*(1-b)) - a/(a+s0*(1-a))
        if abs(implied) < 1e-15:
            implied = 0.0
        print(f'假设 s0={s0:.3f}, s1={s1:.3f}，反推差值 {10000*implied:.2f} 人/万人')
    print('建议在完整实验中核实以下条件，增量转化率的区间下限 × 单次贡献毛利 > 人均增量成本。')
    print('缺少原始分流、毛利和投放成本，不能据此宣布盈利。')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--raw', type=Path, help='可选，重读 v2.1 的原始 .csv.gz')
    args = parser.parse_args()
    with Path(__file__).with_name('criteo_joint.csv').open(encoding='utf-8-sig') as f:
        counts = {tuple(map(int, row[:4])): int(row[4]) for row in list(csv.reader(f))[1:]}
    if args.raw and read_counts(args.raw) != counts:
        raise ValueError('原始文件与附件联合频数不一致')
    estimate(counts)
