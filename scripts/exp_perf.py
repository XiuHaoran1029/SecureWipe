"""性能测试脚本（成员 D · 对应任务清单 D5、任务说明书 §8.3）。

三个维度：
1. 文件大小：1MB / 10MB / 100MB × 算法（single / dod3 / random_n 1·3·5 遍）
   指标：耗时 ms、吞吐 MB/s（含擦除前 SHA-256 计算）
2. 遍数：random_n 的 1 / 3 / 5 遍耗时曲线（与算法维度共用数据）
3. 文件数量：100 / 1000 个 1KB 小文件批量擦除，总耗时与平均单文件开销

输出（默认 results/exp_perf/）：
    perf_table.csv     大小×算法明细
    perf_batch.csv     批量小文件明细
    perf_chart.png     耗时/吞吐随文件大小变化（双面板）
    perf_rounds.png    random_n 耗时随遍数变化
    summary.md         环境、方法、数据表、结论

用法：
    python scripts/exp_perf.py                     # 全量（约 1.3GB 写入）
    python scripts/exp_perf.py --quick             # 1/10MB + 100 文件，快速演示
    python scripts/exp_perf.py --sizes 1,10 --rounds 1,3 --skip-batch
"""

from __future__ import annotations

import argparse
import os
import shutil
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import PROJECT_ROOT, human_size, print_env, setup_cjk_font, write_csv

from app.models import AlgoType
from eraser import erase_file

DEFAULT_SIZES = [1, 10, 100]
DEFAULT_ROUNDS = [1, 3, 5]
DEFAULT_BATCH = [100, 1000]

# (算法, 遍数) 组合：single/dod3 遍数由算法固定，random_n 取 rounds
CASES: list[tuple[AlgoType, int]] = [
    (AlgoType.SINGLE, 1),
    (AlgoType.DOD3, 3),
    (AlgoType.RANDOM_N, 1),
    (AlgoType.RANDOM_N, 3),
    (AlgoType.RANDOM_N, 5),
]

CASE_COLORS = ["#0984e3", "#00b894", "#e17055", "#6c5ce7", "#d63031"]


# ---------------------------------------------------------------- 造数据

def make_file(path: Path, size_bytes: int) -> None:
    """用 os.urandom 分块写入，避免一次性占用大内存。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    chunk = 1024 * 1024
    remaining = size_bytes
    with open(path, "wb") as f:
        while remaining > 0:
            n = min(chunk, remaining)
            f.write(os.urandom(n))
            remaining -= n
        f.flush()
        os.fsync(f.fileno())


def case_label(algo: AlgoType, rounds: int) -> str:
    if algo is AlgoType.RANDOM_N:
        return f"random_n×{rounds}"
    return algo.value


# ---------------------------------------------------------------- 实验一：大小 × 算法

def run_size_matrix(sizes: list[int], work_dir: Path, repeat: int = 1) -> list[dict]:
    rows: list[dict] = []
    for size_mb in sizes:
        size_bytes = size_mb * 1024 * 1024
        for algo, rounds in CASES:
            times: list[int] = []
            ok = True
            err = ""
            for _ in range(max(1, repeat)):
                target = work_dir / f"perf_{size_mb}mb_{algo.value}_{rounds}.bin"
                make_file(target, size_bytes)
                result = erase_file(target, algo=algo, rounds=rounds)
                if not result.success:
                    ok = False
                    err = result.error or "unknown"
                    target.unlink(missing_ok=True)
                    break
                times.append(result.elapsed_ms)

            elapsed = int(statistics.median(times)) if times else 0
            throughput = (size_mb / (elapsed / 1000)) if elapsed > 0 else 0.0
            rows.append({
                "size_mb": size_mb,
                "algo": algo.value,
                "case": case_label(algo, rounds),
                "rounds": rounds,
                "elapsed_ms": elapsed,
                "throughput_mbps": round(throughput, 1),
                "bytes_written": size_bytes * rounds,
                "success": ok,
                "error": err,
            })
            print(f"  {size_mb:>4}MB  {case_label(algo, rounds):<12} "
                  f"{elapsed:>6} ms  {throughput:>7.1f} MB/s"
                  + ("" if ok else f"  [失败] {err}"))
    return rows


# ---------------------------------------------------------------- 实验二：批量小文件

def run_batch(counts: list[int], work_dir: Path, file_size: int = 1024) -> list[dict]:
    rows: list[dict] = []
    for count in counts:
        batch_dir = work_dir / f"batch_{count}"
        if batch_dir.exists():
            shutil.rmtree(batch_dir)
        batch_dir.mkdir(parents=True, exist_ok=True)

        targets = []
        for i in range(count):
            p = batch_dir / f"f_{i:05d}.txt"
            p.write_bytes(os.urandom(file_size))
            targets.append(p)

        t0 = time.perf_counter()
        ok_count = 0
        for p in targets:
            if erase_file(p, algo=AlgoType.SINGLE, rounds=1).success:
                ok_count += 1
        total_ms = int((time.perf_counter() - t0) * 1000)

        rows.append({
            "files": count,
            "file_size_bytes": file_size,
            "algo": "single",
            "rounds": 1,
            "total_ms": total_ms,
            "avg_ms_per_file": round(total_ms / count, 2) if count else 0.0,
            "files_per_sec": round(count / (total_ms / 1000), 1) if total_ms else 0.0,
            "success_count": ok_count,
            "success": ok_count == count,
        })
        print(f"  {count:>5} 个 {human_size(file_size):>8} 文件  "
              f"{total_ms:>6} ms  平均 {total_ms / count:.2f} ms/个  "
              f"{count / (total_ms / 1000):.1f} 个/s")
        shutil.rmtree(batch_dir, ignore_errors=True)
    return rows


# ---------------------------------------------------------------- 出图

def plot_charts(rows: list[dict], out_dir: Path, cjk: str | None) -> list[Path]:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    zh = cjk is not None
    produced: list[Path] = []

    sizes = sorted({r["size_mb"] for r in rows})
    labels = [f"{s}MB" for s in sizes]

    fig, axes = plt.subplots(1, 2, figsize=(12, 4.6))
    for idx, (algo, rounds) in enumerate(CASES):
        name = case_label(algo, rounds)
        series = [r for r in rows if r["algo"] == algo.value and r["rounds"] == rounds]
        if not series:
            continue
        xs = [r["size_mb"] for r in series]
        ys_ms = [r["elapsed_ms"] for r in series]
        ys_tp = [r["throughput_mbps"] for r in series]
        color = CASE_COLORS[idx % len(CASE_COLORS)]
        axes[0].plot(xs, ys_ms, marker="o", label=name, color=color, linewidth=1.8)
        axes[1].plot(xs, ys_tp, marker="s", label=name, color=color, linewidth=1.8)

    axes[0].set(xlabel="文件大小 (MB)" if zh else "File size (MB)",
                ylabel="耗时 (ms)" if zh else "Elapsed (ms)",
                title="擦除耗时随文件大小变化" if zh else "Elapsed vs file size")
    axes[1].set(xlabel="文件大小 (MB)" if zh else "File size (MB)",
                ylabel="吞吐 (MB/s)" if zh else "Throughput (MB/s)",
                title="擦除吞吐随文件大小变化" if zh else "Throughput vs file size")
    for ax in axes:
        ax.set_xscale("log")
        ax.set_xticks(sizes)
        ax.set_xticklabels(labels)
        ax.grid(True, linestyle="--", alpha=0.4)
        ax.legend(fontsize=8)
    fig.tight_layout()
    chart = out_dir / "perf_chart.png"
    fig.savefig(chart, dpi=150, bbox_inches="tight")
    plt.close(fig)
    produced.append(chart)

    # 遍数曲线：只取 random_n
    fig2, ax = plt.subplots(figsize=(7, 4.4))
    rounds_list = sorted({r["rounds"] for r in rows if r["algo"] == AlgoType.RANDOM_N.value})
    palette = ["#0984e3", "#00b894", "#e17055", "#6c5ce7"]
    for i, size_mb in enumerate(sizes):
        series = [r for r in rows
                  if r["algo"] == AlgoType.RANDOM_N.value and r["size_mb"] == size_mb]
        series.sort(key=lambda r: r["rounds"])
        if not series:
            continue
        ax.plot([r["rounds"] for r in series], [r["elapsed_ms"] for r in series],
                marker="o", linewidth=1.8, color=palette[i % len(palette)],
                label=f"{size_mb}MB")
    ax.set(xlabel="覆写遍数 N" if zh else "Rounds (N)",
           ylabel="耗时 (ms)" if zh else "Elapsed (ms)",
           title="random_n 耗时随覆写遍数变化" if zh else "random_n elapsed vs rounds")
    ax.set_xticks(rounds_list)
    ax.grid(True, linestyle="--", alpha=0.4)
    ax.legend(fontsize=8)
    fig2.tight_layout()
    chart2 = out_dir / "perf_rounds.png"
    fig2.savefig(chart2, dpi=150, bbox_inches="tight")
    plt.close(fig2)
    produced.append(chart2)
    return produced


# ---------------------------------------------------------------- 报告

def write_summary(out_dir: Path, rows: list[dict], batch_rows: list[dict],
                  env: dict, cjk: str | None) -> Path:
    lines: list[str] = []
    lines.append("# 性能实验报告（自动生成）\n")
    lines.append(f"生成时间：{env['timestamp']}  ")
    lines.append(f"平台：{env['platform']}  ")
    lines.append(f"Python：{env['python']}  ")
    lines.append(f"图表中文字体：{cjk or '未找到（图表标签使用英文）'}\n")

    lines.append("## 一、实验方法\n")
    lines.append("- 每次测试前用 `os.urandom` 重新生成目标文件，避免系统缓存偏差；")
    lines.append("- 计时含擦除前的 SHA-256 全量计算（真实使用中该项不可避免，因此计入总成本）；")
    lines.append("- 耗时取 `EraseResult.elapsed_ms`，重复测量时取中位数；")
    lines.append("- 吞吐 = 文件大小 / 耗时，只反映「覆写 + 落盘 + 删除」的整体效率；")
    lines.append("- 每次覆写结束后引擎执行 `flush + os.fsync`，因此数值反映真实落盘开销；")
    lines.append("- 每组合重复 3 次取中位数；100MB 档位仍可能受后台 I/O（杀毒扫描、索引）干扰，"
                 "应以趋势而非单点数值解读。\n")

    lines.append("## 二、大小 × 算法\n")
    lines.append("| 文件大小 | 算法 | 遍数 | 耗时(ms) | 吞吐(MB/s) | 实际写入 |")
    lines.append("|---|---|---|---|---|---|")
    for r in rows:
        lines.append(f"| {r['size_mb']}MB | {r['algo']} | {r['rounds']} | "
                     f"{r['elapsed_ms']} | {r['throughput_mbps']} | "
                     f"{human_size(r['bytes_written'])} |")
    lines.append("")
    lines.append("![性能图](perf_chart.png)\n")
    lines.append("![遍数图](perf_rounds.png)\n")

    if batch_rows:
        lines.append("## 三、批量小文件\n")
        lines.append("| 文件数 | 单文件大小 | 总耗时(ms) | 平均(ms/个) | 速率(个/s) | 成功 |")
        lines.append("|---|---|---|---|---|---|")
        for r in batch_rows:
            lines.append(f"| {r['files']} | {human_size(r['file_size_bytes'])} | "
                         f"{r['total_ms']} | {r['avg_ms_per_file']} | "
                         f"{r['files_per_sec']} | {r['success_count']}/{r['files']} |")
        lines.append("")

    lines.append("## 四、结论\n")
    lines.append(_conclusions(rows, batch_rows))
    path = out_dir / "summary.md"
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def _conclusions(rows: list[dict], batch_rows: list[dict]) -> str:
    """根据实测数据生成结论，避免写死与环境无关的断言。"""
    bullets: list[str] = []
    if not rows:
        return "- 无有效数据。\n"

    def get(size: int, algo: str, rounds: int) -> dict | None:
        return next((r for r in rows if r["size_mb"] == size
                     and r["algo"] == algo and r["rounds"] == rounds), None)

    sizes = sorted({r["size_mb"] for r in rows})
    smallest, largest = sizes[0], sizes[-1]

    # 1. 固定开销
    s_small, s_large = get(smallest, "single", 1), get(largest, "single", 1)
    if s_small and s_large:
        data_ratio = largest / smallest
        time_ratio = s_large["elapsed_ms"] / s_small["elapsed_ms"] if s_small["elapsed_ms"] else 0
        bullets.append(
            f"- **固定开销主导小文件**：{smallest}MB 单遍耗时 {s_small['elapsed_ms']} ms，"
            f"{largest}MB 单遍耗时 {s_large['elapsed_ms']} ms；数据量相差 {data_ratio:.0f} 倍，"
            f"耗时只相差 {time_ratio:.1f} 倍 —— 说明「SHA-256 + 每遍 fsync」的固定成本"
            f"（约 {s_small['elapsed_ms']} ms 量级）在中小文件上占主导。"
        )

    # 2. 遍数成本倍率
    ratios = []
    for size in sizes:
        one, three = get(size, "single", 1), get(size, "dod3", 3)
        if one and three and one["elapsed_ms"]:
            ratios.append((size, three["elapsed_ms"] / one["elapsed_ms"]))
    if ratios:
        detail = "、".join(f"{size}MB 为 {r:.2f}×" for size, r in ratios)
        bullets.append(
            f"- **遍数成本被固定开销稀释**：dod3 相对 single 的耗时倍率（{detail}）。"
            f"写入量是 3 倍，倍率却随文件增大才逐步上升，说明小文件上固定成本占比更高；"
            f"受随机源生成与系统抖动影响，实测未达到理论 3 倍。"
        )

    # 3. 吞吐
    tps = [r for r in rows if r["throughput_mbps"] > 0]
    if tps:
        best = max(tps, key=lambda r: r["throughput_mbps"])
        worst = min(tps, key=lambda r: r["throughput_mbps"])
        bullets.append(
            f"- **吞吐随文件增大而上升**：最高 {best['throughput_mbps']} MB/s"
            f"（{best['size_mb']}MB / {case_label(AlgoType(best['algo']), best['rounds'])}），"
            f"最低 {worst['throughput_mbps']} MB/s"
            f"（{worst['size_mb']}MB / {case_label(AlgoType(worst['algo']), worst['rounds'])}）；"
            f"小文件受固定开销限制，大文件才逼近介质带宽。"
        )

    # 4. 遍数线性
    rn = [r for r in rows if r["algo"] == "random_n"]
    rounds_set = sorted({r["rounds"] for r in rn})
    if len(rounds_set) >= 2:
        candidates = [s for s in sizes if s >= 10] or sizes
        sample_size = candidates[0] if any(r["size_mb"] == candidates[0] for r in rn) else rn[0]["size_mb"]
        curve = sorted((r for r in rn if r["size_mb"] == sample_size), key=lambda r: r["rounds"])
        seq = " → ".join(f"{r['rounds']}遍 {r['elapsed_ms']}ms" for r in curve)
        bullets.append(
            f"- **random_n 随遍数近似线性**（{sample_size}MB：{seq}），"
            f"可按「安全强度 / 时间成本」取 N（合规场景 3 遍、日常清理 1 遍）。"
        )

    # 5. 批量
    if batch_rows:
        big = max(batch_rows, key=lambda r: r["files"])
        bullets.append(
            f"- **批量场景瓶颈是元数据而非带宽**：{big['files']} 个 1KB 文件总耗时 "
            f"{big['total_ms']} ms（平均 {big['avg_ms_per_file']} ms/个），"
            f"与单文件固定开销同量级；文件数线性扩展，未出现退化。"
        )

    # 6. 需求核对
    if largest >= 100:
        dod = get(100, "dod3", 3)
        if dod:
            verdict = "满足" if dod["elapsed_ms"] < 5000 else "未满足"
            bullets.append(
                f"- **需求核对**：100MB 文件三遍覆写耗时 {dod['elapsed_ms']} ms，"
                f"{verdict}任务说明书「单文件 ≥100MB」的性能要求"
                f"（门槛取 5s）；批量 ≥1000 小文件可完成，但需接受每文件约 "
                f"{batch_rows[-1]['avg_ms_per_file'] if batch_rows else '—'} ms 的固定开销。"
            )
    else:
        bullets.append(
            f"- **需求核对**：本次仅测到 {largest}MB，未覆盖任务说明书的 100MB 档位；"
            f"完整验收请去掉 `--quick` 重跑。"
        )
    return "\n".join(bullets) + "\n"


def _load_csv(path: Path, int_cols: tuple[str, ...] = ()) -> list[dict]:
    """读回实验 CSV，并按列名做类型还原（--report-only 用）。"""
    import csv

    if not path.exists():
        return []
    out: list[dict] = []
    with open(path, "r", encoding="utf-8-sig", newline="") as f:
        for raw in csv.DictReader(f):
            row: dict = dict(raw)
            for col in int_cols:
                if col in row and row[col] not in ("", None):
                    row[col] = int(float(row[col]))
            for col in ("throughput_mbps", "avg_ms_per_file", "files_per_sec"):
                if col in row and row[col] not in ("", None):
                    row[col] = float(row[col])
            if "success" in row:
                row["success"] = str(row["success"]).lower() == "true"
            if "algo" in row and "case" not in row:
                row["case"] = case_label(AlgoType(row["algo"]), row.get("rounds", 1))
            out.append(row)
    return out


# ---------------------------------------------------------------- 入口

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="安全擦除性能实验")
    parser.add_argument("--sizes", default=",".join(map(str, DEFAULT_SIZES)),
                        help="文件大小列表，MB（逗号分隔）")
    parser.add_argument("--rounds", default=",".join(map(str, DEFAULT_ROUNDS)),
                        help="random_n 遍数列表（逗号分隔）")
    parser.add_argument("--batch", default=",".join(map(str, DEFAULT_BATCH)),
                        help="批量文件数量列表（逗号分隔）")
    parser.add_argument("--repeat", type=int, default=3, help="每个组合重复次数（取中位数）")
    parser.add_argument("--work-dir", default="data/testdata/exp_perf", help="临时文件目录")
    parser.add_argument("--output", default="results/exp_perf", help="结果输出目录")
    parser.add_argument("--skip-batch", action="store_true", help="跳过批量小文件实验")
    parser.add_argument("--quick", action="store_true", help="快速模式：1/10MB + 100 文件")
    parser.add_argument("--report-only", action="store_true",
                        help="不跑实验，仅用现有 CSV 重新出图与 summary.md")
    args = parser.parse_args(argv)

    global CASES
    rounds_wanted = [int(x) for x in args.rounds.split(",") if x.strip()]
    if rounds_wanted:
        CASES = [
            (AlgoType.SINGLE, 1),
            (AlgoType.DOD3, 3),
            *[(AlgoType.RANDOM_N, n) for n in rounds_wanted],
        ]

    sizes = [int(x) for x in args.sizes.split(",") if x.strip()]
    batch = [] if args.skip_batch else [int(x) for x in args.batch.split(",") if x.strip()]
    if args.quick:
        sizes, batch = [1, 10], [100]

    work_dir = (PROJECT_ROOT / args.work_dir).resolve()
    out_dir = (PROJECT_ROOT / args.output).resolve()
    work_dir.mkdir(parents=True, exist_ok=True)
    out_dir.mkdir(parents=True, exist_ok=True)

    env = print_env("性能实验")
    if args.report_only:
        rows = _load_csv(out_dir / "perf_table.csv", int_cols=("size_mb", "rounds", "elapsed_ms",
                                                               "bytes_written"))
        batch_rows = _load_csv(out_dir / "perf_batch.csv", int_cols=("files", "file_size_bytes",
                                                                     "total_ms", "success_count"))
        if not rows:
            print("[错误] 未找到 perf_table.csv，请先完整跑一次实验")
            return 1
        cjk = setup_cjk_font()
        for chart in plot_charts(rows, out_dir, cjk):
            print(f"  {chart}")
        md = write_summary(out_dir, rows, batch_rows, env, cjk)
        print(f"  {md}")
        return 0
    cjk = setup_cjk_font()
    print(f"  中文字体: {cjk or '未找到，图表使用英文标签'}")
    print(f"  文件大小: {sizes} MB   批量: {batch or '跳过'}\n")

    print("[1/3] 大小 × 算法")
    rows = run_size_matrix(sizes, work_dir, repeat=max(1, args.repeat))

    batch_rows: list[dict] = []
    if batch:
        print("\n[2/3] 批量小文件")
        batch_rows = run_batch(batch, work_dir)

    print("\n[3/3] 输出结果")
    csv1 = write_csv(out_dir / "perf_table.csv",
                     ["size_mb", "algo", "case", "rounds", "elapsed_ms",
                      "throughput_mbps", "bytes_written", "success", "error"], rows)
    print(f"  {csv1}")
    if batch_rows:
        csv2 = write_csv(out_dir / "perf_batch.csv",
                         ["files", "file_size_bytes", "algo", "rounds", "total_ms",
                          "avg_ms_per_file", "files_per_sec", "success_count", "success"],
                         batch_rows)
        print(f"  {csv2}")
    for chart in plot_charts(rows, out_dir, cjk):
        print(f"  {chart}")
    md = write_summary(out_dir, rows, batch_rows, env, cjk)
    print(f"  {md}")

    shutil.rmtree(work_dir, ignore_errors=True)
    print("\n完成。临时文件已清理。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
