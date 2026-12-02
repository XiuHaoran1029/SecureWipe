# SecureWipe

面向敏感文件的安全擦除与销毁验证工具 —— 数据安全课程项目。

对敏感文件执行多轮覆写安全擦除，生成可验证的销毁证明（哈希链），提供审计日志、恢复对抗实验与 Web 界面。

> **警告**：本工具会真正覆写并删除文件。仅在 `config.json` 白名单目录内使用模拟数据测试，禁止对系统目录或真实重要数据运行。

## 核心特性

- **三类擦除算法**：单遍随机 / 三遍 DoD 5220.22-M 风格（0x00→随机→0xFF）/ 可配置 N 遍随机，每轮覆写后 `flush + fsync` 落盘
- **销毁证明哈希链**：`record_hash = SHA-256(canonical_json(payload) ‖ prev_hash)`，逐条衔接，篡改可精确定位
- **全量审计日志**：扫描/擦除/校验/导出全部留痕，JSONL 存储，可查可导出
- **双重安全护栏**：路径白名单 + 服务端一次性确认令牌（HTTP 层）+ 交互式确认（CLI）
- **恢复对抗实验**：内置文件雕刻恢复工具，一键对比「普通删除可恢复 vs 安全擦除不可恢复」
- **CLI + Web 双入口**：命令行全流程 + Vue 3 四步可视化界面

## 技术栈

| 层 | 技术 |
|----|------|
| 后端 | Python 3.10+ · FastAPI · Pydantic |
| 前端 | Vue 3 · Vite |
| 哈希/签名 | hashlib · cryptography（可选） |
| 存储 | JSON / JSONL 文件 |
| 测试 | pytest · matplotlib（实验图表） |

## 快速开始

### 方式一：一键启动（推荐）

双击 `start.bat`（Windows）：自动检查依赖 → 生成演示样本 → 启动前后端 → 打开浏览器。

### 方式二：手动启动

```bash
git clone https://github.com/XiuHaoran1029/SecureWipe.git
cd SecureWipe
pip install -r requirements.txt

# CLI 演示
python main.py init-samples                    # 生成测试样本
python main.py scan samples                    # 扫描
python main.py erase samples --algo dod3 --operator demo --yes   # 三遍覆写擦除
python main.py verify                          # 校验销毁证明哈希链
python main.py export --format csv --output results/records.csv  # 导出报告
python main.py audit --limit 20                # 查看审计日志

# Web 界面（两个终端）
python main.py serve --port 8000               # 后端
cd frontend && npm install && npm run dev      # 前端 → http://localhost:5173

# 运行测试
pytest tests/ -v
```

## 恢复对抗演示（答辩利器）

`scripts/recover.py` 是独立的文件雕刻恢复工具（纯标准库，无需项目依赖）：

```bash
# 一键对比演示：普通删除 100% 可恢复 vs 安全擦除 0% 可恢复
python scripts/recover.py demo

# 扫描磁盘镜像文件（无需管理员）
python scripts/recover.py scan <镜像文件> --output results/recovered

# 扫描真实卷（Windows 需管理员运行，真实恢复演示）
python scripts/recover.py scan "\\.\C:" --output results/recovered
```

原理：普通删除仅清除目录项，内容仍留在磁盘未分配区；工具按文件魔数（JPEG/ZIP/PDF 等）
与演示特征串（`SECRET_MARKER_*`）扫描并提取残留内容，从而实证「删除 ≠ 销毁」。

## 实验结论

### 恢复对比（普通删除 vs 安全擦除）

| 处理方式 | 可恢复率 | 特征命中 |
|---------|---------|---------|
| 普通删除（仅清索引） | **100%**（11/11） | 72 |
| 安全擦除 single ×1 | **0%**（0/11） | 0 |
| 安全擦除 dod3 ×3 | **0%**（0/11） | 0 |
| 安全擦除 random_n ×3 | **0%**（0/11） | 0 |

### 性能（吞吐峰值 558.7 MB/s）

| 规模 | single | dod3 ×3 | random_n ×5 |
|------|--------|---------|-------------|
| 1 MB | 8 ms | 13 ms | 18 ms |
| 10 MB | 23 ms | 42 ms | 65 ms |
| 100 MB | 179 ms | 350 ms | 551 ms |

批量 1000 个 1 KB 文件约 7.4 s（平均 7.4 ms/个）；100 MB 三遍覆写 350 ms，满足性能需求。

完整数据与图表见 [`results/`](results/)，实验报告见 [`项目报告.docx`](项目报告.docx)。

## 目录结构

```text
├── start.bat / start.py  # 一键启动脚本
├── main.py               # CLI 入口
├── 项目报告.docx          # 项目报告
├── app/                  # 主流程编排 + FastAPI 后端
│   ├── models.py         # 数据模型（接口契约）
│   ├── config.py         # 白名单与配置
│   ├── orchestrator.py   # 业务编排
│   └── api/server.py     # FastAPI 路由
├── eraser/               # 擦除引擎（成员 B）
├── proof/                # 销毁证明（成员 C）
├── audit/                # 审计日志（成员 C）
├── frontend/             # Vue 前端（成员 D）
├── scripts/              # 实验脚本与恢复工具（成员 D）
│   ├── recover.py        # 文件雕刻恢复工具
│   ├── exp_recover.py    # 恢复对比实验
│   ├── exp_perf.py       # 性能实验
│   └── generate_samples.py
├── tests/                # 单元与集成测试（49 用例）
├── data/                 # 运行时数据（销毁记录、审计日志）
├── results/              # 实验输出（表格、图表、报告）
├── interfaces.md         # 接口契约（必读）
└── config.json           # 路径白名单等配置
```

## 安全机制

1. **多轮覆写擦除**：单遍随机 / 三遍 DoD 风格 / N 遍随机，每轮 `flush + fsync` 后删除文件；
2. **销毁证明哈希链**：`record_hash = SHA-256(canonical_json(payload) ‖ prev_hash)`，逐条衔接，可检测篡改并定位；
3. **审计日志**：全部操作（扫描/擦除/校验/导出）留痕，JSONL 存储；
4. **路径白名单**：仅允许擦除 `config.json` 中 `whitelist_roots` 下的路径，系统目录列入拒绝列表；
5. **二次确认**：扫描后生成一次性 `confirm_token` 由服务端持有，擦除时按令牌取回扫描清单（不信任客户端路径）；CLI 另有交互式 `YES` 确认。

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
