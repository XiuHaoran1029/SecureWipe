"""配置加载与路径白名单校验（A 维护）。"""

from __future__ import annotations

import json
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = PROJECT_ROOT / "config.json"


class AppConfig:
    def __init__(self, raw: dict):
        self.whitelist_roots: list[Path] = [
            (PROJECT_ROOT / p).resolve() if not Path(p).is_absolute() else Path(p).resolve()
            for p in raw.get("whitelist_roots", [])
        ]
        self.deny_paths: list[Path] = [Path(p).resolve() for p in raw.get("deny_paths", [])]
        self.operator_default: str = raw.get("operator_default", "operator")
        self.data_dir: Path = self._abs(raw.get("data_dir", "./data"))
        self.destroy_record_file: Path = self._abs(raw.get("destroy_record_file", "./data/destroy_records.json"))
        self.audit_log_file: Path = self._abs(raw.get("audit_log_file", "./data/audit.log"))
        self.overwrite_chunk_size: int = int(raw.get("overwrite_chunk_size", 1024 * 1024))
        self.max_file_size_mb: int = int(raw.get("max_file_size_mb", 4096))

    @staticmethod
    def _abs(p: str) -> Path:
        path = Path(p)
        return path.resolve() if path.is_absolute() else (PROJECT_ROOT / path).resolve()


def load_config(path: Path | None = None) -> AppConfig:
    cfg_path = path or CONFIG_PATH
    with open(cfg_path, "r", encoding="utf-8") as f:
        return AppConfig(json.load(f))


def is_path_allowed(target: Path, config: AppConfig | None = None) -> bool:
    """校验目标路径是否在白名单内且不在拒绝列表内。

    规则：
    1. 目标必须位于 whitelist_roots 之一之下（或等于其本身）；
    2. 目标不得位于 deny_paths 之下；
    3. 目标不得是文件系统根目录。
    """
    cfg = config or load_config()
    resolved = target.resolve()

    # 规则 3：拒绝盘符根 / 文件系统根
    if resolved == resolved.anchor or resolved.parent == resolved:
        return False

    # 规则 2：拒绝列表
    for deny in cfg.deny_paths:
        try:
            resolved.relative_to(deny)
            return False
        except ValueError:
            continue

    # 规则 1：白名单
    for root in cfg.whitelist_roots:
        try:
            resolved.relative_to(root)
            return True
        except ValueError:
            continue

    return False
