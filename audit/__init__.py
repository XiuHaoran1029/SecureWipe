"""审计日志 —— 成员 C 实现完成版。

功能（对应任务清单 C5）：
- log_event：JSONL 追加写，threading.Lock 保护（CLI/API 多线程并发安全）；
- query_events：按 action / operator 过滤，按时间倒序返回，limit 截断；
- export_log：导出 jsonl / csv（CSV 用 utf-8-sig，Excel 打开中文不乱码）。

注意：本模块不得 import app.config/app.orchestrator（interfaces.md §7.2），
配置读取见 audit/config.py；AuditEvent 数据类仍从 app.models 导入（全项目唯一来源）。
"""

from __future__ import annotations

import csv
import threading
from pathlib import Path

from app.models import AuditEvent

from .config import log_file_path

__all__ = ["log_event", "query_events", "export_log"]

# JSONL 追加写并发保护：写写互斥、读写也互斥（避免读到半行）
_LOG_LOCK = threading.Lock()


def log_event(event: AuditEvent) -> None:
    """追加写入审计日志（JSONL，每行一条）。"""
    log_file = log_file_path()
    line = event.model_dump_json()
    with _LOG_LOCK:
        log_file.parent.mkdir(parents=True, exist_ok=True)
        with open(log_file, "a", encoding="utf-8") as f:
            f.write(line + "\n")


def query_events(
    action: str | None = None,
    operator: str | None = None,
    limit: int = 200,
) -> list[AuditEvent]:
    """查询审计事件，按时间倒序返回。"""
    log_file = log_file_path()
    if not log_file.exists():
        return []

    events: list[AuditEvent] = []
    with _LOG_LOCK:
        with open(log_file, "r", encoding="utf-8-sig") as f:  # 兼容带 BOM 的日志文件
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    ev = AuditEvent.model_validate_json(line)
                except Exception:
                    continue  # 跳过损坏行，不让单条坏数据拖垮查询
                if action and ev.action != action:
                    continue
                if operator and ev.operator != operator:
                    continue
                events.append(ev)

    events.sort(key=lambda e: e.timestamp, reverse=True)
    return events[:limit]


def export_log(output: Path, fmt: str = "jsonl") -> Path:
    """导出审计日志，支持 jsonl / csv。"""
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    events = query_events(limit=10_000_000)  # 全量

    if fmt == "jsonl":
        with open(output, "w", encoding="utf-8") as f:
            for ev in reversed(events):  # 导出时恢复时间正序
                f.write(ev.model_dump_json() + "\n")
    elif fmt == "csv":
        fieldnames = ["timestamp", "operator", "action", "target", "result", "detail"]
        with open(output, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            for ev in reversed(events):
                writer.writerow({
                    "timestamp": ev.timestamp,
                    "operator": ev.operator,
                    "action": ev.action,
                    "target": ev.target,
                    "result": ev.result,
                    "detail": ev.detail or "",
                })
    else:
        raise ValueError(f"不支持的导出格式: {fmt}（可选 jsonl / csv）")

    return output
