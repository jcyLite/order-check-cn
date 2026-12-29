"""Compare two UTF-8 order exports locally. No network or external packages."""
import argparse
import csv
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path


def cents(raw):
    if not re.fullmatch(r"-?[0-9]{1,14}(?:\.[0-9]{1,2})?", raw):
        raise ValueError("金额应为普通十进制数，最多两位小数")
    whole, _, fraction = raw.lstrip("-").partition(".")
    value = int(whole) * 100 + int(fraction.ljust(2, "0"))
    return -value if raw.startswith("-") else value


def money(value):
    return f"{'-' if value < 0 else ''}{abs(value)//100}.{abs(value)%100:02d}"


def read_orders(path):
    orders = defaultdict(list)
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = csv.reader(stream, strict=True)
        header = next(rows, [])
        if len(header) != len(set(header)) or not {"order_id", "amount"} <= set(header):
            raise ValueError(f"{path} 需要唯一的 order_id 和 amount 列名")
        for row in rows:
            try:
                if len(row) != len(header):
                    raise ValueError("列数与表头不一致")
                key = row[header.index("order_id")].strip()
                if not key or any(ord(c) < 32 for c in key):
                    raise ValueError("订单号为空或含控制字符")
                orders[key].append(cents(row[header.index("amount")].strip()))
            except ValueError as exc:
                raise ValueError(f"{path} 第 {rows.line_num} 行：{exc}") from exc
    return orders


def compare(left, right):
    for key in sorted(left.keys() | right.keys()):
        a, b = left.get(key, []), right.get(key, [])
        delta = ""
        if max(len(a), len(b)) > 1:
            status = "重复待核"
        elif not a:
            status = "仅右表"
        elif not b:
            status = "仅左表"
        else:
            status = "相符" if a == b else "金额不符"
            delta = money(a[0] - b[0])
        # Prefix every identifier so spreadsheet imports cannot treat it as a formula.
        yield ("ID:" + key, status, len(a), len(b), money(sum(a)) if a else "",
               money(sum(b)) if b else "", delta)


def run(left, right, output):
    a, b = read_orders(left), read_orders(right)
    counts = Counter()
    with output.open("x", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["订单号", "状态", "左行数", "右行数", "左表原始合计", "右表原始合计", "左减右"])
        for row in compare(a, b):
            writer.writerow(row)
            counts[row[1]] += 1
    return counts


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("left", "right", "output"):
        parser.add_argument(arg, type=Path)
    args = parser.parse_args()
    try:
        summary = run(args.left, args.right, args.output)
    except (ValueError, csv.Error, OSError) as error:
        sys.exit(f"处理失败：{error}")
    print(f"{sum(summary.values())} 个订单号", dict(summary))
