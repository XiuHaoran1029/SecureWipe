# 成员任务指南（B / C / D）

## 0. 仓库地址与开工指引（先看这里）

**GitHub 仓库**：https://github.com/XiuHaoran1029/SecureWipe

**分支规范**：每人从 `main` 拉出自己的开发分支，**只推自己的分支，不直接推 `main`**，完成后发起 Pull Request 由 A 合并。

| 成员 | 开发分支 | 负责目录 |
|------|---------|---------|
| B | `dev/B-eraser` | `eraser/`、`tests/test_eraser.py` |
| C | `dev/C-proof-audit` | `proof/`、`audit/`、`tests/test_proof.py`、`tests/test_audit.py` |
| D | `dev/D-gui-tests` | `frontend/`、`scripts/`、`tests/test_functional.py` |

**拉取与开发流程**（四人相同）：

```bash
git clone https://github.com/XiuHaoran1029/SecureWipe.git
cd SecureWipe
git checkout -b dev/你的分支名
pip install -r requirements.txt
# …开发…
git add 你改的文件
git commit -m "feat: 简述"
git push -u origin dev/你的分支名
# 然后在 GitHub 上发起 Pull Request → main
```

### 给你的 AI Agent 的提示词（复制即用）

> 把下面整段话直接发给你的编码 Agent（Claude Code / Cursor / Codex / MiMo 等），它会自动克隆仓库并开工。

**成员 B —— 擦除引擎：**

```text
请帮我完成「敏感文件安全擦除」课程项目中擦除引擎模块的开发。请按以下步骤执行：

1. 克隆项目仓库：git clone https://github.com/XiuHaoran1029/SecureWipe.git
2. 进入项目目录并创建开发分支：git checkout -b dev/B-eraser
3. 安装依赖：pip install -r requirements.txt
4. 先完整阅读 interfaces.md（接口契约，重点 §2 数据模型与 §4.1 eraser 签名）和 docs/任务指南_BCD.md 中「成员 B」章节，理解任务后再动手。

我的任务范围（只改这些文件，不碰其他目录）：
- eraser/algorithms.py：实现三个覆写算法——overwrite_single（单遍随机字节覆写）、overwrite_dod3（三遍 0x00→随机→0xFF）、overwrite_random_n（N 遍随机覆写）
- eraser/__init__.py：重写 erase_file() 函数体（当前是 Mock），完成「计算 sha256_before → 分块覆写（每遍 flush + os.fsync）→ 删除文件」，保留函数签名不变
- tests/test_eraser.py：编写单元测试，覆盖单文件擦除、三算法、文件不存在、大文件性能等场景

实现要求：
- 随机源用 secrets.token_bytes 或 os.urandom，禁止 random 模块
- 分块写入，块大小从 config.json 读 overwrite_chunk_size
- 所有异常封装进 EraseResult(error=...)，不向调用方抛裸异常
- 开发过程中用临时文件测试，不要动 samples/ 和 data/ 以外的真实文件

完成后运行 pytest tests/ -q 确认全绿，git commit 并 git push -u origin dev/B-eraser。
```

**成员 C —— 销毁证明与审计：**

```text
请帮我完成「敏感文件安全擦除」课程项目中销毁证明与审计模块的开发。请按以下步骤执行：

1. 克隆项目仓库：git clone https://github.com/XiuHaoran1029/SecureWipe.git
2. 进入项目目录并创建开发分支：git checkout -b dev/C-proof-audit
3. 安装依赖：pip install -r requirements.txt
4. 先完整阅读 interfaces.md（接口契约，重点 §2 数据模型、§3 哈希链算法、§4.2/4.3 签名）和 docs/任务指南_BCD.md 中「成员 C」章节。

我的任务范围（只改这些文件，不碰 eraser/ 和 frontend/）：
- proof/__init__.py：完善 create_record()（记录库持久化）、export_records()（JSON/CSV 导出，CSV 用 utf-8-sig）、verify_records()（篡改检测，返回 broken_at 精确定位断链点）
- proof/hashchain.py：校对哈希链实现与 interfaces.md §3 一致（已由 A 定义语义）
- audit/__init__.py：完善 log_event / query_events / export_log（JSONL 追加写、过滤查询、CSV 导出），注意多线程下加 threading.Lock
- tests/test_proof.py 与 tests/test_audit.py：单元测试覆盖哈希链衔接、篡改检出、断链检出、CSV 导出、审计过滤等场景（用例清单见任务指南 C-T1～C-T9）
- 可选加分：本机密钥对签名（cryptography 库），写入 DestroyRecord.signature 并支持验真

开发时用模拟 EraseResult 造数据即可，无需真实擦除（参考任务指南「独立自测方法」）。
完成后运行 pytest tests/ -q 确认全绿，git commit 并 git push -u origin dev/C-proof-audit。
```

**成员 D —— GUI 与测试实验：**

```text
请帮我完成「敏感文件安全擦除」课程项目中前端界面与测试实验的开发。请按以下步骤执行：

1. 克隆项目仓库：git clone https://github.com/XiuHaoran1029/SecureWipe.git
2. 进入项目目录并创建开发分支：git checkout -b dev/D-gui-tests
3. 安装依赖：pip install -r requirements.txt
4. 先完整阅读 interfaces.md（接口契约，重点 §5 FastAPI 接口）和 docs/任务指南_BCD.md 中「成员 D」章节。

我的任务范围（只改这些文件，不碰 eraser/、proof/、audit/）：
- frontend/：Vue3 前端（骨架已搭好）——完善四个面板（扫描/擦除/销毁证明/审计日志），重点是进度条、二次确认弹窗、结果高亮、耗时统计展示
- scripts/generate_samples.py：生成 txt/jpg/docx/zip 混合测试样本（含 1 个 5MB 大文件），CLI 调用方式 python main.py init-samples
- scripts/exp_recover.py：恢复对比实验（普通删除 vs 安全擦除），输出对比表到 results/
- scripts/exp_perf.py：性能实验（文件大小×算法×遍数），输出 CSV 表格 + matplotlib 折线图到 results/
- tests/test_functional.py：功能测试用例（覆盖任务说明书 T1–T5）

前端开发方法：先跑 python main.py serve 启动后端（Mock 引擎已可跑通全流程），再 cd frontend && npm install && npm run dev。
实验脚本要可独立复现，参数写清楚。
完成后运行 pytest tests/ -q 与 npm run build 确认无误，git commit 并 git push -u origin dev/D-gui-tests。
```

---

> 前置：先读 `interfaces.md`（接口契约）和 `README.md`（运行方式）。
> 当前仓库已包含 Mock 实现，CLI 全流程可跑通。各成员**只替换自己模块的实现**，保留函数签名不变。
> 接口冻结时间：第 2 周末。此后只修 bug、补文档，不改字段名。

---

## 成员 B · 擦除引擎（`eraser/`）

### 任务清单

| # | 任务 | 文件 | 验收 |
|---|------|------|------|
| B1 | 算法 A：单遍随机字节覆写 | `eraser/algorithms.py` → `overwrite_single()` | 覆写后文件字节全为随机、不可预测 |
| B2 | 算法 B：三遍覆写 0x00→随机→0xFF | `overwrite_dod3()` | 三遍各自落盘 |
| B3 | 算法 C：N 遍随机覆写 | `overwrite_random_n()` | rounds 可配置 |
| B4 | 真实擦除主流程 | `eraser/__init__.py` → `erase_file()` | 覆写→fsync→删除文件 |
| B5 | 单元测试 | `tests/test_eraser.py` | pytest 全绿 |

### 实现要点

1. **分块覆写**：读取 `config.json` 的 `overwrite_chunk_size`（默认 1MB），逐块写入，避免大文件爆内存。
2. **随机源**：用 `secrets.token_bytes` 或 `os.urandom`，**禁止** `random` 模块。
3. **落盘**：每遍覆写结束后 `fh.flush()` + `os.fsync(fh.fileno())`。
4. **删除**：覆写全部完成后 `os.remove(path)` 删除文件条目；可选：多次重命名再删以清理文件名残留。
5. **异常封装**：`erase_file` 内捕获所有异常，填入 `EraseResult(error=...)`，**不向调用方抛裸异常**。
6. **进度回调**：`on_progress(float 0~1)`，按已完成字节/总字节上报；每遍覆写完成也调用一次。

### 签名（不得更改）

```python
# eraser/__init__.py
def erase_file(path, algo: AlgoType = AlgoType.DOD3, rounds: int = 3,
               on_progress: Callable[[float], None] | None = None) -> EraseResult

def supported_algorithms() -> dict[str, str]

# eraser/algorithms.py
def overwrite_single(fh, size: int, chunk_size: int) -> None
def overwrite_dod3(fh, size: int, chunk_size: int) -> None
def overwrite_random_n(fh, size: int, chunk_size: int, n: int) -> None
```

### 独立自测方法

```bash
# 无需其他成员代码
pytest tests/test_eraser.py -v

# 手动验证：写临时文件 → 擦除 → 确认文件消失
python -c "
from eraser import erase_file
from app.models import AlgoType
r = erase_file('samples/test.txt', algo=AlgoType.DOD3, rounds=3)
print(r)
"
```

### 测试要求（tests/test_eraser.py）

- T-A1：小文本文件单遍擦除 → 成功、文件消失、sha256_before 正确
- T-A2：三遍 dod3 擦除 → 成功
- T-A3：random_n(rounds=5) → 成功
- T-A4：文件不存在 → success=False + error 信息（不抛异常）
- T-A5：1MB 文件擦除耗时 < 5 秒（粗略性能门槛）
- T-A6：擦除后尝试读取 → FileNotFoundError

---

## 成员 C · 销毁证明与审计（`proof/`、`audit/`）

### 任务清单

| # | 任务 | 文件 | 验收 |
|---|------|------|------|
| C1 | 哈希链生成（已由 A 定义语义） | `proof/hashchain.py` | 与 interfaces.md §3 一致 |
| C2 | 记录库持久化 | `proof/__init__.py` → `create_record()` | 重启后记录可加载 |
| C3 | 导出 JSON / CSV | `export_records()` | 字段完整、CSV 带表头 |
| C4 | **篡改检测校验** | `verify_records()` | 改任意字段 → 校验失败并定位 |
| C5 | 审计日志写入/查询/导出 | `audit/__init__.py` | JSONL 追加、过滤查询、CSV 导出 |
| C6 | （可选加分）本机密钥签名 | `proof/` | record.signature 生成与验真 |
| C7 | 单元测试 | `tests/test_proof.py`、`tests/test_audit.py` | pytest 全绿 |

### 实现要点

1. **哈希链算法已定稿**：`record_hash = SHA-256(canonical_json(payload) ‖ prev_hash)`，payload 不含 prev_hash/record_hash/signature。`hashchain.py` 已有参考实现，C 校对后保留。
2. **记录库格式**：当前为 JSON 数组（追加即重写全文件）；数据量大时可改 JSONL，但 `load_records()` 返回值类型不变。
3. **校验是核心亮点**：逐条重算 record_hash + 核对 prev_hash 链，返回 `VerifyResult(broken_at=...)` 精确定位断裂点。
4. **CSV 编码**：用 `utf-8-sig`（带 BOM），Excel 打开中文不乱码。
5. **审计并发**：CLI/API 多线程写日志时需 `threading.Lock` 保护追加写。

### 签名（不得更改）

```python
# proof/__init__.py
def create_record(erase_result: EraseResult, operator: str) -> DestroyRecord
def load_records(record_file: str | Path | None = None) -> list[DestroyRecord]
def verify_records(records: list[DestroyRecord]) -> VerifyResult
def export_records(records: list[DestroyRecord], fmt: str, output: Path) -> Path

# audit/__init__.py
def log_event(event: AuditEvent) -> None
def query_events(action=None, operator=None, limit=200) -> list[AuditEvent]
def export_log(output: Path, fmt: str = "jsonl") -> Path
```

### 独立自测方法

无需真实擦除，用模拟 EraseResult 测哈希链：

```python
from app.models import EraseResult, AlgoType
from proof import create_record, load_records, verify_records

fake = EraseResult(path="X.txt", algo=AlgoType.SINGLE, rounds=1,
                   sha256_before="ab"*32, size_bytes=10, elapsed_ms=5,
                   success=True, error=None)
rec = create_record(fake, operator="C")
result = verify_records(load_records())
assert result.valid
```

### 测试要求

- `test_proof.py`：
  - C-T1：生成记录 → record_hash 为 64 位 hex
  - C-T2：多条记录 prev_hash 正确衔接（第 2 条的 prev_hash == 第 1 条的 record_hash）
  - C-T3：篡改第 2 条的 sha256_before → verify 返回 valid=False, broken_at=1
  - C-T4：删除中间一条 → prev_hash 断链被检出
  - C-T5：导出 CSV 含表头且行数 = 记录数
  - C-T6：（若有签名）篡改后签名验证失败
- `test_audit.py`：
  - C-T7：log_event 后 query_events 可查到
  - C-T8：按 action 过滤正确
  - C-T9：export_log 导出 csv 行数正确

---

## 成员 D · GUI 与测试实验（`frontend/`、`scripts/`、`tests/`）

### 任务清单

| # | 任务 | 文件 | 验收 |
|---|------|------|------|
| D1 | 完善 Vue 四个面板 | `frontend/src/components/*.vue` | 扫描→擦除→记录→审计 全流程可点 |
| D2 | 进度条与结果页美化 | `ErasePanel.vue` | 实时进度、成功/失败状态 |
| D3 | 测试数据生成脚本 | `scripts/generate_samples.py` | txt/jpg/docx/zip 混合样本 |
| D4 | **恢复对比实验** | `scripts/exp_recover.py` | 普通删除 vs 安全擦除 对比输出 |
| D5 | **性能测试脚本** | `scripts/exp_perf.py` | 大小×算法×遍数 耗时表格+折线图 |
| D6 | 功能测试用例清单 | `tests/test_functional.py` 或文档 | 覆盖任务说明书 T1–T5 |
| D7 | 图表输出 | `results/` | matplotlib 生成 PNG 图 |

### 前端要点

1. 开发模式已配好 Vite 代理（`/api` → `127.0.0.1:8000`），直接 `npm run dev` 即可联调。
2. API 客户端在 `src/api.js`，覆盖 interfaces.md §5 全部端点。
3. **擦除必须二次确认**：Token 从扫描结果带入 + 界面弹窗确认（防误删是验收项）。
4. 进度轮询 `/api/tasks/{task_id}`（500ms 间隔）。
5. 建议用组件库（如 Element Plus / Naive UI）提升观感，但非必须——答辩演示重在流程完整。

### 实验脚本要点

**exp_recover.py（恢复对比，核心实验）**：
```text
1. 生成带特征标记的测试文件（如明文 "SECRET_MARKER_12345"）
2. 组 1：普通删除 os.remove() → 用简易扫描（搜盘上残留特征字节）或约定 Recuva 步骤
3. 组 2：安全擦除（algo=dod3）→ 同样扫描
4. 输出对比表：文件名 | 删除方式 | 是否检出特征 | 结论
5. 写入 results/exp_recover.md（或 .csv）
```
简易扫描实现建议：直接读取原文件所在磁盘区域不可行（课程环境），改为扫描**同目录下其他未删除副本/副本文件**或使用 `strings` 式特征搜索整个测试目录文件。更实用方案：在删除前复制一份"镜像"，删除后对比镜像与恢复工具输出。按任务说明书，也可在运行说明中写明用 Recuva 的手动步骤。

**exp_perf.py（性能实验）**：
```text
1. 生成 1MB / 10MB / 100MB 测试文件（tmp 目录）
2. 对每个文件 × 算法(single/dod3) × 遍数(1/3/5) 测耗时
3. 生成 100 / 1000 小文件测批量开销
4. 输出：results/perf_table.csv + results/perf_chart.png（matplotlib 折线图）
```

**generate_samples.py**：
```bash
python scripts/generate_samples.py --output samples
# 生成：text.txt、image.jpg（纯色小图即可）、doc.docx（python-docx 或 zipfile 构造）、archive.zip
# 每类至少 3 个，总数 20+，包含 1 个 5MB 大文件
```

### 独立自测方法

```bash
# 前端独立开发（后端 mock 可用）
python main.py serve &
cd frontend && npm install && npm run dev

# 实验脚本独立跑
python scripts/generate_samples.py --output samples
python scripts/exp_perf.py
python scripts/exp_recover.py
```

---

## 全员协作纪律

1. **只改自己的目录**：B 不碰 `proof/`/`audit/`/`app/`，C 不碰 `eraser/`/`frontend/`，D 不碰 `eraser/`/`proof/`/`audit/` 的算法逻辑。需要跨界改动 → 先在群里说明。
2. **保留函数签名**：Mock 里的 `def` 签名就是契约，实现体随意，签名不改。
3. **提交前自测**：`pytest tests/ -x -q` + `python main.py scan samples`。
4. **接口冻结**（第 2 周末）后不再改 `interfaces.md` 与 `models.py` 的字段名。
5. **发现问题随时反馈 A**：接口不好用、缺字段、语义歧义，A 负责协调修订。

## 集成时序

```text
第 1 天    A 发布骨架与接口（本仓库）        ✅ 已完成
第 1–2 周  B/C/D 并行开发 + 各自 pytest
第 2 周末  接口冻结
第 3 周初  A 合并代码 → 冒烟测试 → 修冲突
第 3–4 周  D 用真模块跑 GUI 与实验 → 全员采数据
第 5 周    报告 + PPT + 演示彩排
```
