"""可选核查。沿用原分析的 Pandas 分块和 NumPy 统计步骤，不保存单条事件。"""
import argparse
from pathlib import Path
import csv
from itertools import product

BASE = Path(__file__).resolve().parent
COLUMNS = ['treatment', 'conversion', 'visit', 'exposure']
FEATURES = [f'f{i}' for i in range(12)]
LIMIT = 250_000


def check_log():
    with (BASE / 'criteo_batches.csv').open(encoding='utf-8-sig') as stream:
        log = [tuple(map(int, row)) for row in list(csv.reader(stream))[1:]]
    with (BASE / 'criteo_joint.csv').open(encoding='utf-8-sig') as stream:
        expected = {tuple(map(int, row[:4])): int(row[4]) for row in list(csv.reader(stream))[1:]}
    total = sum(expected.values())
    target = [(i + 1, min(LIMIT, total - start), min(total, start + LIMIT))
              for i, start in enumerate(range(0, total, LIMIT))]
    if log != target:
        raise ValueError('分块日志与联合频数不一致')
    print(f'日志核对通过，共 {len(log)} 批，每批最多 {LIMIT:,} 行，末批 {log[-1][1]:,} 行，合计 {total:,} 行')
    return log, expected


def recount(source, log, expected):
    import numpy as np
    import pandas as pd
    totals = np.zeros(16, dtype=np.int64)
    actual = []
    with pd.read_csv(source, chunksize=LIMIT, dtype='float64', on_bad_lines='error') as reader:
        for j, frame in enumerate(reader, 1):
            if list(frame.columns) != FEATURES + COLUMNS or not np.isfinite(frame.to_numpy()).all():
                raise ValueError(f'第 {j} 批字段或缺失异常')
            if not frame[COLUMNS].isin([0, 1]).all().all():
                raise ValueError(f'第 {j} 批存在非二元标记')
            flags = frame[COLUMNS].astype('int8')
            # 按四个二元值组成的二进制数计数，最多 16 种组合。
            code = flags.to_numpy() @ np.array([8, 4, 2, 1], dtype='int8')
            totals += np.bincount(code, minlength=16)
            actual.append((j, len(frame), int(totals.sum())))
    freq = {k: int(n) for k, n in zip(product([0, 1], repeat=4), totals) if n}
    if actual != log or freq != expected:
        raise ValueError('原始文件的分批记录或联合频数与汇总表有异')
    print('原始文件复算通过，每批行数、累计行数及四个标记的联合频数均相符。')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--raw', type=Path, help='可选，Criteo Uplift v2.1 的原始 CSV.GZ')
    args = parser.parse_args()
    log, expected = check_log()
    if args.raw:
        recount(args.raw, log, expected)
