"""实验脚本公共工具（成员 D）。

只做三件事：
1. 把项目根加入 sys.path，保证 `python scripts/xxx.py` 与 `python -m scripts.xxx` 都能跑；
2. matplotlib 中文字体设置（Windows 常见字体自动探测，失败降级英文标签）；
3. CSV / 时间 / 体积格式化等小工具。
"""

from __future__ import annotations

import csv
import platform
import sys
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

CJK_FONT_CANDIDATES = [
    "Microsoft YaHei", "SimHei", "Noto Sans CJK SC",
    "Source Han Sans SC", "PingFang SC", "WenQuanYi Zen Hei",
]


def setup_cjk_font() -> str | None:
    """为 matplotlib 配置中文字体，返回实际使用的字体名；无可用字体返回 None。

    无中文字体时不强行设置，调用方可据此退回英文标签，避免图上出现方块。
    """
    try:
        from matplotlib import font_manager
        import matplotlib
    except ImportError:  # pragma: no cover - 未安装 matplotlib 时脚本会提前报错
        return None

    available = {f.name for f in font_manager.fontManager.ttflist}
    for name in CJK_FONT_CANDIDATES:
        if name in available:
            matplotlib.rcParams["font.sans-serif"] = [name, "DejaVu Sans"]
            matplotlib.rcParams["axes.unicode_minus"] = False
            return name
    return None


def human_size(n: float) -> str:
    """1536 -> '1.5 KB'。"""
    for unit in ("B", "KB", "MB", "GB"):
        if abs(n) < 1024:
            return f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} TB"


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def write_csv(path: Path, fieldnames: list[str], rows: list[dict]) -> Path:
    """写 CSV（utf-8-sig，Excel 打开中文不乱码）。"""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in fieldnames})
    return path


def env_info() -> dict[str, str]:
    """实验环境信息（报告中「可复现性」一节直接引用）。"""
    import matplotlib

    return {
        "timestamp": now_iso(),
        "platform": platform.platform(),
        "machine": platform.machine(),
        "python": platform.python_version(),
        "matplotlib": matplotlib.__version__,
        "cwd": str(Path.cwd()),
    }


def print_env(title: str) -> dict[str, str]:
    info = env_info()
    print(f"== {title} ==")
    for k, v in info.items():
        print(f"  {k}: {v}")
    return info
