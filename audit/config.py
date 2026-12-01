"""audit 模块专用配置读取 —— 独立于 app/（interfaces.md §7.2：audit 不得 import app）。

支持环境变量 SECUREWIPE_CONFIG 指定自定义 config.json（供单元测试隔离数据目录）。
"""

from __future__ import annotations

import json
import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "config.json"


def get_config_path() -> Path:
    """返回生效的 config.json 路径（环境变量优先）。"""
    env = os.environ.get("SECUREWIPE_CONFIG")
    return Path(env) if env else DEFAULT_CONFIG_PATH


def _abs(p: str) -> Path:
    path = Path(p)
    return path.resolve() if path.is_absolute() else (PROJECT_ROOT / path).resolve()


def load_raw_config() -> dict:
    """读取 config.json 原始 dict；文件缺失/损坏时返回空 dict（用默认值兜底）。

    用 utf-8-sig 兼容带 BOM 的文件（Windows 工具编辑后常见，与 proof 侧 A 的修复保持一致）。
    """
    try:
        return json.loads(get_config_path().read_text(encoding="utf-8-sig"))
    except Exception:
        return {}


def log_file_path() -> Path:
    """审计日志路径（默认 ./data/audit.log，JSONL 格式）。"""
    raw = load_raw_config()
    return _abs(raw.get("audit_log_file", "./data/audit.log"))
