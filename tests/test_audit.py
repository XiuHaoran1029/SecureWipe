"""审计日志单元测试 —— 成员 C，覆盖任务指南 C-T7 ~ C-T9。

运行：pytest tests/test_audit.py -v
"""

from __future__ import annotations

import csv
import json
from datetime import datetime, timedelta

import pytest

from app.models import AuditEvent
from audit import export_log, log_event, query_events


def _ev(action="erase", operator="C", target="samples/X.txt",
        result="success", detail=None, ts=None) -> AuditEvent:
    return AuditEvent(
        timestamp=ts or datetime.now().astimezone().isoformat(timespec="seconds"),
        operator=operator,
        action=action,
        target=target,
        result=result,
        detail=detail,
    )


@pytest.fixture()
def isolated_config(tmp_path, monkeypatch):
    """把配置指到临时目录，测试数据不污染真实 data/。"""
    cfg = tmp_path / "config.json"
    cfg.write_text(json.dumps({
        "data_dir": str(tmp_path / "data"),
        "destroy_record_file": str(tmp_path / "data" / "destroy_records.json"),
        "audit_log_file": str(tmp_path / "data" / "audit.log"),
    }, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setenv("SECUREWIPE_CONFIG", str(cfg))
    return tmp_path


# ---------- C-T7：log_event 后 query_events 可查到 ----------
def test_t7_log_then_query(isolated_config):
    log_event(_ev(action="erase", target="samples/X.txt"))
    events = query_events()
    assert len(events) == 1
    assert events[0].action == "erase"
    assert events[0].target == "samples/X.txt"


# ---------- C-T8：按 action 过滤正确 ----------
def test_t8_filter_by_action(isolated_config):
    base = datetime.now().astimezone()
    for i, act in enumerate(["scan", "erase", "scan", "verify", "erase"]):
        log_event(_ev(action=act, ts=(base + timedelta(seconds=i)).isoformat(timespec="seconds")))

    scans = query_events(action="scan")
    assert len(scans) == 2
    assert all(e.action == "scan" for e in scans)

    erases = query_events(action="erase")
    assert len(erases) == 2


def test_t8_filter_by_operator(isolated_config):
    base = datetime.now().astimezone()
    for i, op in enumerate(["C", "A", "C", "D"]):
        log_event(_ev(operator=op, ts=(base + timedelta(seconds=i)).isoformat(timespec="seconds")))
    events = query_events(operator="C")
    assert len(events) == 2
    assert all(e.operator == "C" for e in events)


def test_query_sorted_desc_and_limit(isolated_config):
    base = datetime.now().astimezone()
    for i in range(5):
        log_event(_ev(ts=(base + timedelta(seconds=i)).isoformat(timespec="seconds")))
    events = query_events(limit=3)
    assert len(events) == 3
    # 倒序：最新的在前
    ts_list = [e.timestamp for e in events]
    assert ts_list == sorted(ts_list, reverse=True)


# ---------- C-T9：export_log 导出 csv 行数正确 ----------
def test_t9_export_csv(isolated_config, tmp_path):
    base = datetime.now().astimezone()
    for i in range(4):
        log_event(_ev(action="erase", ts=(base + timedelta(seconds=i)).isoformat(timespec="seconds")))

    out = tmp_path / "out" / "audit.csv"
    export_log(out, fmt="csv")
    assert out.exists()

    with open(out, "r", encoding="utf-8-sig", newline="") as f:
        rows = list(csv.reader(f))
    assert rows[0] == ["timestamp", "operator", "action", "target", "result", "detail"]
    assert len(rows) - 1 == 4


def test_export_jsonl(isolated_config, tmp_path):
    base = datetime.now().astimezone()
    log_event(_ev(action="scan", ts=base.isoformat(timespec="seconds")))
    log_event(_ev(action="erase", ts=(base + timedelta(seconds=1)).isoformat(timespec="seconds")))
    out = export_log(tmp_path / "audit_export.jsonl", fmt="jsonl")
    lines = [json.loads(l) for l in out.read_text(encoding="utf-8").splitlines() if l.strip()]
    assert len(lines) == 2
    # 导出按时间正序：第一行是较早的 scan
    assert lines[0]["action"] == "scan"


def test_export_unknown_fmt_raises(isolated_config, tmp_path):
    with pytest.raises(ValueError):
        export_log(tmp_path / "x.txt", fmt="xml")


# ---------- 并发安全：多线程写日志不丢行 ----------
def test_concurrent_log_no_loss(isolated_config):
    import concurrent.futures

    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(lambda i: log_event(_ev(action="erase", target=f"f{i}.txt")), range(32)))
    events = query_events(limit=1000)
    assert len(events) == 32


# ---------- 空日志查询 ----------
def test_query_empty(isolated_config):
    assert query_events() == []
