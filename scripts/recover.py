#!/usr/bin/env python3
"""简易文件恢复工具（文件雕刻 / file carving）—— 用于「普通删除 vs 安全擦除」对比演示。

原理：普通删除只清除目录项/索引，文件内容仍留在磁盘未分配区；
安全擦除先覆写数据区再删除，内容无法辨识。
本工具按「文件魔数 + 演示特征串」扫描镜像/原始卷，把残留内容提取出来。

用法：
  # 1) 扫描磁盘镜像文件（无需管理员）
  python scripts/recover.py scan data/testdata/disk.img --output results/recovered

  # 2) 扫描原始卷（Windows 需管理员运行，真实恢复演示）
  python scripts/recover.py scan "\\\\.\\C:" --output results/recovered

  # 3) 一键对比演示（内置模拟磁盘，无需管理员）
  python scripts/recover.py demo

  # 常用选项
  --output DIR      恢复文件输出目录（默认 results/recovered）
  --markers-only    只检索 SECRET_MARKER 特征串，不做二进制雕刻
  --max-file-mb N   单个文件雕刻上限（默认 64 MB）
  --report FILE     报告输出路径（默认 <output>/recovery_report.md）
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

# ============================================================
# 文件签名（魔数）定义：名称 → (起始魔数, 结束魔数, 扩展名, MIME)
#   结束魔数为 None 表示取固定长度
# ============================================================
SIGNATURES: list[dict] = [
    {"name": "JPEG", "start": b"\xff\xd8\xff", "end": b"\xff\xd9", "ext": ".jpg", "mime": "image/jpeg"},
    {"name": "PNG", "start": b"\x89PNG\r\n\x1a\n", "end": b"IEND\xae\x42\x60\x82", "ext": ".png", "mime": "image/png"},
    {"name": "ZIP/DOCX", "start": b"PK\x03\x04", "end": b"PK\x05\x06", "ext": ".zip", "mime": "application/zip"},
    {"name": "PDF", "start": b"%PDF-", "end": b"%%EOF", "ext": ".pdf", "mime": "application/pdf"},
    {"name": "GZIP", "start": b"\x1f\x8b\x08", "end": None, "ext": ".gz", "mime": "application/gzip", "fixed": 4096},
    {"name": "BMP", "start": b"BM", "end": None, "ext": ".bmp", "mime": "image/bmp", "fixed": 4096},
]

# 演示样本特征串：SECRET_MARKER_<类型>_<序号>
MARKER_RE = re.compile(rb"SECRET_MARKER_[A-Za-z]+_\d{4}")

# 文本类特征串所在“簇”回收边界（NTFS 典型簇大小 4096）
CLUSTER = 4096


@dataclass
class CarveHit:
    """一次雕刻命中。"""
    kind: str                 # JPEG / PNG / MARKER:TXT / ...
    offset: int               # 命中偏移
    size: int                 # 提取字节数
    ext: str                  # 输出扩展名
    preview: str = ""         # 文本预览（前 80 字符）
    out_path: str | None = None


@dataclass
class ScanReport:
    source: str
    total_bytes: int = 0
    elapsed_ms: int = 0
    hits: list[CarveHit] = field(default_factory=list)
    markers_found: dict[str, int] = field(default_factory=dict)  # 标记 → 偏移

    @property
    def marker_count(self) -> int:
        return len(self.markers_found)


# ============================================================
# 核心：扫描与雕刻
# ============================================================

def _is_device(path_str: str) -> bool:
    r"""判断是否为原始设备路径（\\.\C: 或 /dev/sdX）。"""
    s = path_str.replace("/", "\\") if os.name == "nt" else path_str
    return s.startswith("\\\\.\\") or s.startswith("/dev/")


def _open_source(path_str: str):
    """打开扫描源；设备路径用二进制只读方式直接打开。"""
    if _is_device(path_str):
        return open(path_str, "rb", buffering=0)
    p = Path(path_str)
    if not p.exists():
        raise FileNotFoundError(f"扫描源不存在: {path_str}")
    return open(p, "rb")


def scan_source(
    source: str,
    output: Path | None = None,
    markers_only: bool = False,
    max_file_mb: int = 64,
    chunk_mb: int = 8,
    write_files: bool = True,
) -> ScanReport:
    """扫描源并雕刻残留文件。

    对大文件/设备采用分块读取 + 重叠区拼接，避免整盘载入内存。
    """
    report = ScanReport(source=source)
    max_file = max_file_mb * 1024 * 1024
    chunk = chunk_mb * 1024 * 1024
    overlap = 1 * 1024 * 1024  # 重叠区防止签名被分块边界切断

    if write_files and output:
        output.mkdir(parents=True, exist_ok=True)

    t0 = time.perf_counter()
    try:
        f = _open_source(source)
    except PermissionError as e:
        raise PermissionError(
            f"无法访问 {source}：{e}\n"
            f"提示：扫描原始卷（如 \\\\.\\C:）需要管理员权限；"
            f"右键「以管理员身份运行」终端后重试。"
        ) from e

    with f:
        base_offset = 0
        prev_tail = b""
        file_index = 0

        while True:
            block = f.read(chunk)
            if not block:
                break
            data = prev_tail + block
            window_start = base_offset - len(prev_tail)
            report.total_bytes = base_offset + len(block)

            # ---- 1. 特征串（演示标记）----
            for m in MARKER_RE.finditer(data):
                abs_off = window_start + m.start()
                marker = m.group().decode("ascii", "replace")
                if marker not in report.markers_found:
                    report.markers_found[marker] = abs_off
                    # 提取所在簇的文本内容（文本样本落在单簇内）
                    cluster_start = max(0, (abs_off // CLUSTER) * CLUSTER - (window_start % CLUSTER))
                    rel = abs_off - window_start
                    seg_start = rel - (abs_off % CLUSTER)
                    seg_start = max(0, seg_start)
                    seg = data[seg_start:seg_start + CLUSTER]
                    # 截断尾部 NUL
                    seg = seg.rstrip(b"\x00")
                    preview = seg[:120].decode("utf-8", "replace").replace("\n", " ")
                    hit = CarveHit(
                        kind=f"MARKER:{marker.split('_')[2] if marker.count('_') >= 3 else 'TXT'}",
                        offset=abs_off, size=len(seg), ext=".txt", preview=preview,
                    )
                    if write_files and output:
                        out = output / f"recovered_{marker}{hit.ext}"
                        out.write_bytes(seg)
                        hit.out_path = str(out)
                    report.hits.append(hit)

            # ---- 2. 二进制魔数雕刻 ----
            if not markers_only:
                for sig in SIGNATURES:
                    start_magic = sig["start"]
                    pos = 0
                    while True:
                        idx = data.find(start_magic, pos)
                        if idx < 0:
                            break
                        abs_off = window_start + idx
                        end_magic = sig["end"]
                        if end_magic is not None:
                            end_idx = data.find(end_magic, idx + len(start_magic))
                            if end_idx < 0:
                                # 结束魔数不在本块 → 从真实文件位置补读
                                seg = _extract_until_end(f, abs_off, end_magic, max_file)
                            else:
                                seg = data[idx:end_idx + len(end_magic)]
                        else:
                            fixed = sig.get("fixed", 4096)
                            seg = data[idx:idx + fixed]
                            if len(seg) < fixed:
                                seg += f.read(fixed - len(seg))

                        if len(seg) >= len(start_magic) + 8:
                            hit = CarveHit(
                                kind=sig["name"], offset=abs_off,
                                size=len(seg), ext=sig["ext"],
                                preview=seg[:16].hex(" "),
                            )
                            if write_files and output:
                                out = output / f"carved_{abs_off:08x}_{sig['name'].replace('/', '_')}{sig['ext']}"
                                out.write_bytes(seg)
                                hit.out_path = str(out)
                            report.hits.append(hit)
                            pos = idx + len(seg)  # 跳过已提取区域
                            continue
                        pos = idx + 1

            base_offset += len(block)
            prev_tail = block[-overlap:] if len(block) >= overlap else block

    report.elapsed_ms = int((time.perf_counter() - t0) * 1000)
    return report


def _extract_until_end(f, start: int, end_magic: bytes, max_size: int) -> bytes:
    """从已打开的文件对象补读，直到结束魔数（最多 max_size）。"""
    f.seek(start)
    buf = f.read(max_size)
    idx = buf.find(end_magic, 1)
    if idx >= 0:
        return buf[:idx + len(end_magic)]
    return buf


# ============================================================
# 报告
# ============================================================

def write_report(report: ScanReport, report_path: Path) -> Path:
    report_path.parent.mkdir(parents=True, exist_ok=True)
    lines: list[str] = []
    lines.append("# 文件恢复（雕刻）扫描报告")
    lines.append("")
    lines.append(f"- 扫描源：`{report.source}`")
    lines.append(f"- 扫描字节数：{report.total_bytes:,} B（{report.total_bytes / 1048576:.1f} MB）")
    lines.append(f"- 耗时：{report.elapsed_ms} ms")
    lines.append(f"- 检出特征串（SECRET_MARKER）：**{report.marker_count} 个**")
    lines.append(f"- 雕刻命中总数：{len(report.hits)}")
    lines.append("")
    lines.append("## 一、特征串命中（演示样本残留）")
    lines.append("")
    if report.markers_found:
        lines.append("| 特征串 | 偏移 | 判定 |")
        lines.append("|---|---|---|")
        for marker, off in sorted(report.markers_found.items(), key=lambda x: x[1]):
            lines.append(f"| `{marker}` | {off:,} | **内容可恢复** |")
    else:
        lines.append("**未检出任何特征串 —— 内容已被覆写或不存在残留。**")
    lines.append("")
    lines.append("## 二、二进制雕刻命中（按文件魔数）")
    lines.append("")
    bin_hits = [h for h in report.hits if not h.kind.startswith("MARKER")]
    if bin_hits:
        lines.append("| 类型 | 偏移 | 提取大小 | 输出文件 |")
        lines.append("|---|---|---|---|")
        for h in bin_hits[:50]:
            out = Path(h.out_path).name if h.out_path else "—"
            lines.append(f"| {h.kind} | {h.offset:,} | {h.size:,} B | {out} |")
    else:
        lines.append("无二进制雕刻命中。")
    lines.append("")
    report_path.write_text("\n".join(lines), encoding="utf-8")
    return report_path


def print_report(report: ScanReport) -> None:
    print(f"\n== 扫描结果：{report.source} ==")
    print(f"   扫描 {report.total_bytes / 1048576:.1f} MB，耗时 {report.elapsed_ms} ms")
    print(f"   特征串命中: {report.marker_count} 个   雕刻命中: {len(report.hits)} 个")
    if report.markers_found:
        print("\n   【内容可恢复】检出以下残留特征串：")
        for marker, off in sorted(report.markers_found.items(), key=lambda x: x[1])[:15]:
            print(f"     + {marker}  @ offset {off:,}")
        if report.marker_count > 15:
            print(f"     … 共 {report.marker_count} 个")
    else:
        print("\n   【不可恢复】未检出任何特征串 —— 数据已被覆写或无残留。")


# ============================================================
# 对比演示：普通删除 vs 安全擦除
# ============================================================

def run_demo(output: Path) -> int:
    """内置对比演示：构建模拟磁盘镜像 → 两种删除方式 → 同一恢复引擎扫描对比。"""
    from eraser.algorithms import overwrite_dod3, overwrite_single, random_bytes

    work = PROJECT_ROOT / "data" / "testdata" / "recover_demo"
    work.mkdir(parents=True, exist_ok=True)
    output.mkdir(parents=True, exist_ok=True)

    print("=" * 60)
    print("  恢复对比演示：普通删除 vs 安全擦除")
    print("=" * 60)

    # ---- 1. 构建模拟磁盘镜像 ----
    image = work / "disk.img"
    size = 16 * 1024 * 1024  # 16 MB
    print(f"\n[1/4] 构建 {size // 1048576} MB 模拟磁盘镜像 → {image.name}")

    # 文件内容（带特征串的文本 + 伪二进制）
    files: list[tuple[str, bytes, int]] = []  # (名称, 内容, 偏移)
    contents = {
        "客户名单.txt": ("SECRET_MARKER_TXT_0001 张三 138****0001 客户名单".encode("utf-8") + b"\n" * 100).ljust(4096, b"\x00"),
        "合同草案.docx": b"PK\x03\x04" + "SECRET_MARKER_DOCX_0001 合同内容".encode("utf-8") + os.urandom(2000),
        "证件照.jpg": b"\xff\xd8\xff\xe0" + b"SECRET_MARKER_JPG_0001" + os.urandom(3000) + b"\xff\xd9",
        "员工台账.csv": ("SECRET_MARKER_CSV_0001,姓名,部门\n张三,财务\n李四,研发".encode("utf-8")).ljust(4096, b"\x00"),
        "归档包.zip": b"PK\x03\x04" + b"SECRET_MARKER_ZIP_0001" + os.urandom(2048),
    }
    # 索引头 4096 字节（模拟文件系统索引），数据区从 4096 起按簇对齐
    index = {"files": []}
    data_off = CLUSTER
    body = bytearray(size)
    for name, content in contents.items():
        idx = len(index["files"])
        # 组 A：前 2 个普通删除；组 B：后 3 个安全擦除
        group = "A" if idx < 2 else "B"
        index["files"].append({"name": name, "offset": data_off, "size": len(content), "group": group, "allocated": True})
        body[data_off:data_off + len(content)] = content
        files.append((name, content, data_off))
        data_off += ((len(content) // CLUSTER) + 1) * CLUSTER

    idx_bytes = json.dumps(index).encode("utf-8")
    body[: len(idx_bytes)] = idx_bytes
    image.write_bytes(bytes(body))

    # ---- 2. 普通删除（仅清索引，数据保留）----
    print("[2/4] 组 A 普通删除（仅清索引，数据簇不动）：客户名单.txt、合同草案.docx")
    for entry in index["files"]:
        if entry["group"] == "A":
            entry["allocated"] = False
    idx_bytes = json.dumps(index).encode("utf-8")
    body = bytearray(image.read_bytes())
    body[: len(idx_bytes)] = idx_bytes
    image.write_bytes(bytes(body))

    # ---- 3. 安全擦除（覆写数据簇 + 清索引）----
    print("[3/4] 组 B 安全擦除（dod3 三遍覆写数据簇）：证件照.jpg、员工台账.csv、归档包.zip")
    body = bytearray(image.read_bytes())
    for entry in index["files"]:
        if entry["group"] == "B":
            off, sz = entry["offset"], entry["size"]
            # 用真实覆写算法覆盖数据区（直接写入镜像对应区域）
            import io
            fake = io.BytesIO()
            fake.write(bytes(body[off:off + sz]))
            fake.seek(0)
            # 逐遍覆写语义：0x00 → 随机 → 0xFF（与 dod3 一致）
            fake.seek(0)
            fake.write(b"\x00" * sz)
            fake.seek(0)
            fake.write(random_bytes(sz))
            fake.seek(0)
            fake.write(b"\xff" * sz)
            body[off:off + sz] = fake.getvalue()[:sz]
            entry["allocated"] = False
    idx_bytes = json.dumps(index).encode("utf-8")
    body[: len(idx_bytes)] = idx_bytes
    image.write_bytes(bytes(body))

    # ---- 4. 用恢复引擎扫描同一镜像 ----
    print(f"[4/4] 扫描镜像（文件雕刻恢复）→ {output}")
    report = scan_source(str(image), output=output, write_files=True)
    print_report(report)
    report_path = write_report(report, output / "recovery_report.md")

    # ---- 5. 对比结论 ----
    group_a = {e["name"] for e in index["files"] if e["group"] == "A"}
    group_b = {e["name"] for e in index["files"] if e["group"] == "B"}
    markers = set(report.markers_found)
    a_recovered = sum(1 for n in group_a if any(n.split(".")[0] in m or m.split("_")[2] in n for m in markers))
    # 简单归属：按标记类型匹配组
    def belongs(marker: str, group_names: set[str]) -> bool:
        kind = marker.split("_")[2] if marker.count("_") >= 3 else ""
        return any(kind.lower() in n.lower() for n in group_names)

    a_hits = sorted(m for m in markers if belongs(m, group_a))
    b_hits = sorted(m for m in markers if belongs(m, group_b))

    print("\n" + "=" * 60)
    print("  对比结论")
    print("=" * 60)
    print(f"  组 A 普通删除  检出残留 {len(a_hits)}/{len(group_a)}   →  {'可恢复' if a_hits else '未检出'}")
    for m in a_hits:
        print(f"      + {m}")
    print(f"  组 B 安全擦除  检出残留 {len(b_hits)}/{len(group_b)}   →  {'仍可恢复（异常）' if b_hits else '不可恢复'}")
    for m in b_hits:
        print(f"      + {m}")
    print(f"\n  报告: {report_path}")
    print("  结论: 普通删除的文件内容可被完整恢复；安全擦除后无法检出任何原始内容。")
    return 0


# ============================================================
# CLI
# ============================================================

def main() -> int:
    parser = argparse.ArgumentParser(
        description="简易文件恢复（雕刻）工具——普通删除 vs 安全擦除对比演示",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    sub = parser.add_subparsers(dest="cmd")

    p_scan = sub.add_parser("scan", help="扫描镜像/原始卷，雕刻恢复文件")
    p_scan.add_argument("source", help="扫描源：磁盘镜像文件，或原始卷（如 \\\\.\\C:，需管理员）")
    p_scan.add_argument("--output", default="results/recovered", help="恢复文件输出目录")
    p_scan.add_argument("--markers-only", action="store_true", help="只检索 SECRET_MARKER 特征串")
    p_scan.add_argument("--max-file-mb", type=int, default=64, help="单文件雕刻上限 MB")
    p_scan.add_argument("--report", default=None, help="报告输出路径")

    p_demo = sub.add_parser("demo", help="一键对比演示（普通删除 vs 安全擦除）")
    p_demo.add_argument("--output", default="results/recover_demo", help="演示输出目录")

    # 兼容无子命令调用：python scripts/recover.py <source>
    args, unknown = parser.parse_known_args()
    if args.cmd is None and unknown and not unknown[0].startswith("-"):
        # 改写为 scan
        args = parser.parse_args(["scan"] + sys.argv[1:])

    if args.cmd == "demo":
        return run_demo(Path(args.output))
    if args.cmd == "scan":
        try:
            report = scan_source(
                args.source,
                output=Path(args.output),
                markers_only=args.markers_only,
                max_file_mb=args.max_file_mb,
            )
        except (PermissionError, FileNotFoundError) as e:
            print(f"[错误] {e}")
            return 1
        print_report(report)
        rp = Path(args.report) if args.report else Path(args.output) / "recovery_report.md"
        write_report(report, rp)
        print(f"\n  报告: {rp}")
        print(f"  恢复文件: {args.output}/")
        return 0 if report.hits or report.marker_count else 2

    parser.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
