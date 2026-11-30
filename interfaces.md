# 接口约定（成员 A 维护 · 接口冻结后只修 bug 不改字段名）

> 本文件是 B / C / D 开发的唯一契约。字段名、函数签名、JSON 结构以此为准。
> Python 类型定义见 `app/models.py`，请勿另行定义同名结构。

---

## 1. 目录结构与归属

```text
数据安全期末/
├── requirements.txt          # A
├── config.json               # A：路径白名单等配置
├── interfaces.md             # A：本文件
├── README.md                 # A
├── main.py                   # A：CLI 入口
├── app/                      # A：主流程编排 + FastAPI 后端
│   ├── models.py             # A：全部数据模型（Pydantic）
│   ├── config.py             # A：配置与白名单校验
│   ├── orchestrator.py       # A：业务编排（调 eraser/proof/audit）
│   └── api/
│       └── server.py         # A：FastAPI 应用与路由
├── eraser/                   # B：擦除引擎
│   ├── __init__.py           #   暴露 erase_file()
│   └── algorithms.py         #   算法 A/B/C 实现
├── proof/                    # C：销毁证明
│   ├── __init__.py           #   暴露 create_record() / verify_records()
│   └── hashchain.py          #   哈希链与导出
├── audit/                    # C：审计日志
│   ├── __init__.py           #   暴露 log_event() / query_events() / export_log()
│   └── logger.py
├── frontend/                 # D：Vue3 + Vite 前端（原分工表中的 gui/）
├── tests/
│   ├── test_smoke.py         # A：集成冒烟
│   ├── test_eraser.py        # B
│   ├── test_proof.py         # C
│   └── test_audit.py         # C
├── scripts/                  # D：实验脚本
│   ├── generate_samples.py
│   ├── exp_recover.py
│   └── exp_perf.py
├── data/                     # 运行时数据（销毁记录、审计日志）
└── results/                  # D：实验输出（表格、图）
```

---

## 2. 核心数据模型（`app/models.py`）

### 2.1 算法枚举

```python
class AlgoType(str, Enum):
    SINGLE   = "single"      # 算法 A：单遍随机字节覆写
    DOD3     = "dod3"        # 算法 B：三遍 0x00 → 随机 → 0xFF
    RANDOM_N = "random_n"    # 算法 C：N 遍随机覆写（rounds 指定 N）
```

### 2.2 EraseResult（B 返回，C/A 消费）

```python
class EraseResult(BaseModel):
    path: str                 # 文件绝对路径
    algo: AlgoType
    rounds: int               # 实际覆写遍数（single=1, dod3=3, random_n=N）
    sha256_before: str        # 擦除前文件内容 SHA-256（hex 小写）
    size_bytes: int           # 擦除前文件大小
    elapsed_ms: int           # 擦除耗时（毫秒）
    success: bool
    error: str | None = None  # 失败原因，成功时为 None
```

### 2.3 DestroyRecord（C 生成，A/D 消费）

```python
class DestroyRecord(BaseModel):
    file: EraseResult
    timestamp: str            # ISO 8601，如 2025-06-01T10:30:00+08:00
    operator: str             # 操作者标识
    prev_hash: str            # 前序记录哈希；首条记录为 "GENESIS"
    record_hash: str          # 见 §3 哈希算法
    signature: str | None = None   # 可选：本机密钥签名（base64）
```

### 2.4 AuditEvent（C 生成）

```python
class AuditEvent(BaseModel):
    timestamp: str
    operator: str
    action: str               # "scan" | "erase" | "verify" | "export" | "startup"
    target: str               # 目标路径或对象
    result: str               # "success" | "failure" | "denied"
    detail: str | None = None
```

### 2.5 扫描相关（A 生成，D 消费）

```python
class ScanItem(BaseModel):
    path: str
    size_bytes: int
    ext: str                  # 小写扩展名，含点，如 ".txt"；无扩展名为 ""
    risk_level: str           # "high" | "normal"（F8 敏感标记，D 可扩展规则）

class ScanResult(BaseModel):
    root: str
    files: list[ScanItem]
    total_size: int
    confirm_token: str        # 二次确认令牌，erase 时必须回传
```

### 2.6 校验结果

```python
class VerifyResult(BaseModel):
    valid: bool
    total: int                # 记录总数
    broken_at: int | None     # 链断裂处的记录下标（0-based），完好为 None
    detail: str
```

---

## 3. 哈希链算法（A 定义，C 实现，全员遵守）

```
record_hash = SHA-256( canonical_json(payload) ‖ prev_hash )
```

- `payload` = `EraseResult` 的 dict + `timestamp` + `operator`（**不含** `prev_hash`、`record_hash`、`signature`）
- `canonical_json` = `json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))`
- 首条记录 `prev_hash = "GENESIS"`
- 后续记录 `prev_hash = 前一条记录的 record_hash`
- 编码：`utf-8`

校验规则（C 实现 `verify_records`）：
1. 逐条重算 `record_hash`，与存储值比对；
2. 逐条核对 `prev_hash` 是否等于前一条的 `record_hash`；
3. 任一步不匹配 → `valid=False`，记录 `broken_at`。

---

## 4. 模块函数签名（各模块 `__init__.py` 暴露）

### 4.1 eraser（B 实现）

```python
def erase_file(
    path: str | Path,
    algo: AlgoType = AlgoType.DOD3,
    rounds: int = 3,
    on_progress: Callable[[float], None] | None = None,  # 0.0~1.0
) -> EraseResult:
    """对单个文件执行安全擦除。

    要求：
    1. 覆写前计算并返回 sha256_before；
    2. 按 algo/rounds 多轮覆写，每轮覆写后 flush + os.fsync；
    3. 覆写完成后删除文件条目（os.remove）；
    4. 任何异常不得抛出，封装进 EraseResult(error=...) 返回。
    """
```

```python
def supported_algorithms() -> dict[str, str]:
    """返回 {"single": "单遍随机覆写", "dod3": "...", "random_n": "..."} 供 UI/CLI 展示。"""
```

### 4.2 proof（C 实现）

```python
def create_record(erase_result: EraseResult, operator: str) -> DestroyRecord:
    """生成销毁记录，自动读取前序哈希并写入记录库。"""

def load_records(record_file: str | Path | None = None) -> list[DestroyRecord]:
    """读取全部销毁记录（默认读 config 中的 destroy_record_file）。"""

def verify_records(records: list[DestroyRecord]) -> VerifyResult:
    """校验哈希链完整性，检测篡改。"""

def export_records(records: list[DestroyRecord], fmt: str, output: Path) -> Path:
    """导出为 "json" 或 "csv"，返回输出文件路径。"""
```

### 4.3 audit（C 实现）

```python
def log_event(event: AuditEvent) -> None:
    """追加写入审计日志（JSONL，每行一条）。"""

def query_events(
    action: str | None = None,
    operator: str | None = None,
    limit: int = 200,
) -> list[AuditEvent]:
    """查询审计事件，按时间倒序。"""

def export_log(output: Path, fmt: str = "jsonl") -> Path:
    """导出审计日志，支持 "jsonl" / "csv"。"""
```

### 4.4 app.orchestrator（A 实现，B/C/D 可调用）

```python
def scan_paths(root: str | Path, recursive: bool = True) -> ScanResult:
    """扫描目标，返回文件清单 + confirm_token。白名单外路径直接抛 PermissionError。"""

def erase_targets(
    scan: ScanResult,
    algo: AlgoType,
    rounds: int,
    operator: str,
    confirm_token: str,
) -> list[DestroyRecord]:
    """二次确认后批量擦除：调 eraser → proof.create_record → audit.log_event。"""

def run_verify(record_file: Path) -> VerifyResult: ...
def run_export(fmt: str, output: Path) -> Path: ...
```

---

## 5. FastAPI 接口（A 实现路由，D 按此开发前端）

Base URL：`http://127.0.0.1:8000`  前缀：`/api`

| 方法 | 路径 | 请求体 / 参数 | 响应 | 说明 |
|------|------|--------------|------|------|
| GET | `/api/health` | — | `{"status":"ok","version":"0.1.0"}` | 健康检查 |
| GET | `/api/algorithms` | — | `{"single":"...","dod3":"...","random_n":"..."}` | 可用算法 |
| POST | `/api/scan` | `{"path": str, "recursive": bool=true}` | `ScanResult` | 白名单外返回 403 |
| POST | `/api/erase` | `{"confirm_token": str, "algo": str, "rounds": int, "operator": str, "paths": [str]}` | `{"task_id": str}` | 异步任务，立即返回 |
| GET | `/api/tasks/{task_id}` | — | `TaskStatus`（见下） | 轮询进度 |
| GET | `/api/records` | — | `[DestroyRecord]` | 销毁记录列表 |
| GET | `/api/records/export` | query: `format=json\|csv` | 文件下载 | 导出报告 |
| POST | `/api/records/verify` | `{"record_file": str}` 或 `{"records": [DestroyRecord]}` | `VerifyResult` | 篡改检测 |
| GET | `/api/audit` | query: `action, operator, limit` | `[AuditEvent]` | 审计查询 |
| GET | `/api/audit/export` | query: `format=jsonl\|csv` | 文件下载 | 导出日志 |

**TaskStatus**（A 在 `app/models.py` 定义，D 消费）：

```python
class TaskStatus(BaseModel):
    task_id: str
    state: str            # "pending" | "running" | "done" | "failed"
    progress: float       # 0.0 ~ 1.0
    current_file: str | None
    results: list[EraseResult]   # 已完成的文件结果
    records: list[DestroyRecord]
```

**错误响应统一格式**：

```json
{"detail": "人类可读的错误说明"}
```

- 403：路径不在白名单 / token 无效
- 404：task_id 不存在
- 422：参数校验失败（FastAPI 默认）

**CORS**：`allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"]`（Vite 开发端口）。

---

## 6. CLI 命令（A 实现，全员可用于自测）

```bash
python main.py scan <path> [--no-recursive]
python main.py erase <path> --algo dod3 --rounds 3 --operator <name> [--yes] [--recursive]
python main.py verify [record_file]
python main.py export --format json|csv [--output <file>]
python main.py audit [--limit N] [--export <file>] [--format jsonl|csv]
python main.py serve [--host 127.0.0.1] [--port 8000]
python main.py init-samples     # 调 scripts/generate_samples.py 生成测试数据（D 实现）
```

- `--yes` 跳过交互确认（CI/脚本用）；不加则打印文件清单并要求输入 `YES` 确认。
- 算法名与 `AlgoType` 值一致：`single` / `dod3` / `random_n`。
- 退出码：`0` 成功，`1` 失败，`2` 被白名单拒绝。

---

## 7. 约定与纪律

1. **字段名冻结**：第 2 周末起不改字段名/枚举值；只修 bug、补文档。
2. **导入方向**：`eraser` / `proof` / `audit` 不得 import `app.*`（保持独立可测）；`app` 可调用三者。
3. **Mock 替换**：当前三个模块内的 `_mock` 实现仅供 A 联调；B/C/D 各自替换自己模块内的实现，**保留函数签名不变**。
4. **异常约定**：模块内部捕获所有异常并封装进返回结构（如 `EraseResult.error`），不向调用方抛裸异常；仅白名单/参数错误可抛 `PermissionError` / `ValueError`。
5. **时间格式**：一律 `datetime.now().astimezone().isoformat(timespec="seconds")`。
6. **路径处理**：一律 `pathlib.Path`，对外序列化为 `str`。
7. **提交前自测**：`python main.py scan samples` + `python main.py erase ...` + `pytest tests/ -x -q`。

---

## 8. 配置文件 `config.json`

| 键 | 说明 |
|----|------|
| `whitelist_roots` | 允许擦除的根目录列表（相对项目根或绝对路径） |
| `deny_paths` | 拒绝前缀（系统目录等），命中即拒绝 |
| `destroy_record_file` | 销毁记录库路径（JSON） |
| `audit_log_file` | 审计日志路径（JSONL） |
| `overwrite_chunk_size` | 覆写分块大小（字节），B 使用 |
| `operator_default` | CLI 默认操作者名 |
