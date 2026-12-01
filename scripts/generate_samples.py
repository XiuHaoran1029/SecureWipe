"""测试样本生成脚本（成员 D · 对应任务清单 D3）。

生成 txt / jpg / docx / zip / csv 五类混合样本，另含 1 个 5MB 大文件，
共 20 个，全部为公开/模拟数据，不含任何真实敏感信息。

每个样本都写入唯一特征串 ``SECRET_MARKER_<类型>_<序号>``，
供恢复对比实验（scripts/exp_recover.py）做字节级特征雕刻扫描。
docx/zip 采用 ZIP_STORED（不压缩）存储，保证特征串在文件字节中明文可见。

用法：
    python scripts/generate_samples.py --output samples
    python main.py init-samples                 # 等价调用

参数：
    --output DIR      输出目录（默认 samples，相对项目根）
    --seed N          内容随机种子（默认 2025，保证可复现）
    --large-mb N      大文件大小，MB（默认 5；传 0 表示不生成）
    --quiet           只输出汇总，不逐条打印
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import random
import struct
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import PROJECT_ROOT, human_size, now_iso


# ---------------------------------------------------------------- 基础工具

def marker_of(kind: str, index: int) -> str:
    """样本特征串：全局唯一、纯 ASCII，便于在磁盘镜像中字节检索。"""
    return f"SECRET_MARKER_{kind.upper()}_{index:04d}"


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _payload(rng: random.Random, n: int) -> str:
    """可读性较好的填充文本（模拟正文）。"""
    alphabet = "abcdefghijklmnopqrstuvwxyz0123456789"
    words = ["".join(rng.choice(alphabet) for _ in range(rng.randint(3, 9)))
             for _ in range(max(1, n // 8))]
    return " ".join(words)[:n]


# ---------------------------------------------------------------- 各类样本

def build_txt(marker: str, index: int, rng: random.Random) -> bytes:
    lines = [
        f"# 模拟敏感文本 {index:02d}",
        f"特征标记: {marker}",
        "",
        "姓名,手机号,部门",
        f"张三{index},1380000{index:04d},研发部",
        f"李四{index},1390000{index:04d},财务部",
        "",
        _payload(rng, 1200),
        _payload(rng, 1200),
        "",
    ]
    return "\n".join(lines).encode("utf-8")


def build_csv(marker: str, index: int, rng: random.Random) -> bytes:
    rows = ["employee_id,name,phone,dept,marker"]
    for i in range(30):
        rows.append(f"{index}{i:03d},员工{index}-{i},1370000{i:04d},部门{i % 5},{marker}")
    rows.append(_payload(rng, 200))
    # utf-8-sig：Excel 直接打开不乱码
    return ("\n".join(rows) + "\n").encode("utf-8-sig")


def build_jpg(marker: str, index: int, rng: random.Random) -> bytes:
    """纯色/渐变小图；特征串写入 JPEG COM 注释段。"""
    try:
        from PIL import Image, ImageDraw

        w = h = 128
        base = (30 + index * 25 % 200, 90 + index * 15 % 150, 200 - index * 20 % 150)
        img = Image.new("RGB", (w, h), base)
        draw = ImageDraw.Draw(img)
        for y in range(0, h, 4):
            shade = tuple(min(255, c + y // 2) for c in base)
            draw.line([(0, y), (w, y)], fill=shade, width=1)
        draw.rectangle([8, 8, 40, 24], fill=(255, 255, 255))
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=85)
        body = buf.getvalue()
    except Exception:  # 无 Pillow 时退化为最小 JPEG 头（仍可被识别为 JPEG）
        body = bytes.fromhex("ffd8ffe000104a46494600010100000100010000ffdb004300") \
            + bytes(rng.randrange(256) for _ in range(256)) + bytes.fromhex("ffd9")

    # 在 SOI(FFD8) 之后插入 COM 段：FFFE + 长度(2B) + 文本
    text = marker.encode("ascii")
    com = b"\xff\xfe" + struct.pack(">H", len(text) + 2) + text
    return body[:2] + com + body[2:]


_DOCX_CONTENT_TYPES = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
<Default Extension="xml" ContentType="application/xml"/>
<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
</Types>"""

_DOCX_RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
</Relationships>"""


def _docx_document(marker: str, index: int, body_text: str) -> str:
    def para(text: str) -> str:
        return f'<w:p><w:r><w:t xml:space="preserve">{text}</w:t></w:r></w:p>'

    paragraphs = "".join(para(t) for t in [
        f"模拟涉密文档 {index:02d}",
        f"特征标记：{marker}",
        "本文件由 generate_samples.py 自动生成，仅用于课程实验。",
        body_text,
    ])
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f"<w:body>{paragraphs}</w:body></w:document>"
    )


def build_docx(marker: str, index: int, rng: random.Random) -> bytes:
    """不依赖 python-docx：用 zipfile 拼最小 OOXML 包（ZIP_STORED 保证特征明文）。"""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_STORED) as zf:
        zf.writestr("[Content_Types].xml", _DOCX_CONTENT_TYPES)
        zf.writestr("_rels/.rels", _DOCX_RELS)
        zf.writestr("word/document.xml", _docx_document(marker, index, _payload(rng, 600)))
        zf.writestr("docProps/app.xml", f"<Properties><Marker>{marker}</Marker></Properties>")
    return buf.getvalue()


def build_zip(marker: str, index: int, rng: random.Random) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_STORED) as zf:
        zf.writestr("README.txt", f"压缩包 {index:02d}\n特征标记: {marker}\n内容为模拟数据。\n")
        zf.writestr("data/payload.bin", bytes(rng.randrange(256) for _ in range(4096)))
    return buf.getvalue()


def build_large(marker: str, size_mb: int, seed: int) -> bytes:
    """大文件：伪随机内容 + 首尾各一份特征串（便于雕刻扫描定位）。"""
    total = size_mb * 1024 * 1024
    head = f"{marker}\nSIMULATED LARGE FILE {size_mb}MB\n".encode("ascii")
    tail = f"\nEND {marker}\n".encode("ascii")
    body_len = max(0, total - len(head) - len(tail))
    body = random.Random(seed).randbytes(body_len)
    return head + body + tail


# ---------------------------------------------------------------- 生成计划

def plan_files(seed: int, large_mb: int) -> list[dict]:
    """返回生成计划：每项含 相对路径 / 类型 / 特征串 / 字节内容构造器。"""
    plan: list[dict] = []

    def add(rel: str, kind: str, marker: str, builder) -> None:
        plan.append({"rel": rel, "kind": kind, "marker": marker, "builder": builder})

    for i in range(1, 6):
        add(f"txt/客户名单_{i:02d}.txt", "txt", marker_of("txt", i),
            lambda i=i: build_txt(marker_of("txt", i), i, random.Random(seed + i)))
    for i in range(1, 5):
        add(f"jpg/证件照_{i:02d}.jpg", "jpg", marker_of("jpg", i),
            lambda i=i: build_jpg(marker_of("jpg", i), i, random.Random(seed + 100 + i)))
    for i in range(1, 5):
        add(f"docx/合同草案_{i:02d}.docx", "docx", marker_of("docx", i),
            lambda i=i: build_docx(marker_of("docx", i), i, random.Random(seed + 200 + i)))
    for i in range(1, 5):
        add(f"zip/归档包_{i:02d}.zip", "zip", marker_of("zip", i),
            lambda i=i: build_zip(marker_of("zip", i), i, random.Random(seed + 300 + i)))
    for i in range(1, 3):
        add(f"csv/员工台账_{i:02d}.csv", "csv", marker_of("csv", i),
            lambda i=i: build_csv(marker_of("csv", i), i, random.Random(seed + 400 + i)))

    # 嵌套目录：验证扫描递归
    add("nested/sub/嵌套备忘.txt", "txt", marker_of("txt", 99),
        lambda: build_txt(marker_of("txt", 99), 99, random.Random(seed + 500)))
    add("nested/sub/嵌套台账.csv", "csv", marker_of("csv", 9),
        lambda: build_csv(marker_of("csv", 9), 9, random.Random(seed + 501)))

    if large_mb > 0:
        add(f"large/big_blob_{large_mb}mb.dat", "large", marker_of("large", 1),
            lambda: build_large(marker_of("large", 1), large_mb, seed + 900))
    return plan


def resolve_output(output: str) -> Path:
    p = Path(output)
    return p if p.is_absolute() else (PROJECT_ROOT / p)


# ---------------------------------------------------------------- 主流程

def generate(output: Path, seed: int = 2025, large_mb: int = 5,
             quiet: bool = False) -> dict:
    """生成全部样本并写 manifest.json，返回摘要 dict。"""
    output.mkdir(parents=True, exist_ok=True)
    entries: list[dict] = []
    by_kind: dict[str, dict] = {}

    for item in plan_files(seed, large_mb):
        rel, kind, marker = item["rel"], item["kind"], item["marker"]
        target = output / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        data = item["builder"]()
        target.write_bytes(data)

        entries.append({
            "path": rel.replace("\\", "/"),
            "kind": kind,
            "size_bytes": len(data),
            "sha256": sha256_bytes(data),
            "marker": marker,
        })
        agg = by_kind.setdefault(kind, {"count": 0, "bytes": 0})
        agg["count"] += 1
        agg["bytes"] += len(data)

        if not quiet:
            print(f"  + {rel:<34} {human_size(len(data)):>10}  {marker}")

    manifest = {
        "generated_at": now_iso(),
        "seed": seed,
        "large_mb": large_mb,
        "count": len(entries),
        "total_size": sum(e["size_bytes"] for e in entries),
        "by_kind": by_kind,
        "files": entries,
        "note": "全部为模拟数据，不含真实敏感信息；marker 用于恢复对比实验的字节检索。",
    }
    (output / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="生成混合类型测试样本（模拟数据）")
    parser.add_argument("--output", default="samples", help="输出目录（默认 samples）")
    parser.add_argument("--seed", type=int, default=2025, help="内容随机种子")
    parser.add_argument("--large-mb", type=int, default=5, help="大文件大小 MB，0 表示不生成")
    parser.add_argument("--quiet", action="store_true", help="只打印汇总")
    args = parser.parse_args(argv)

    output = resolve_output(args.output)
    print(f"生成测试样本 → {output}")
    manifest = generate(output, seed=args.seed, large_mb=args.large_mb, quiet=args.quiet)

    print("-" * 68)
    for kind, agg in sorted(manifest["by_kind"].items()):
        print(f"  {kind:<6} {agg['count']:>2} 个   {human_size(agg['bytes']):>10}")
    print(f"  合计   {manifest['count']:>2} 个   {human_size(manifest['total_size']):>10}")
    print(f"清单文件: {output / 'manifest.json'}")
    print("提示：这些文件会被真实擦除，重复演示前请重新生成。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
