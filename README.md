# SecureWipe

面向敏感文件的安全擦除与销毁验证工具 —— 数据安全课程项目。

对敏感文件执行多轮覆写安全擦除，生成可验证的销毁证明（哈希链），提供审计日志、恢复对抗实验与 Web 界面。

> **警告**：本工具会真正覆写并删除文件。仅在 `config.json` 白名单目录内使用模拟数据测试，禁止对系统目录或真实重要数据运行。

## 技术栈

| 层 | 技术 |
|----|------|
| 后端 | Python 3.10+ · FastAPI · Pydantic |
| 前端 | Vue 3 · Vite |
| 哈希/签名 | hashlib · cryptography（可选） |
| 存储 | JSON / JSONL 文件 |
| 测试 | pytest · matplotlib（实验图表） |

## 目录结构

```text
├── main.py               # CLI 入口
├── app/                  # 主流程编排 + FastAPI 后端
│   ├── models.py         # 数据模型（接口契约）
│   ├── config.py         # 白名单与配置
│   ├── orchestrator.py   # 业务编排
│   └── api/server.py     # FastAPI 路由
├── eraser/               # 擦除引擎（成员 B）
├── proof/                # 销毁证明（成员 C）
├── audit/                # 审计日志（成员 C）
├── frontend/             # Vue 前端（成员 D）
├── scripts/              # 实验脚本（成员 D）
├── tests/                # 单元与集成测试
├── data/                 # 运行时数据（销毁记录、审计日志）
├── results/              # 实验输出
├── interfaces.md         # 接口契约（必读）
└── config.json           # 路径白名单等配置
```

## 快速开始

### 1. 安装依赖

```bash
git clone https://github.com/XiuHaoran1029/SecureWipe.git
cd SecureWipe
pip install -r requirements.txt
```

### 2. CLI 演示（无需前端）

```bash
# 生成测试样本
python main.py init-samples

# 扫描目标目录
python main.py scan samples

# 安全擦除（dod3 三遍覆写）
python main.py erase samples --algo dod3 --operator demo --yes

# 校验销毁证明哈希链
python main.py verify

# 导出销毁记录
python main.py export --format csv --output results/records.csv

# 查看审计日志
python main.py audit --limit 20
```

### 3. Web 界面

```bash
# 终端 1：启动后端
python main.py serve --port 8000

# 终端 2：启动前端
cd frontend
npm install
npm run dev
# 浏览器打开 http://localhost:5173
```

### 4. 运行测试

```bash
pytest tests/ -v
```

## 安全机制

1. **多轮覆写擦除**：单遍随机 / 三遍 DoD 风格 / N 遍随机，每轮 `flush + fsync` 后删除文件；
2. **销毁证明哈希链**：`record_hash = SHA-256(canonical_json(payload) ‖ prev_hash)`，逐条衔接，可检测篡改；
3. **审计日志**：全部操作（扫描/擦除/校验/导出）留痕，JSONL 存储；
4. **路径白名单**：仅允许擦除 `config.json` 中 `whitelist_roots` 下的路径，系统目录列入拒绝列表；
5. **二次确认**：扫描后生成一次性 `confirm_token`，擦除时必须回传；CLI 另有交互式 `YES` 确认。

## 成员分工与协作

| 成员 | 模块 | 开发分支 |
|------|------|---------|
| A | `app/`、`main.py`、`interfaces.md` | `main`（集成） |
| B | `eraser/` | `dev/B-eraser` |
| C | `proof/`、`audit/` | `dev/C-proof-audit` |
| D | `frontend/`、`scripts/`、`tests/` | `dev/D-gui-tests` |

协作流程：各成员从 `main` 拉出自己的开发分支 → 开发并自测 → push 分支 → 发 Pull Request 由 A 合并。

详细任务拆解、验收标准与 Agent 开工提示词见 [`docs/任务指南_BCD.md`](docs/任务指南_BCD.md)，接口契约见 [`interfaces.md`](interfaces.md)。

## 局限性说明

- 本工具在文件系统逻辑层覆写，对 HDD 效果可靠；对 SSD，受 wear-leveling/FTL 影响，物理层不保证完全覆写；
- 不覆盖快照、备份副本、云存储副本，此类场景需结合加密擦除（crypto-erase）；
- 恢复对抗实验结果依赖文件系统类型与 TRIM 状态，实验报告需注明环境。
