"""FastAPI 后端（A 维护）。

路由契约见 interfaces.md §5。
启动：python main.py serve  或  uvicorn app.api.server:app --port 8000
"""

from __future__ import annotations

import threading
import uuid
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from app.models import (
    AlgoType,
    DestroyRecord,
    ScanResult,
    TaskStatus,
    VerifyResult,
)
from app.orchestrator import erase_targets, run_export, run_verify, scan_paths

app = FastAPI(
    title="安全擦除与销毁验证工具",
    version="0.1.0",
    description="面向敏感文件的安全擦除、销毁证明与审计（课程项目原型）",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ============ 异步任务表（进程内存，课程原型够用） ============
_tasks: dict[str, TaskStatus] = {}
_tasks_lock = threading.Lock()

# ============ 扫描结果表：token → ScanResult（服务端持有，防伪造） ============
_scans: dict[str, ScanResult] = {}
_scans_lock = threading.Lock()
# token 有效期（秒）：超时需重新扫描
_SCAN_TOKEN_TTL = 30 * 60
_scan_created: dict[str, float] = {}


def _get_task(task_id: str) -> TaskStatus:
    with _tasks_lock:
        task = _tasks.get(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail=f"任务不存在: {task_id}")
    return task


# ==================== 路由 ====================

@app.get("/api/health")
def health():
    return {"status": "ok", "version": "0.1.0"}


@app.get("/api/algorithms")
def algorithms():
    from eraser import supported_algorithms
    return supported_algorithms()


@app.post("/api/scan", response_model=ScanResult)
def api_scan(payload: dict):
    path = payload.get("path")
    if not path:
        raise HTTPException(status_code=422, detail="缺少 path 字段")
    recursive = bool(payload.get("recursive", True))
    try:
        result = scan_paths(path, recursive=recursive)
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=str(e))
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))

    # 服务端持有扫描结果，擦除时按 token 取回（P1/P5 修复）
    import time as _time
    with _scans_lock:
        _scans[result.confirm_token] = result
        _scan_created[result.confirm_token] = _time.monotonic()
    return result


@app.post("/api/erase")
def api_erase(payload: dict):
    """异步执行擦除，立即返回 task_id，前端轮询 /api/tasks/{id}。"""
    required = {"confirm_token", "algo", "operator", "paths"}
    missing = required - set(payload)
    if missing:
        raise HTTPException(status_code=422, detail=f"缺少字段: {', '.join(sorted(missing))}")

    try:
        algo = AlgoType(payload["algo"])
    except ValueError:
        raise HTTPException(status_code=422, detail=f"未知算法: {payload['algo']}")

    rounds = int(payload.get("rounds", 3))
    operator = str(payload["operator"])
    confirm_token = str(payload["confirm_token"])
    paths = payload["paths"]
    if not isinstance(paths, list) or not paths:
        raise HTTPException(status_code=422, detail="paths 必须是非空数组")

    # ===== P1/P5 修复：按 token 取回服务端持有的扫描结果，不信任客户端 paths =====
    import time as _time
    with _scans_lock:
        scan = _scans.get(confirm_token)
        created = _scan_created.get(confirm_token, 0)
        if scan is None:
            raise HTTPException(status_code=403, detail="确认令牌无效或已过期，请重新扫描")
        if _time.monotonic() - created > _SCAN_TOKEN_TTL:
            _scans.pop(confirm_token, None)
            _scan_created.pop(confirm_token, None)
            raise HTTPException(status_code=403, detail="确认令牌已过期，请重新扫描")
        # 令牌一次性：取出即失效
        _scans.pop(confirm_token, None)
        _scan_created.pop(confirm_token, None)

    scanned_paths = {item.path for item in scan.files}
    requested = {str(p) for p in paths}
    if not requested.issubset(scanned_paths):
        raise HTTPException(
            status_code=403,
            detail="请求的文件不在本次扫描清单内，请重新扫描后再试",
        )
    # 以服务端扫描清单为准，仅保留客户端选中的子集
    from app.models import ScanResult as SR
    selected = [item for item in scan.files if item.path in requested]
    scan = SR(
        root=scan.root, files=selected,
        total_size=sum(i.size_bytes for i in selected),
        confirm_token=scan.confirm_token,
    )

    task_id = uuid.uuid4().hex[:12]
    task = TaskStatus(task_id=task_id, state="pending")
    with _tasks_lock:
        _tasks[task_id] = task

    def _run():
        with _tasks_lock:
            task.state = "running"

        def on_done(idx, total, result):
            with _tasks_lock:
                task.progress = idx / total
                task.current_file = result.path
                task.results.append(result)

        try:
            records = erase_targets(
                scan, algo=algo, rounds=rounds,
                operator=operator, confirm_token=confirm_token,
                on_file_done=on_done,
            )
            with _tasks_lock:
                task.records = records
                task.state = "done"
                task.progress = 1.0
        except PermissionError as e:
            with _tasks_lock:
                task.state = "failed"
                task.progress = 1.0
                task.error = str(e)
        except Exception as e:
            with _tasks_lock:
                task.state = "failed"
                task.error = str(e)

    threading.Thread(target=_run, daemon=True).start()
    return {"task_id": task_id}


@app.get("/api/tasks/{task_id}", response_model=TaskStatus)
def api_task(task_id: str):
    return _get_task(task_id)


@app.get("/api/records", response_model=list[DestroyRecord])
def api_records():
    from proof import load_records
    return load_records()


@app.get("/api/records/export")
def api_records_export(format: str = Query("json", pattern="^(json|csv)$")):
    out_dir = Path("data")
    out_dir.mkdir(parents=True, exist_ok=True)
    output = out_dir / f"destroy_records_export.{format}"
    try:
        run_export(format, output)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    return FileResponse(
        output,
        media_type="application/octet-stream",
        filename=output.name,
    )


@app.post("/api/records/verify", response_model=VerifyResult)
def api_verify(payload: dict):
    if "record_file" in payload and payload["record_file"]:
        return run_verify(Path(payload["record_file"]))
    if "records" in payload and payload["records"]:
        from proof import verify_records
        try:
            records = [DestroyRecord.model_validate(r) for r in payload["records"]]
        except Exception as e:
            raise HTTPException(status_code=422, detail=f"记录格式错误: {e}")
        return verify_records(records)
    raise HTTPException(status_code=422, detail="需提供 record_file 或 records")


@app.get("/api/audit")
def api_audit(
    action: str | None = None,
    operator: str | None = None,
    limit: int = Query(200, ge=1, le=5000),
):
    from audit import query_events
    events = query_events(action=action, operator=operator, limit=limit)
    return [e.model_dump(mode="json") for e in events]


@app.get("/api/audit/export")
def api_audit_export(format: str = Query("jsonl", pattern="^(jsonl|csv)$")):
    from audit import export_log
    out_dir = Path("data")
    out_dir.mkdir(parents=True, exist_ok=True)
    output = out_dir / f"audit_export.{format}"
    try:
        export_log(output, fmt=format)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    return FileResponse(
        output,
        media_type="application/octet-stream",
        filename=output.name,
    )
