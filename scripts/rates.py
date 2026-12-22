#!/usr/bin/env python3
"""中文比例复算。无联网行为，参数中的百分数用 20 表示 20%。"""
import argparse
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP, localcontext

D = Decimal


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def display(num):
    return format(num.quantize(D("0.000001"), rounding=ROUND_HALF_UP), "f").rstrip("0").rstrip(".") or "0"


def compute(mode, values):
    with localcontext() as ctx:
        ctx.prec = 70
        parts = [D(v) for v in values]
        require(all(x.is_finite() and abs(x) < 10**20 and x.as_tuple().exponent >= -16 for x in parts),
                "只接受有限数值，最多 16 位小数")
        if mode == "change":
            a, b, c, d = parts
            require(all(x == int(x) for x in parts) and 0 <= a <= b and 0 <= c <= d and min(b, d) > 0,
                    "两组命中数须为非负整数且不超过各自的正整数分母")
            p, q = 100 * a / b, 100 * c / d
            relative = display(100 * (q / p - 1)) + "%" if p else "基期为零，无法计算"
            return f"前期 {display(p)}%，后期 {display(q)}%，变化 {display(q-p)} 个百分点，相对增幅 {relative}"
        if mode == "cpa":
            spend, conversion = parts
            require(spend >= -100 and conversion > -100, "花费不能为负，后期转化量须大于零")
            return "活动范围一致且基期花费和转化量为正时，单次转化成本变化 " + display(
                100 * ((100 + spend) / (100 + conversion) - 1)) + "%"
        n, rate = parts
        require(n == int(n) and n > 0 and 0 <= rate <= 100, "样本数须为正整数，比例须在 0–100 之间")
        k = int(n * rate / 100)
        unit = D(1).scaleb(min(0, rate.as_tuple().exponent))
        hits = {i: (100 * D(i) / n).quantize(unit, rounding=ROUND_HALF_UP)
                for i in (k, k + 1) if i <= n}
        label = "可复现" if rate in hits.values() else "无法复现，检查分母、剔除规则及权重"
        return "、".join(f"{i}/{int(n)} = {r:f}%" for i, r in hits.items()) + "。按等权及四舍五入" + label


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="mode", required=True)
    for mode, keys in {"change": ["前命中", "前总数", "后命中", "后总数"],
                       "possible": ["样本数", "公布百分数（保留尾零）"],
                       "cpa": ["花费增幅百分数", "转化量增幅百分数"]}.items():
        commands.add_parser(mode, help=" ".join(keys)).add_argument("values", nargs=len(keys), metavar="数值")
    args = parser.parse_args()
    try:
        print(compute(args.mode, args.values))
    except (InvalidOperation, ValueError) as error:
        parser.error(str(error))
