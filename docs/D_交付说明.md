# 成员 D 交付说明（前端界面 + 测试实验）

> 分支：`dev/D-gui-tests` · 负责目录：`frontend/`、`scripts/`、`tests/test_functional.py`、`results/`
> 本文件只记录 D 的实现与复现方式，接口契约以 `interfaces.md` 为准。

---

## 一、交付清单

| 任务 | 交付物 | 状态 |
|------|--------|------|
| D1 四个面板 | `frontend/src/components/*.vue` + `App.vue` + `store.js` | ✅ 扫描→擦除→证明→审计全流程可点 |
| D2 进度与结果页 | `ErasePanel.vue`（进度条、逐文件状态、耗时/吞吐统计） | ✅ |
| D3 测试样本生成 | `scripts/generate_samples.py`（22 个样本 / 5 类 / 5MB 大文件） | ✅ |
| D4 恢复对比实验 | `scripts/exp_recover.py` → `results/exp_recover/` | ✅ 普通删除 100% 可恢复，擦除 0% |
| D5 性能实验 | `scripts/exp_perf.py` → `results/exp_perf/` | ✅ CSV + 两张 PNG + summary.md |
| D6 功能测试 | `tests/test_functional.py`（T1–T5 + API 端到端） | ✅ 10 用例（1 个已知缺陷哨兵） |
| D7 图表 | `results/**/*.png`（matplotlib，中文标签） | ✅ |

---

## 二、运行方式

### 1. Web 界面（答辩演示主路径）

```bash
pip install -r requirements.txt

# 终端 1：后端（Mock/真实引擎均可）
python main.py serve --port 8000

# 终端 2：前端
cd frontend && npm install && npm run dev     # http://localhost:5173
```

演示顺序：`python main.py init-samples` → 扫描页输入 `samples` → 全选 → 带入擦除 →
选 dod3 → 弹窗输入 `ERASE` 确认 → 观察进度 → 销毁证明页「校验哈希链」→ 审计日志页过滤 `erase`。

### 2. 实验脚本（可独立复现）

```bash
python scripts/generate_samples.py --output samples       # 或 python main.py init-samples
python scripts/exp_recover.py                            # 恢复对比，约 3 s
python scripts/exp_perf.py                               # 全量性能，约 5 min（1000 小文件占大头）
python scripts/exp_perf.py --quick                       # 快速版：1/10MB + 100 文件
python scripts/exp_perf.py --report-only                 # 用已有 CSV 重新出图/出报告
```

### 3. 测试

```bash
pytest tests/ -q            # 全量：48 passed, 1 xfailed
pytest tests/test_functional.py -v
```

---

## 三、前端实现要点

1. **跨面板状态**：`store.js` 用 `reactive` 存放扫描结果、选中文件、令牌、算法与最近任务，
   扫描页「带入擦除」直接切换标签并携带数据，避免用户手工复制令牌。
2. **二次确认**：`ConfirmDialog.vue` 要求输入 `ERASE` 才能点击确认，并列出文件数、大小、算法、令牌；
   后端令牌校验仍是最终防线（见第五节缺陷说明）。
3. **进度**：`POST /api/erase` 拿到 `task_id` 后每 400ms 轮询 `/api/tasks/{id}`，进度条按 `progress` 推进，
   同时前端独立计时，任务结束后展示成功/失败数、总耗时与平均吞吐。
4. **结果可读性**：路径列拆成「文件名 + 目录」两行，长公共前缀不再挤掉文件名；
   失败行整行标红并直接显示引擎返回的错误原因。
5. **销毁证明**：行内展开显示完整 `sha256_before` / `prev_hash` / `record_hash` / `signature`；
   校验失败自动跳到 `broken_at` 所在页并高亮该行。
6. **依赖为零**：只用 Vue 3 + 手写 CSS，不引入 UI 库，`npm install` 后离线可跑。

---

## 四、实验设计与结论

### 4.1 恢复对比实验（`results/exp_recover/`）

两层设计，避免「删除后无法用应用打开」被误当成「数据已销毁」：

- **真实文件系统层**（`real_fs.csv`）：普通删除与三种擦除后，文件对应用层一律不可见
  —— 说明应用层无法区分，差异发生在未分配簇。
- **模拟原始磁盘层**（`raw_image.csv`，主证据）：在单文件镜像上实现极简 FAT（4KB 索引 + 4KB 簇），
  样本字节真实写入数据区；普通删除只清索引，安全擦除用 `eraser.algorithms` 的真实算法
  覆写 + `fsync` 后再清索引；最后按文件原区间搜 `SECRET_MARKER_*` 特征串与文件魔数。

| 处理方式 | 可恢复 | 可恢复率 |
|---|---|---|
| 普通删除（仅清索引） | 11/11 | 100% |
| single ×1 | 0/11 | 0% |
| dod3 ×3 | 0/11 | 0% |
| random_n ×3 | 0/11 | 0% |

结论：普通删除只摘目录项，明文仍在盘上；覆写擦除后特征串与文件结构均不可检出。
局限（SSD FTL、快照、云副本）与 Recuva 手工复现步骤见 `results/exp_recover/report.md` 第五、六节。

### 4.2 性能实验（`results/exp_perf/`）

| 现象 | 数据 | 解读 |
|---|---|---|
| 固定开销主导小文件 | 1MB 单遍 234ms，100MB 单遍 629ms（数据量 100 倍，耗时 2.7 倍） | 每次 `fsync` 约 200ms 量级，小文件被固定成本吃掉 |
| 遍数成本 | dod3/single = 1.03×（1MB）、1.22×（10MB）、2.58×（100MB） | 文件越大越接近理论 3 倍 |
| 吞吐上限 | 159 MB/s（100MB / single） | 大文件才逼近介质带宽 |
| 批量小文件 | 1000 个 1KB：254.7s，平均 254.7ms/个 | 瓶颈是每文件元数据 + fsync，线性扩展无退化 |

> 环境：Windows 11 + Python 3.13；每次覆写后 `flush + os.fsync`，数值含擦除前 SHA-256 计算。
> 100MB 档位受后台 I/O 影响存在抖动，已用 5 次取中位数抑制。

---

## 五、已知问题与建议（需 A 处理）

> 完整清单（含复现步骤、已修正问题、环境错误）见 [`D_缺陷与问题记录.md`](D_缺陷与问题记录.md)。

1. **【安全缺陷】HTTP 层二次确认令牌失效**
   `app/api/server.py: api_erase()` 用请求体里的 `confirm_token` 反向构造 `ScanResult`：
   ```python
   scan = SR(root=..., files=items, confirm_token=confirm_token)
   ```
   随后 `erase_targets(..., confirm_token=confirm_token)` 恒等成立，令牌校验形同虚设，
   **传任意 token 都能擦除**。CLI 与 `orchestrator` 层校验正常（`tests/test_functional.py::test_t4` 通过）。
   建议：扫描时把 `token → paths/时间戳` 存入服务端字典（带过期），擦除时按 token 取回；
   或让 token 为 HMAC 签名，服务端校验签名而非比较字符串。
   当前 `test_api_rejects_invalid_token` 以 `xfail` 记录该缺陷，修复后会自动转为通过。
2. **`results/` 被 `.gitignore` 忽略**：实验数据与图片不会进仓库，报告需从本地 `results/` 取图。
   若希望随仓库分发，建议 A 在 `.gitignore` 增加 `!results/**/*.csv`、`!results/**/*.png`、`!results/**/*.md`。
3. **`/api/records/verify` 传全量记录**：记录很多时请求体会变大，后续可改为按 `record_file` 校验。

---

## 六、验收对照（任务说明书 §12）

- [x] 一键启动、离线演示：`main.py serve` + `npm run dev`，全程不依赖外网
- [x] 多轮覆写擦除 + 销毁证明 + 审计（B/C 模块已就位，D 的前端串起全流程）
- [x] 普通删除 vs 安全擦除恢复对比实验（`results/exp_recover/`）
- [x] 功能/安全/性能三类可复现记录（`tests/test_functional.py`、两份实验报告）
- [x] 全程模拟数据，`samples/` 由脚本生成，无真实敏感信息
