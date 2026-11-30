"""proof 模块专用配置读取 —— 独立于 app/（interfaces.md §7.2：proof 不得 import app）。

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
    """读取 config.json 原始 dict；文件缺失/损坏时返回空 dict（用默认值兜底）。"""
    try:
        return json.loads(get_config_path().read_text(encoding="utf-8-sig"))
    except Exception:
        return {}


def record_file_path() -> Path:
    """销毁记录库路径（默认 ./data/destroy_records.json）。"""
    raw = load_raw_config()
    return _abs(raw.get("destroy_record_file", "./data/destroy_records.json"))


def signing_key_path() -> Path:
    """本机签名私钥路径（默认 ./data/signing_key.pem）。"""
    raw = load_raw_config()
    data_dir = _abs(raw.get("data_dir", "./data"))
    return data_dir / "signing_key.pem"
