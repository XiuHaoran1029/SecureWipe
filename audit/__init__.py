"""审计日志 —— 成员 C 负责实现。

当前为 MOCK/简化实现：JSONL 追加写 + 基础查询/导出，已可用。

>>> 成员 C 可按需完善：并发安全、日志轮转、CSV 导出细节、签名验真等。
>>> 保留 log_event / query_events / export_log 签名不变。
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

from app.config import load_config
from app.models import AuditEvent


def log_event(event: AuditEvent) -> None:
    """追加写入审计日志（JSONL，每行一条）。"""
    cfg = load_config()
    log_file = cfg.audit_log_file
    log_file.parent.mkdir(parents=True, exist_ok=True)
    with open(log_file, "a", encoding="utf-8") as f:
        f.write(event.model_dump_json() + "\n")


def query_events(
    action: str | None = None,
    operator: str | None = None,
    limit: int = 200,
) -> list[AuditEvent]:
    """查询审计事件，按时间倒序返回。"""
    cfg = load_config()
    log_file = cfg.audit_log_file
    if not log_file.exists():
        return []

    events: list[AuditEvent] = []
    with open(log_file, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                ev = AuditEvent.model_validate_json(line)
            except Exception:
                continue  # 跳过损坏行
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
