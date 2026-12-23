"""Olist | 复算月度差额与增长贡献。数据来源及口径见 README.md。"""
import argparse
import csv
import io
import zipfile
from decimal import Decimal
import sqlite3
from fractions import Fraction
from pathlib import Path

BASE = Path(__file__).parent


def reports(db):
    monthly = list(db.execute((BASE / 'olist.sql').read_text(encoding='utf8')))
    period = """
        WITH sales AS (
            SELECT substr(order_purchase_timestamp, 1, 10) AS day,
                   product_id, cents
            FROM orders JOIN items USING (order_id)
            WHERE order_status = 'delivered'
              AND order_purchase_timestamp >= '2017-10-01'
              AND order_purchase_timestamp < '2017-12-01'
        )
    """
    categories = list(db.execute(period + """
        SELECT COALESCE(NULLIF(product_category_name, ''), 'unknown') AS category,
               SUM(CASE WHEN day < '2017-11-01' THEN cents ELSE 0 END),
               SUM(CASE WHEN day >= '2017-11-01' THEN cents ELSE 0 END)
        FROM sales LEFT JOIN products USING (product_id)
        GROUP BY category ORDER BY category
    """))
    daily = list(db.execute(period + """
        SELECT day, SUM(cents) FROM sales GROUP BY day ORDER BY day
    """))
    return monthly, categories, daily


def read_raw(path):
    # 只在内存中保留核对所需字段，禁止把个人信息和自由文本写入输出。
    tables = [
        ('orders', 'orders', ['order_id', 'order_status', 'order_purchase_timestamp']),
        ('items', 'order_items', ['order_id', 'product_id', 'price']),
        ('products', 'products', ['product_id', 'product_category_name']),
        ('reviews', 'order_reviews', ['order_id', 'review_id', 'review_answer_timestamp']),
    ]

    def select_fields(reader, columns):
        for row in reader:
            if 'price' in columns:
                amount = Decimal(row['price']) * 100
                if int(amount) != amount:
                    raise ValueError('价格小数位数不符合预期')
                row['price'] = int(amount)
            yield tuple(row[key] for key in columns)

    with zipfile.ZipFile(path) as archive, sqlite3.connect(':memory:') as db:
        for table, source, columns in tables:
            names = ','.join('cents INTEGER' if k == 'price' else k for k in columns)
            db.execute(f'CREATE TABLE {table} ({names})')
            placeholders = ','.join('?' for _ in columns)
            with archive.open(f'olist_{source}_dataset.csv') as stream:
                reader = csv.DictReader(io.TextIOWrapper(stream, encoding='utf-8-sig'))
                db.executemany(f'INSERT INTO {table} VALUES ({placeholders})',
                               select_fields(reader, columns))
        return reports(db)


def read_database(path):
    with sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True) as db:
        return reports(db)


def check(rows, categories, daily):
    expected = [f'2017-{m:02}' for m in range(1, 13)]
    expected.extend(f'2018-{m:02}' for m in range(1, 8))
    if [r[0] for r in rows] != expected:
        raise ValueError('月份缺失、重复、顺序或起止时间不符合 2017-01 至 2018-07 的观察窗口')
    print(f'按下单月核对 {expected[0]} 至 {expected[-1]}，共 {len(expected)} 个月')
    if any(raw != final for _, _, raw, final, *_ in rows):
        raise ValueError('明细与订单汇总存在差额')
    total = lambda col: sum(row[col] for row in rows)
    print(f'{total(1):,} 笔订单，GMV {total(3)/100:,.2f} 雷亚尔，{len(rows)} 个月对账相符')
    print(f'{total(4)} 笔无评价，{total(5)} 笔多评价，直接左连全部评价会多算 {total(6)/100:,.2f} 雷亚尔')

    # 两种替换次序取平均，交互项各承担一半。按分计算，输出时转为雷亚尔。
    months = {row[0]: (row[1], row[3]) for row in rows}
    n0, v0 = months['2017-10']
    n1, v1 = months['2017-11']
    a0, a1 = Fraction(v0, n0), Fraction(v1, n1)
    volume = (n1-n0) * (a0+a1) / 2
    ticket = (a1-a0) * (n0+n1) / 2
    if volume + ticket != v1 - v0:
        raise ArithmeticError('增长贡献未闭合')
    print(f'10 月 {v0/100:,.2f}，11 月 {v1/100:,.2f}，环比 {v1/v0-1:+.1%}')
    print(f'订单量贡献 {float(volume/100):+,.2f}，客单价贡献 {float(ticket/100):+,.2f}')
    print(f'净增 {(v1-v0)/100:,.2f} 雷亚尔')

    # 各品类增量之和等于全站净增额，分母保留下降品类的影响。
    if len({r[0] for r in categories}) != len(categories):
        raise ValueError('品类重复')
    if (sum(r[1] for r in categories), sum(r[2] for r in categories)) != (v0, v1):
        raise ValueError('品类表与月表不符')
    gains = [(name, nov-october) for name, october, nov in categories]
    top = sorted(gains, key=lambda r: (-r[1], r[0]))[:3]
    labels = {'cama_mesa_banho': '床品餐浴', 'beleza_saude': '健康美容',
              'moveis_decoracao': '家具装饰'}
    for name, delta in top:
        print(f'{labels.get(name, name)} {delta/100:+,.2f} 雷亚尔，占净增额 {delta/(v1-v0):.2%}')
    subtotal = sum(delta for _, delta in top)
    print(f'前三品类合计 {subtotal/100:+,.2f} 雷亚尔，占净增额 {subtotal/(v1-v0):.1%}')

    # 两个月分别按日 GMV 降序、日期升序剔除前三日。
    means = []
    for month, days, value in [('2017-10', 31, v0), ('2017-11', 30, v1)]:
        block = [(day, cents) for day, cents in daily if day[:7] == month]
        if [row[0] for row in block] != [f'{month}-{d:02}' for d in range(1, days+1)]:
            raise ValueError('日表日期不完整或顺序错误')
        if sum(row[1] for row in block) != value:
            raise ValueError('日表与月表不符')
        ordered = sorted(block, key=lambda row: (-row[1], row[0]))
        mean = Fraction(sum(row[1] for row in ordered[3:]), days-3)
        means.append(mean)
        peaks = '、'.join(row[0] for row in ordered[:3])
        print(f'剔除 {peaks}，剩余 {days-3} 天日均 {float(mean/100):,.2f} 雷亚尔')
    print(f'去峰日均 GMV 环比 {float(means[1]/means[0]-1):+.1%}')


def load(name):
    with (BASE / f'olist_{name}.csv').open(encoding='utf8') as f:
        rows = csv.reader(f)
        next(rows)
        return [(key, *map(int, cols)) for key, *cols in rows]


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--db', type=Path, help='可选，从 SQLite 原表复核三份汇总表')
    parser.add_argument('--raw', type=Path, help='可选，直接从 Olist v2 ZIP 导入并核对')
    args = parser.parse_args()
    tables = (load('monthly'), load('categories'), load('daily'))
    if args.db and read_database(args.db) != tables:
        raise ValueError('数据库与附件汇总表不一致')
    if args.raw and read_raw(args.raw) != tables:
        raise ValueError('原始 ZIP 与附件汇总表不一致')
    check(*tables)
