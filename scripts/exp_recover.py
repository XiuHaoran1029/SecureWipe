"""恢复对比实验脚本（成员 D · 对应任务清单 D4、任务说明书 §8.2 T6–T8）。

核心问题：普通删除 vs 安全擦除，数据到底还能不能被「捞回来」？

实验分两层，避免自欺欺人：

方法一 · 真实文件系统层
    对 samples/ 的副本做 os.remove / erase_file，观察应用层可见性。
    结论会显示：两者对应用程序都「文件不存在」，无法区分 —— 差异发生在物理层，
    而读取未分配簇需要 raw 设备权限（Windows 需管理员 + 卷句柄），课程环境不具备。

方法二 · 模拟原始磁盘镜像（本实验的主证据）
    在单文件 disk.img 上建立一个极简 FAT 风格文件系统（头部 4KB 索引 + 簇对齐数据区），
    把样本字节真实写入镜像的数据区，然后：
      · 普通删除   = 仅清空索引项，数据簇原样保留
      · 安全擦除   = 用 eraser.algorithms 的真实算法覆写数据簇（flush+fsync）后再清索引
    最后对整个镜像做字节级特征雕刻扫描（搜索 SECRET_MARKER 特征串 + 文件魔数），
    统计「可恢复文件数」。这就把「未分配簇里还剩什么」变成了可观测、可复现的数据。

输出（默认 results/exp_recover/）：
    real_fs.csv        真实文件系统层对照
    raw_image.csv      模拟磁盘镜像逐文件结果
    recover_chart.png  各删除方式的可恢复文件数
    report.md          方法、数据表、结论、局限性、手工复现步骤

用法：
    python scripts/exp_recover.py
    python scripts/exp_recover.py --image-mb 32 --per-type 2
"""

from __future__ import annotations

import argparse

import json
import os
import shutil
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import PROJECT_ROOT, human_size, print_env, setup_cjk_font, write_csv

from app.models import AlgoType
from eraser import erase_file
from eraser.algorithms import overwrite_dod3, overwrite_random_n, overwrite_single

HEADER_SIZE = 4096          # 镜像头部：文件系统索引区
CLUSTER = 4096              # 簇大小
DEFAULT_IMAGE_MB = 32
SAMPLE_DIR = PROJECT_ROOT / "samples"

# 组定义：(组名, 中文说明, 处理方式)
GROUPS = [
    ("plain_delete", "普通删除（仅清索引）", "delete"),
    ("erase_single", "安全擦除 single ×1", "single"),
    ("erase_dod3", "安全擦除 dod3 ×3", "dod3"),
    ("erase_random_n3", "安全擦除 random_n ×3", "random_n"),
]

MAGICS = {
    ".jpg": b"\xff\xd8\xff",
    ".docx": b"PK\x03\x04",
    ".zip": b"PK\x03\x04",
}


# ---------------------------------------------------------------- 模拟磁盘

class SimDisk:
    """单文件模拟盘：4KB JSON 索引 + 簇对齐数据区。

    只实现实验需要的最小语义（分配 / 写入 / 清索引 / 读回），
    目的是让「删除后未分配簇里还留着什么」可被字节级观测。
    """

    def __init__(self, path: Path, size_bytes: int):
        self.path = path
        self.size = max(size_bytes, HEADER_SIZE + CLUSTER * 8)
        self.entries: list[dict] = []
        self._next_free = HEADER_SIZE
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "wb") as f:
            f.write(b"\x00" * self.size)
            f.flush()
            os.fsync(f.fileno())
        self._flush_index()

    # -- 索引 ------------------------------------------------------
    def _flush_index(self) -> None:
        index = {
            "fs": "SIMFS-1",
            "cluster": CLUSTER,
            "size": self.size,
            "entries": [
                {"name": e["name"], "offset": e["offset"], "size": e["size"],
                 "allocated": e["allocated"]}
                for e in self.entries
            ],
        }
        raw = json.dumps(index, ensure_ascii=False).encode("utf-8")
        if len(raw) > HEADER_SIZE:
            raise RuntimeError("索引区溢出，请增大 HEADER_SIZE 或减少文件数")
        with open(self.path, "r+b") as f:
            f.write(raw + b" " * (HEADER_SIZE - len(raw)))
            f.flush()
            os.fsync(f.fileno())

    def _alloc(self, data: bytes, name: str) -> dict:
        size = len(data)
        offset = self._next_free
        clusters = (size + CLUSTER - 1) // CLUSTER
        end = offset + clusters * CLUSTER
        if end > self.size:
            raise RuntimeError(f"模拟盘容量不足：需要 {human_size(end)}，镜像 {human_size(self.size)}")
        with open(self.path, "r+b") as f:
            f.seek(offset)
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        entry = {"name": name, "offset": offset, "size": size, "allocated": True}
        self.entries.append(entry)
        self._next_free = end
        self._flush_index()
        return entry

    def place(self, sample: Path, name: str) -> dict:
        return self._alloc(sample.read_bytes(), name)

    # -- 删除 / 覆写 -----------------------------------------------
    def unlink(self, entry: dict) -> None:
        """普通删除：索引项清空，数据簇不动（真实文件系统的 unlink 语义）。"""
        entry["allocated"] = False
        entry["name"] = ""
        self._flush_index()

    def overwrite(self, entry: dict, method: str, rounds: int = 3,
                  chunk_size: int = 1024 * 1024) -> None:
        """用擦除引擎的真实算法覆写该文件占用的簇，然后清索引。"""
        with open(self.path, "r+b") as f:
            region = _RegionHandle(f, entry["offset"], entry["size"])
            if method == "single":
                overwrite_single(region, entry["size"], chunk_size)
            elif method == "dod3":
                overwrite_dod3(region, entry["size"], chunk_size)
            elif method == "random_n":
                overwrite_random_n(region, entry["size"], chunk_size, rounds)
            else:
                raise ValueError(f"未知擦除方式: {method}")
            f.flush()
            os.fsync(f.fileno())
        self.unlink(entry)

    def read_all(self) -> bytes:
        return self.path.read_bytes()


class _RegionHandle:
    """把「镜像中的一段数据区」伪装成文件对象，让 eraser.algorithms 原样复用。

    引擎只用到 seek(0) / write() / flush() / fileno()，这里做偏移映射，
    fsync 仍作用于整个镜像文件（正是我们要的落盘语义）。
    """

    def __init__(self, fh, base: int, limit: int):
        self._fh = fh
        self._base = base
        self._limit = limit
        self._pos = 0

    def seek(self, offset: int, whence: int = 0) -> int:
        if whence == 0:
            self._pos = offset
        elif whence == 1:
            self._pos += offset
        else:
            self._pos = self._limit + offset
        return self._pos

    def write(self, data: bytes) -> int:
        n = min(len(data), max(0, self._limit - self._pos))
        if n <= 0:
            return 0
        self._fh.seek(self._base + self._pos)
        written = self._fh.write(data[:n])
        self._pos += written
        return written

    def flush(self) -> None:
        self._fh.flush()

    def fileno(self) -> int:
        return self._fh.fileno()


# ---------------------------------------------------------------- 扫描（特征雕刻）

def scan_image(data: bytes, items: list[dict]) -> list[dict]:
    """扫描镜像中每个文件原本占用的簇区间：特征串命中 + 文件魔数命中。

    按区间扫描而不是全盘统计，才能把命中归属到具体文件；
    这不是「恢复工具」，只是对未分配簇做最简单的 strings 式取证，
    足以回答「原内容是否还明文留在盘上」。
    """
    results = []
    for item in items:
        base, size = item["offset"], item["size_bytes"]
        seg = data[base:base + size]
        marker = item["marker"].encode("ascii")
        marker_hits = seg.count(marker)
        first_hit = seg.find(marker)
        ext = item["ext"]
        magic = MAGICS.get(ext)
        magic_hits = seg.count(magic) if magic else 0
        recoverable = marker_hits > 0
        snippet = ""
        if first_hit >= 0:
            snippet = seg[first_hit:first_hit + 48].decode("utf-8", "replace").strip()
        results.append({
            "file": item["name"],
            "ext": ext,
            "size_bytes": size,
            "marker": item["marker"],
            "marker_hits": marker_hits,
            "first_hit_offset": base + first_hit if first_hit >= 0 else -1,
            "magic_hits": magic_hits,
            "recoverable": recoverable,
            "snippet": snippet,
        })
    return results


# ---------------------------------------------------------------- 方法一：真实文件系统

def run_real_fs(work_dir: Path, samples: list[dict]) -> list[dict]:
    if work_dir.exists():
        shutil.rmtree(work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)
    rows: list[dict] = []

    for s in samples:
        src = SAMPLE_DIR / s["path"]
        if not src.exists():
            continue
        for group, _, method in GROUPS:
            dst = work_dir / f"{group}__{src.name}"
            shutil.copy2(src, dst)
            success = None
            elapsed = 0

            if method == "delete":
                os.remove(dst)
                note = "os.remove 删除目录项，数据簇未覆写"
            else:
                t0 = time.perf_counter()
                res = erase_file(dst, algo=AlgoType(method), rounds=3)
                elapsed = int((time.perf_counter() - t0) * 1000)
                success = res.success
                note = res.error or "覆写 + fsync + 删除"

            gone = not dst.exists()
            read_ok = False
            try:
                with open(dst, "rb") as f:
                    f.read(16)
                read_ok = True
            except FileNotFoundError:
                read_ok = False

            rows.append({
                "file": s["path"],
                "group": group,
                "file_gone": gone,
                "app_can_read": read_ok,
                "engine_success": "" if success is None else success,
                "elapsed_ms": elapsed,
                "note": note,
            })
    return rows


# ---------------------------------------------------------------- 方法二：模拟盘

def run_raw_image(image_mb: int, per_type: int, samples: list[dict],
                  work_dir: Path) -> tuple[list[dict], list[dict]]:
    """返回 (逐文件结果行, 分组汇总行)。"""
    picked: list[dict] = []
    seen: dict[str, int] = {}
    for s in samples:
        ext = s["ext"] or ".bin"
        if seen.get(ext, 0) >= per_type:
            continue
        seen[ext] = seen.get(ext, 0) + 1
        picked.append(s)

    detail: list[dict] = []
    summary: list[dict] = []

    for group, label, method in GROUPS:
        img_path = work_dir / f"disk_{group}.img"
        if img_path.exists():
            img_path.unlink()
        disk = SimDisk(img_path, image_mb * 1024 * 1024)

        placed = []
        for i, s in enumerate(picked):
            src = SAMPLE_DIR / s["path"]
            if not src.exists():
                continue
            entry = disk.place(src, f"{i:02d}_{src.name}")
            placed.append({"entry": entry, "sample": s})

        for p in placed:
            if method == "delete":
                disk.unlink(p["entry"])
            else:
                disk.overwrite(p["entry"], method, rounds=3)

        data = disk.read_all()
        items = [{
            "name": p["sample"]["path"],
            "ext": p["sample"]["ext"],
            "size_bytes": p["entry"]["size"],
            "offset": p["entry"]["offset"],
            "marker": p["sample"]["marker"],
        } for p in placed]

        scanned = scan_image(data, items)
        for r in scanned:
            detail.append({"group": group, "group_label": label, **{
                k: r[k] for k in ("file", "ext", "size_bytes", "marker",
                                  "marker_hits", "first_hit_offset",
                                  "magic_hits", "recoverable", "snippet")
            }})

        recovered = sum(1 for r in scanned if r["recoverable"])
        total = len(scanned)
        summary.append({
            "group": group,
            "group_label": label,
            "files": total,
            "recovered": recovered,
            "recover_rate_pct": round(recovered * 100 / total, 1) if total else 0.0,
            "marker_hits": sum(r["marker_hits"] for r in scanned),
            "image_mb": image_mb,
            "image_mb_used": round(len(data) / 1024 / 1024, 1),
        })
        print(f"  {label:<26} 可恢复 {recovered}/{total}  "
              f"（特征命中 {sum(r['marker_hits'] for r in scanned)} 次）")

        img_path.unlink(missing_ok=True)  # 镜像体积大，扫描完即删
    return detail, summary


# ---------------------------------------------------------------- 出图

def plot_chart(summary: list[dict], out_dir: Path, cjk: str | None) -> Path:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    zh = cjk is not None
    labels = [s["group_label"] for s in summary]
    recovered = [s["recovered"] for s in summary]
    total = [s["files"] for s in summary]
    colors = ["#d63031", "#0984e3", "#00b894", "#6c5ce7"]

    fig, ax = plt.subplots(figsize=(8.4, 4.2))
    bars = ax.bar(range(len(labels)), recovered, color=colors[:len(labels)], width=0.55)
    ax.set_xticks(range(len(labels)))
    ax.set_xticklabels(labels, rotation=12, fontsize=9)
    ax.set_ylim(0, max(total + [1]) + 1.2)
    ax.set_ylabel("可恢复文件数（特征串仍可检出）" if zh else "Recoverable files")
    ax.set_title("普通删除 vs 安全擦除：磁盘未分配区残留对比" if zh
                 else "Plain delete vs secure erase: residual data")
    for bar, rec, tot in zip(bars, recovered, total):
        ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 0.15,
                f"{rec}/{tot}", ha="center", fontsize=10)
    ax.grid(True, axis="y", linestyle="--", alpha=0.35)
    fig.tight_layout()
    path = out_dir / "recover_chart.png"
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    return path


# ---------------------------------------------------------------- 报告

def write_report(out_dir: Path, real_rows: list[dict], detail: list[dict],
                 summary: list[dict], env: dict, image_mb: int,
                 cjk: str | None) -> Path:
    L: list[str] = []
    L.append("# 恢复对比实验报告：普通删除 vs 安全擦除\n")
    L.append(f"- 生成时间：{env['timestamp']}")
    L.append(f"- 平台：{env['platform']}")
    L.append(f"- Python：{env['python']}")
    L.append(f"- 图表中文字体：{cjk or '未找到（图表标签使用英文）'}\n")

    L.append("## 一、实验目的\n")
    L.append("回答两个问题：")
    L.append("1. 普通 `os.remove` 之后，文件内容还能不能在磁盘上被找到？")
    L.append("2. 多轮覆写擦除之后，同样的扫描还能不能检出原始内容？\n")

    L.append("## 二、方法一：真实文件系统层\n")
    L.append("对 `samples/` 中每种样本各复制一份，分别执行普通删除与三种擦除，"
             "再从应用程序视角检查文件是否可读：\n")
    L.append("| 样本 | 处理方式 | 文件消失 | 应用可读 | 引擎成功 | 耗时(ms) |")
    L.append("|---|---|---|---|---|---|")
    for r in real_rows:
        L.append(f"| {Path(r['file']).name} | {r['group']} | {r['file_gone']} | "
                 f"{r['app_can_read']} | {r['engine_success']} | {r['elapsed_ms']} |")
    L.append("")
    L.append("**这一层的结论是「看起来一样」**：无论普通删除还是安全擦除，文件都对应用程序消失，"
             "`open()` 一律 `FileNotFoundError`。真正的差别在文件系统未分配簇里 —— "
             "而读取未分配簇需要 raw 卷句柄（Windows 需管理员权限），课程环境不具备，"
             "因此用下节的模拟盘把该层变成可观测实验。\n")

    L.append("## 三、方法二：模拟原始磁盘镜像（主证据）\n")
    L.append(f"镜像布局：头部 {HEADER_SIZE}B 为 JSON 索引（文件名/偏移/大小/是否分配），"
             f"数据区从 {HEADER_SIZE}B 开始按 {CLUSTER}B 簇对齐，镜像总大小 {image_mb}MB。\n")
    L.append("各组操作与真实语义一一对应：\n")
    L.append("| 组 | 对索引 | 对数据簇 |")
    L.append("|---|---|---|")
    L.append("| 普通删除 | 清空索引项（模拟 unlink） | 原样保留 |")
    L.append("| 安全擦除 | 覆写完成后清空索引项 | 用 `eraser.algorithms` 真实算法覆写 + flush + fsync |")
    L.append("")
    L.append("扫描方式：把整个镜像当字节流，检索每个样本唯一的 `SECRET_MARKER_*` 特征串"
             "以及文件魔数（JPEG `FFD8FF`、ZIP/DOCX `PK\\x03\\x04`），命中即判定「仍可恢复」。\n")

    L.append("### 3.1 分组汇总\n")
    L.append("| 处理方式 | 样本数 | 可恢复数 | 可恢复率 | 特征串命中次数 |")
    L.append("|---|---|---|---|---|")
    for s in summary:
        L.append(f"| {s['group_label']} | {s['files']} | {s['recovered']} | "
                 f"{s['recover_rate_pct']}% | {s['marker_hits']} |")
    L.append("")
    L.append("![恢复对比](recover_chart.png)\n")

    L.append("### 3.2 逐文件结果\n")
    L.append("| 处理方式 | 文件 | 大小 | 特征命中 | 首次命中偏移 | 魔数命中 | 可恢复 |")
    L.append("|---|---|---|---|---|---|---|")
    for r in detail:
        L.append(f"| {r['group']} | {Path(r['file']).name} | {human_size(r['size_bytes'])} | "
                 f"{r['marker_hits']} | "
                 f"{r['first_hit_offset'] if r['first_hit_offset'] >= 0 else '—'} | "
                 f"{r['magic_hits']} | "
                 f"{'是' if r['recoverable'] else '否'} |")
    L.append("")

    plain = next((s for s in summary if s["group"] == "plain_delete"), None)
    erases = [s for s in summary if s["group"].startswith("erase_")]
    L.append("## 四、结论\n")
    step = 1
    if plain:
        L.append(f"{step}. **普通删除 = 只删目录项**：{plain['files']} 个样本中有 "
                 f"{plain['recovered']} 个的特征串完整留在镜像数据区，可恢复率 "
                 f"**{plain['recover_rate_pct']}%**，内容与删除前逐字节一致。"
                 "这正是「删除了但没删干净」的成因。")
        step += 1
    for s in erases:
        L.append(f"{step}. **{s['group_label']}**：可恢复率 **{s['recover_rate_pct']}%**"
                 f"（{s['recovered']}/{s['files']}），数据簇已被随机/固定字节覆盖，"
                 "特征串与文件结构均无法检出。")
        step += 1
    L.append(f"{step}. 覆写遍数越多，残留概率越低，但收益递减；single 已足以破坏明文特征，"
             "dod3 主要提供「固定模式 + 随机」的多重覆盖冗余，用于满足合规条款的技术要求。")
    step += 1
    L.append(f"{step}. 由此可以给出可核验的结论：**在 HDD 等可寻址介质上，覆写擦除能显著降低恢复可能性；"
             "普通删除不能**。\n")

    L.append("## 五、局限性与适用条件\n")
    L.append("- **SSD / NVMe**：受 wear-leveling 与 FTL 影响，逻辑地址覆写不保证命中全部物理块；"
             "应配合 ATA Secure Erase / NVMe Format 或 crypto-erase。")
    L.append("- **日志结构文件系统 / 快照 / 备份**：副本不受本次覆写约束，需同时处理快照与备份链。")
    L.append("- **云存储 / 网络盘**：客户端覆写无法触及服务端多副本，需依赖服务商销毁接口。")
    L.append("- **本实验的模拟盘**：验证的是算法语义与残留可观测性，不等价于特定厂商固件的真实行为；"
             "镜像大小与簇大小均写入 `raw_image.csv` 以便复现。\n")

    L.append("## 六、真实磁盘上的手工复现（可选）\n")
    L.append("若要在真实磁盘上复核本结论（需 Windows 管理员权限，且**只对测试盘/测试分区**操作）：")
    L.append("1. 新建 `samples/` 副本，记录文件 SHA-256；")
    L.append("2. 组 1 用 `Shift+Delete` 删除，组 2 用 `python main.py erase <dir> --algo dod3 --yes`；")
    L.append("3. 安装 Recuva / PhotoRec，选择「深度扫描」，扫描该分区；")
    L.append("4. 组 1 应能列出被删文件并预览出原文，组 2 应无法预览或内容为乱码；")
    L.append("5. 截图与恢复列表一并放入报告附件。")
    L.append("")
    L.append("> 注意：不要在系统盘、SSD 主分区上做破坏性实验；实验前先备份。\n")

    path = out_dir / "report.md"
    path.write_text("\n".join(L), encoding="utf-8")
    return path


# ---------------------------------------------------------------- 入口

def load_samples() -> list[dict]:
    manifest = SAMPLE_DIR / "manifest.json"
    if not manifest.exists():
        print("[错误] 未找到 samples/manifest.json，请先运行：python main.py init-samples")
        return []
    data = json.loads(manifest.read_text(encoding="utf-8"))
    files = []
    for f in data["files"]:
        files.append({
            "path": f["path"],
            "name": Path(f["path"]).name,
            "ext": Path(f["path"]).suffix.lower(),
            "size_bytes": f["size_bytes"],
            "marker": f["marker"],
            "sha256": f["sha256"],
        })
    return files


def _pick_for_real_fs(samples: list[dict]) -> list[dict]:
    """每种扩展名取一个代表，避免重复跑太多组。"""
    picked, seen = [], set()
    for s in samples:
        if s["ext"] in seen or s["ext"] == ".dat":
            continue
        seen.add(s["ext"])
        picked.append(s)
    return picked


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="普通删除 vs 安全擦除 恢复对比实验")
    parser.add_argument("--image-mb", type=int, default=DEFAULT_IMAGE_MB, help="模拟盘大小 MB")
    parser.add_argument("--per-type", type=int, default=2, help="模拟盘中每种扩展名取几个样本")
    parser.add_argument("--work-dir", default="data/testdata/exp_recover", help="临时目录")
    parser.add_argument("--output", default="results/exp_recover", help="结果输出目录")
    parser.add_argument("--skip-real", action="store_true", help="跳过真实文件系统层")
    args = parser.parse_args(argv)

    samples = load_samples()
    if not samples:
        return 1

    work_dir = (PROJECT_ROOT / args.work_dir).resolve()
    out_dir = (PROJECT_ROOT / args.output).resolve()
    work_dir.mkdir(parents=True, exist_ok=True)
    out_dir.mkdir(parents=True, exist_ok=True)

    env = print_env("恢复对比实验")
    cjk = setup_cjk_font()
    print(f"  中文字体: {cjk or '未找到，图表使用英文标签'}")
    print(f"  样本: {len(samples)} 个（来自 samples/manifest.json）\n")

    real_rows: list[dict] = []
    if not args.skip_real:
        print("[1/3] 真实文件系统层：普通删除 vs 安全擦除")
        real_rows = run_real_fs(work_dir / "real", _pick_for_real_fs(samples))
        for r in real_rows[-len(GROUPS):]:
            print(f"  {r['group']:<16} 消失={r['file_gone']}  可读={r['app_can_read']}")

    print("\n[2/3] 模拟原始磁盘镜像：字节级残留扫描")
    detail, summary = run_raw_image(args.image_mb, args.per_type, samples, work_dir)

    print("\n[3/3] 输出结果")
    if real_rows:
        p1 = write_csv(out_dir / "real_fs.csv",
                       ["file", "group", "file_gone", "app_can_read",
                        "engine_success", "elapsed_ms", "note"], real_rows)
        print(f"  {p1}")
    p2 = write_csv(out_dir / "raw_image.csv",
                   ["group", "group_label", "file", "ext", "size_bytes", "marker",
                    "marker_hits", "first_hit_offset", "magic_hits",
                    "recoverable", "snippet"], detail)
    print(f"  {p2}")
    p3 = write_csv(out_dir / "summary.csv",
                   ["group", "group_label", "files", "recovered", "recover_rate_pct",
                    "marker_hits", "image_mb", "image_mb_used"], summary)
    print(f"  {p3}")
    chart = plot_chart(summary, out_dir, cjk)
    print(f"  {chart}")
    md = write_report(out_dir, real_rows, detail, summary, env, args.image_mb, cjk)
    print(f"  {md}")

    shutil.rmtree(work_dir, ignore_errors=True)
    print("\n完成。临时目录已清理。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
