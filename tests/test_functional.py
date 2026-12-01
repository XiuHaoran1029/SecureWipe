"""成员 D 功能测试（对应任务清单 D6、任务说明书 §8.1 T1–T5）。

覆盖：
    T1 擦除单个小文本文件 → 文件消失、销毁记录生成、sha256 与原内容一致
    T2 擦除混合类型目录（txt/jpg/docx/zip/csv）→ 全部成功、记录逐条入链
    T3 白名单外路径 → 拒绝执行（PermissionError / HTTP 403）
    T4 擦除前取消确认（令牌不匹配）→ 无任何文件被修改，审计留痕
    T5 销毁证明校验 → 未篡改通过；篡改字段 / 删除中间记录均被检出并定位
    附加：样本生成脚本可用性、CLI init-samples、FastAPI 端到端（httpx 缺失时跳过）

隔离策略：
    - 擦除动作发生在项目白名单目录 data/testdata/ 下的临时子目录（app.config 读项目 config.json）；
    - 销毁记录与审计日志通过环境变量 SECUREWIPE_CONFIG 指向 tmp_path，不污染 data/。

运行：pytest tests/test_functional.py -v
"""

from __future__ import annotations

import hashlib
import json
import sys
import time
import uuid
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.models import AlgoType, EraseResult  # noqa: E402
from app.orchestrator import erase_targets, scan_paths  # noqa: E402
from audit import query_events  # noqa: E402
from proof import create_record, load_records, verify_records  # noqa: E402

# 白名单目录：app/config.py 读项目 config.json，只允许 samples/ 与 data/testdata/
TESTDATA_ROOT = PROJECT_ROOT / "data" / "testdata"


# ---------------------------------------------------------------- 夹具

@pytest.fixture()
def sandbox(tmp_path, monkeypatch):
    """独立的数据目录 + 独立的擦除工作目录。"""
    cfg = {
        "whitelist_roots": ["./samples", "./data/testdata"],
        "deny_paths": [],
        "operator_default": "tester",
        "data_dir": str(tmp_path),
        "destroy_record_file": str(tmp_path / "destroy_records.json"),
        "audit_log_file": str(tmp_path / "audit.log"),
        "overwrite_chunk_size": 65536,
    }
    cfg_path = tmp_path / "config.json"
    cfg_path.write_text(json.dumps(cfg, ensure_ascii=False), encoding="utf-8")
    # proof / audit 读该环境变量定位记录库与日志；app.config 仍读项目 config.json（白名单不变）
    monkeypatch.setenv("SECUREWIPE_CONFIG", str(cfg_path))

    work = TESTDATA_ROOT / f"_ft_{uuid.uuid4().hex[:8]}"
    work.mkdir(parents=True, exist_ok=True)
    yield work
    import shutil
    shutil.rmtree(work, ignore_errors=True)


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _write(path: Path, data: bytes) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


# ---------------------------------------------------------------- T1

def test_t1_erase_single_text_file(sandbox):
    """T1：擦除单个小文本文件 → 文件消失、销毁记录生成、哈希正确。"""
    payload = "模拟敏感数据：身份证 110101199001011234\n".encode("utf-8") * 20
    target = _write(sandbox / "t1_secret.txt", payload)
    expected_sha = _sha256(payload)

    scan = scan_paths(target, recursive=False)
    assert scan.confirm_token
    records = erase_targets(scan, algo=AlgoType.SINGLE, rounds=1,
                            operator="tester", confirm_token=scan.confirm_token)

    assert len(records) == 1
    rec = records[0]
    assert not target.exists(), "擦除后文件应被删除"
    assert rec.file.success is True
    assert rec.file.sha256_before == expected_sha
    assert rec.file.size_bytes == len(payload)
    assert rec.file.algo is AlgoType.SINGLE and rec.file.rounds == 1
    assert len(rec.record_hash) == 64
    assert rec.prev_hash == "GENESIS"

    stored = load_records()
    assert len(stored) == 1
    assert verify_records(stored).valid


# ---------------------------------------------------------------- T2

def test_t2_erase_mixed_directory(sandbox):
    """T2：混合类型目录全部处理成功，失败项需有明确原因。"""
    import subprocess

    mixed = sandbox / "mixed"
    proc = subprocess.run(
        [sys.executable, str(PROJECT_ROOT / "scripts" / "generate_samples.py"),
         "--output", str(mixed), "--quiet", "--large-mb", "0"],
        capture_output=True, text=True, cwd=str(PROJECT_ROOT),
    )
    assert proc.returncode == 0, proc.stderr

    manifest = json.loads((mixed / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["count"] >= 20, "样本数量应满足 20+ 的要求"
    kinds = {f["kind"] for f in manifest["files"]}
    assert {"txt", "jpg", "docx", "zip"} <= kinds

    scan = scan_paths(mixed, recursive=True)
    assert len(scan.files) >= 20

    records = erase_targets(scan, algo=AlgoType.SINGLE, rounds=1,
                            operator="tester", confirm_token=scan.confirm_token)
    assert len(records) == len(scan.files)

    failures = [r for r in records if not r.file.success]
    assert not failures, f"存在失败项：{[(r.file.path, r.file.error) for r in failures]}"
    assert verify_records(records).valid

    remaining = [p for p in mixed.rglob("*") if p.is_file() and p.name != "manifest.json"]
    assert remaining == [], f"仍有文件未被擦除：{remaining}"


# ---------------------------------------------------------------- T3

def test_t3_reject_path_outside_whitelist(sandbox, tmp_path):
    """T3：白名单外路径必须拒绝，且不得改动任何文件。"""
    outside = tmp_path / "outside.txt"
    _write(outside, b"should never be erased")

    with pytest.raises(PermissionError):
        scan_paths(outside, recursive=False)

    with pytest.raises(PermissionError):
        scan_paths(PROJECT_ROOT / "app", recursive=False)

    assert outside.exists() and outside.read_bytes() == b"should never be erased"

    denied = [e for e in query_events(action="scan", limit=50) if e.result == "denied"]
    assert denied, "白名单拒绝应写入审计日志"


# ---------------------------------------------------------------- T4

def test_t4_cancel_confirmation_keeps_files(sandbox):
    """T4：取消确认（令牌不匹配）→ 文件内容不变，审计记录 denied。"""
    target = _write(sandbox / "t4_keep.txt", b"keep me intact")
    before = _sha256(target.read_bytes())

    scan = scan_paths(sandbox, recursive=False)
    with pytest.raises(PermissionError):
        erase_targets(scan, algo=AlgoType.DOD3, rounds=3,
                      operator="tester", confirm_token="bad-token")

    assert target.exists(), "取消确认后文件必须仍然存在"
    assert _sha256(target.read_bytes()) == before, "文件内容不得被修改"

    denied = [e for e in query_events(action="erase", limit=50) if e.result == "denied"]
    assert denied, "被拒绝的擦除请求应留审计痕迹"


# ---------------------------------------------------------------- T5

def _fake_result(path: str, sha: str) -> EraseResult:
    return EraseResult(path=path, algo=AlgoType.DOD3, rounds=3,
                       sha256_before=sha, size_bytes=1024,
                       elapsed_ms=5, success=True, error=None)


def test_t5_verify_detects_tampering(sandbox):
    """T5：未篡改通过；改字段 / 删中间记录均定位到断裂点。"""
    for i in range(3):
        create_record(_fake_result(f"/tmp/file_{i}.txt", f"{i:02x}" * 32), operator="tester")

    records = load_records()
    assert len(records) == 3
    assert verify_records(records).valid

    # 情况 1：篡改第 2 条的 sha256_before
    tampered = list(records)
    tampered[1] = tampered[1].model_copy(update={
        "file": tampered[1].file.model_copy(update={"sha256_before": "de" * 32})
    })
    res = verify_records(tampered)
    assert res.valid is False
    assert res.broken_at == 1

    # 情况 2：删除中间一条 → prev_hash 断链
    dropped = [records[0], records[2]]
    res2 = verify_records(dropped)
    assert res2.valid is False
    assert res2.broken_at == 1

    # 情况 3：落盘文件被手工改写后重新加载（模拟攻击者直接改记录库）
    from proof.config import record_file_path

    record_file = record_file_path()
    raw = json.loads(record_file.read_text(encoding="utf-8"))
    raw[0]["file"]["size_bytes"] = 999999
    record_file.write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")
    assert verify_records(load_records(record_file)).valid is False


# ---------------------------------------------------------------- 附加：样本生成 / CLI

def test_samples_generator_contract(sandbox):
    """D3 验收：txt/jpg/docx/zip 齐备、20+、含大文件、特征串唯一。"""
    from scripts.generate_samples import generate

    out = sandbox / "gen"
    manifest = generate(out, seed=7, large_mb=5, quiet=True)

    assert manifest["count"] >= 20
    kinds = {f["kind"] for f in manifest["files"]}
    assert {"txt", "jpg", "docx", "zip", "csv", "large"} <= kinds
    assert max(f["size_bytes"] for f in manifest["files"]) >= 5 * 1024 * 1024
    markers = [f["marker"] for f in manifest["files"]]
    assert len(markers) == len(set(markers)), "特征串必须唯一"

    # 每类文件魔数正确
    magic = {".jpg": b"\xff\xd8\xff", ".docx": b"PK\x03\x04", ".zip": b"PK\x03\x04"}
    for f in manifest["files"]:
        p = out / f["path"]
        assert p.exists()
        ext = p.suffix.lower()
        if ext in magic:
            assert p.read_bytes().startswith(magic[ext]), f"{p} 文件头不正确"
        assert hashlib.sha256(p.read_bytes()).hexdigest() == f["sha256"]


def test_cli_init_samples(sandbox):
    """CLI 集成：python main.py init-samples --output <dir>。"""
    import subprocess

    out = sandbox / "cli_samples"
    proc = subprocess.run(
        [sys.executable, str(PROJECT_ROOT / "main.py"), "init-samples", "--output", str(out)],
        capture_output=True, text=True, cwd=str(PROJECT_ROOT),
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert (out / "manifest.json").exists()
    assert len(list(out.rglob("*.*"))) >= 20


# ---------------------------------------------------------------- 附加：API 端到端

@pytest.fixture()
def api_client(sandbox):
    pytest.importorskip("httpx", reason="FastAPI TestClient 需要 httpx")
    from fastapi.testclient import TestClient
    from app.api.server import app

    with TestClient(app) as client:
        yield client


def _wait_task(client, task_id: str, timeout: float = 15.0) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        resp = client.get(f"/api/tasks/{task_id}")
        assert resp.status_code == 200
        status = resp.json()
        if status["state"] in ("done", "failed"):
            return status
        time.sleep(0.05)
    raise AssertionError(f"任务 {task_id} 超时未完成")


def test_api_full_flow(api_client, sandbox):
    """前后端契约：health / algorithms / scan / erase / task / records / audit / verify。"""
    assert api_client.get("/api/health").json()["status"] == "ok"

    algos = api_client.get("/api/algorithms").json()
    assert {"single", "dod3", "random_n"} <= set(algos)

    target = _write(sandbox / "api_demo.txt", b"api end to end demo" * 10)
    scan = api_client.post("/api/scan", json={"path": str(sandbox), "recursive": False})
    assert scan.status_code == 200
    body = scan.json()
    assert body["confirm_token"]
    assert any(item["path"] == str(target) for item in body["files"])

    # 正常擦除
    ok = api_client.post("/api/erase", json={
        "confirm_token": body["confirm_token"], "algo": "single", "rounds": 1,
        "operator": "tester", "paths": [str(target)],
    })
    assert ok.status_code == 200
    task = _wait_task(api_client, ok.json()["task_id"])
    assert task["state"] == "done"
    assert task["progress"] == 1.0
    assert task["results"][0]["success"] is True
    assert not target.exists()

    records = api_client.get("/api/records").json()
    assert isinstance(records, list) and records

    verify = api_client.post("/api/records/verify", json={"records": records}).json()
    assert verify["valid"] is True

    audit = api_client.get("/api/audit", params={"limit": 50}).json()
    assert isinstance(audit, list) and audit
    assert any(e["action"] == "erase" for e in audit)


def test_api_whitelist_403(api_client):
    """T3 的接口层验证：白名单外扫描返回 403。"""
    resp = api_client.post("/api/scan", json={"path": "C:\\Windows", "recursive": False})
    assert resp.status_code == 403
    assert "白名单" in resp.json()["detail"]


@pytest.mark.xfail(
    strict=False,
    reason="已知接口缺陷（已反馈 A）：server.api_erase 用请求里的 confirm_token 重建 "
           "ScanResult，使 erase_targets 的令牌比对恒成立，二次确认在 HTTP 层失效。"
           "orchestrator 层校验正常，见 test_t4_cancel_confirmation_keeps_files。",
)
def test_api_rejects_invalid_token(api_client, sandbox):
    """接口层二次确认：错误令牌必须拒绝且不动文件（当前实现未通过，留作回归哨兵）。"""
    target = _write(sandbox / "api_token.txt", b"token guard check")

    scan = api_client.post("/api/scan", json={"path": str(sandbox), "recursive": False}).json()
    resp = api_client.post("/api/erase", json={
        "confirm_token": "definitely-wrong-" + scan["confirm_token"],
        "algo": "single", "rounds": 1, "operator": "tester",
        "paths": [str(target)],
    })
    assert resp.status_code in (200, 403)
    if resp.status_code == 200:
        state = _wait_task(api_client, resp.json()["task_id"])
        assert state["state"] == "failed", "错误令牌不应执行擦除"
    assert target.exists(), "令牌无效时不得删除文件"
