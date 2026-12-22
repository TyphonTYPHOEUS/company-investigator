#!/usr/bin/env python3
"""一次性离线自测。仅在临时目录生成虚构样本，结束时清理。"""
import json
import sys
import tempfile
import zipfile
from pathlib import Path

sys.dont_write_bytecode = True
import dossier as ds
from rates import compute


def expect(test, desc):
    if not test:
        raise AssertionError(desc)


def rejected(fun, keyword):
    try:
        fun()
    except ValueError as error:
        expect(keyword in str(error), "拒绝原因与预期不符 " + str(error))
        return
    raise AssertionError("漏检 " + keyword)


def pdf():
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 200 100] /Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>",
        b"<< /Length 39 >>\nstream\nBT /F1 12 Tf 10 50 Td (TEST ONLY) Tj ET\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    data, offsets = b"%PDF-1.4\n", []
    for i, obj in enumerate(objects, 1):
        offsets.append(len(data))
        data += f"{i} 0 obj\n".encode() + obj + b"\nendobj\n"
    address = len(data)
    data += b"xref\n0 6\n0000000000 65535 f \n"
    data += b"".join(f"{o:010d} 00000 n \n".encode() for o in offsets)
    return data + f"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n{address}\n%%EOF\n".encode()


def trial(temp):
    root = temp / "虚构样本（自测）"
    ds.initialize(root, "离线测试", "listed", "2026-01-02")
    rejected(lambda: ds.initialize(root, "重建", "listed", "2026-01-02"), "不覆盖")
    document = "01_证券披露/样本 甲(1)#.pdf"
    path = root / document
    path.write_bytes(pdf())
    entry = dict(id="S01", entity="虚构样企", title="测试报告", publisher="虚构样企",
                 url="https://issuer.example/a(1).pdf", published="2026-01-01",
                 checked="2026-01-02", position="实际第 1 页", status="已核原文", level="A",
                 chain="单份样本", note="只用于检查脚本", file=document, pages=1)
    ledger = root / ds.LEDGER

    def write_rows(*rows):
        ledger.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")

    def save(name, text):
        (root / name).write_text(text, encoding="utf-8")

    write_rows(entry)
    rejected(lambda: ds.build(root), "模板占位符")
    report = ("# 离线自测用虚构报告\n\n[证据](证据索引.md) · [校验](资料总目录与校验.md) · "
              "[信用](02_主体与信用/企业信用体检单.md) · [范围](覆盖与缺口.md) · "
              "[样本](01_证券披露/样本%20甲%281%29%23.pdf#page=1) · [S01 原文](https://issuer.example/a%281%29.pdf)\n")
    save(ds.MAIN, report)
    save(ds.CREDIT, "演练，未核验商业信用。\n")
    save(ds.COVER, "仅验证虚构样本。\n")
    write_rows(entry, entry)
    rejected(lambda: ds.build(root), "编号非法或重复")
    write_rows(dict(entry, url="https://issuer.example/a?access_token=example"))
    rejected(lambda: ds.build(root), "凭证")
    write_rows(dict(entry, file="../外部.pdf"))
    rejected(lambda: ds.build(root), "文件名")
    write_rows(entry)
    save(ds.MAIN, report.replace("page=1", "page=9"))
    rejected(lambda: ds.build(root), "页码越界")
    save(ds.MAIN, report.replace("a%281%29.pdf", "wrong.pdf"))
    rejected(lambda: ds.build(root), "编号与台账网址不符")
    save(ds.MAIN, report + "[断链](未归档.md)\n")
    rejected(lambda: ds.build(root), "断链")
    save(ds.MAIN, report + "[越界](../外部资料.md)\n")
    rejected(lambda: ds.build(root), "越出")
    save(ds.MAIN, report)
    save("孤立.md", "孤立资料")
    rejected(lambda: ds.build(root), "无法打开")
    (root / "孤立.md").unlink()
    path.write_bytes(b"<!DOCTYPE html><html>sign in</html>")
    rejected(lambda: ds.build(root), "网页冒充原件")
    path.write_bytes(pdf())
    save("额外.csv", "a,b\n")
    rejected(lambda: ds.build(root), "未登记原件")
    (root / "额外.csv").unlink()
    save("空.md", "")
    rejected(lambda: ds.build(root), "空文件")
    (root / "空.md").unlink()
    (root / ds.WORK / "临时.txt").write_bytes(b"local")
    a, h = ds.build(root)
    expect(len(a) == 6 and document in h and not list(temp.glob("*.zip")), "编目或默认交付异常")
    expect(ds.build(root)[1] == h, "重复编目不一致")
    write_rows(dict(entry, status="仅线索"))
    rejected(lambda: ds.verify(root), "台账已变动")
    write_rows(entry)
    save(ds.COVER, "未经核验的改动")
    rejected(lambda: ds.verify(root), "文件已变化")
    save(ds.COVER, "仅验证虚构样本。\n")
    rejected(lambda: ds.pack(root, root / "错误.zip"), "目录外")
    packed = temp / "仅测试.zip"
    ds.pack(root, packed)
    rejected(lambda: ds.pack(root, packed), "目录外")
    with zipfile.ZipFile(packed) as z:
        expect(len(z.namelist()) == len(a) and not any(ds.WORK in s for s in z.namelist()), "ZIP 意外包含工作文件")
        z.extractall(temp / "unpack")
    expect(ds.verify(temp / "unpack" / root.name)[1] == h, "解压后内容有变化")
    expect("30 个百分点，相对增幅 100%" in compute("change", ["3", "10", "6", "10"]), "增长口径混淆")
    expect("基期为零" in compute("change", ["0", "10", "3", "10"]), "错误处理零基数")
    expect("无法复现" in compute("possible", ["7", "42.0"]), "命中取整校验错误")
    expect("8.333333%" in compute("cpa", ["30", "20"]), "单次转化成本计算错误")
    rejected(lambda: compute("change", ["2", "1", "1", "1"]), "命中数")
    rejected(lambda: compute("cpa", ["0", "-100"]), "转化量")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="company-investigator-") as folder:
        trial(Path(folder))
    print("离线自测通过。虚构资料和临时压缩件已清理。")
