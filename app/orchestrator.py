"""业务编排（A 维护）：扫描 → 确认 → 擦除 → 销毁证明 → 审计。

CLI 与 FastAPI 均通过本模块驱动业务，保证两条入口行为一致。
"""

from __future__ import annotations

import hashlib
import secrets
from datetime import datetime
from pathlib import Path

from audit import log_event
from app.config import is_path_allowed, load_config
from app.models import (
    AlgoType,
    AuditEvent,
    DestroyRecord,
    ScanItem,
    ScanResult,
    VerifyResult,
)
from eraser import erase_file
from proof import create_record, load_records, verify_records
from proof import export_records as proof_export

# 敏感扩展名标记（F8，D 可扩展规则）
HIGH_RISK_EXTS = {
    ".docx", ".xlsx", ".pptx", ".doc", ".xls", ".ppt",
    ".pdf", ".zip", ".rar", ".7z", ".kdbx", ".pem", ".key",
}


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _make_confirm_token(root: str, count: int) -> str:
    nonce = secrets.token_hex(8)
    raw = f"{root}|{count}|{nonce}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def scan_paths(root: str | Path, recursive: bool = True) -> ScanResult:
    """扫描目标目录/文件，返回文件清单 + 二次确认令牌。

    白名单外路径抛 PermissionError。
    """
    cfg = load_config()
    target = Path(root).resolve()

    if not is_path_allowed(target, cfg):
        log_event(AuditEvent(
            timestamp=_now(), operator=cfg.operator_default,
            action="scan", target=str(target), result="denied",
            detail="路径不在白名单内",
        ))
        raise PermissionError(f"路径不在白名单内，拒绝访问: {target}")

    if not target.exists():
        raise FileNotFoundError(f"路径不存在: {target}")

    items: list[ScanItem] = []
    if target.is_file():
        candidates = [target]
    elif recursive:
        candidates = sorted(p for p in target.rglob("*") if p.is_file())
    else:
        candidates = sorted(p for p in target.iterdir() if p.is_file())

    total_size = 0
    for p in candidates:
        try:
            size = p.stat().st_size
        except OSError:
            continue
        ext = p.suffix.lower()
        items.append(ScanItem(
            path=str(p),
            size_bytes=size,
            ext=ext,
            risk_level="high" if ext in HIGH_RISK_EXTS else "normal",
        ))
        total_size += size

    token = _make_confirm_token(str(target), len(items))
    log_event(AuditEvent(
        timestamp=_now(), operator=cfg.operator_default,
        action="scan", target=str(target), result="success",
        detail=f"发现 {len(items)} 个文件",
    ))
    return ScanResult(
        root=str(target), files=items,
        total_size=total_size, confirm_token=token,
    )


def erase_targets(
    scan: ScanResult,
    algo: AlgoType,
    rounds: int,
    operator: str,
    confirm_token: str,
    on_file_done=None,
) -> list[DestroyRecord]:
    """二次确认后批量擦除：eraser → proof → audit。

    confirm_token 必须与 scan 返回值一致，否则拒绝执行。
    on_file_done: 可选回调 (index, total, EraseResult) 用于进度上报。
    """
    if confirm_token != scan.confirm_token:
        log_event(AuditEvent(
            timestamp=_now(), operator=operator,
            action="erase", target=scan.root, result="denied",
            detail="确认令牌无效",
        ))
        raise PermissionError("确认令牌无效，拒绝执行擦除（请重新扫描）")

    if not scan.files:
        return []

    records: list[DestroyRecord] = []
    total = len(scan.files)

    for idx, item in enumerate(scan.files):
        result = erase_file(item.path, algo=algo, rounds=rounds)
        record = create_record(result, operator=operator)
        records.append(record)

        log_event(AuditEvent(
            timestamp=_now(), operator=operator,
            action="erase", target=item.path,
            result="success" if result.success else "failure",
            detail=result.error,
        ))

        if on_file_done:
            on_file_done(idx + 1, total, result)

    return records


def run_verify(record_file: Path | None = None) -> VerifyResult:
    """校验销毁记录哈希链。"""
    records = load_records(record_file)
    result = verify_records(records)
    log_event(AuditEvent(
        timestamp=_now(), operator=load_config().operator_default,
        action="verify", target=str(record_file or load_config().destroy_record_file),
        result="success" if result.valid else "failure",
        detail=result.detail,
    ))
    return result


def run_export(fmt: str, output: Path) -> Path:
    """导出销毁记录报告。"""
    records = load_records()
    path = proof_export(records, fmt, output)
    log_event(AuditEvent(
        timestamp=_now(), operator=load_config().operator_default,
        action="export", target=str(path), result="success",
        detail=f"导出 {len(records)} 条记录，格式 {fmt}",
    ))
    return path
