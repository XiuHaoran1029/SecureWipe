# 缺陷与错误记录（成员 D 测试视角）

> 来源：`tests/test_functional.py`、`scripts/exp_*.py` 联调过程，以及 Web 界面端到端演示。
> 分级：P1 阻断/安全 · P2 影响交付 · P3 体验/健壮性。
> 环境：Windows 11 · Python 3.13.14 · FastAPI 0.1.0 · Vue 3 + Vite 5。

---

## 一、产品缺陷（待修复）

| ID | 级别 | 位置 | 现象 | 影响 | 建议修复 | 状态 |
|----|------|------|------|------|----------|------|
| **P1** | 高（安全） | `app/api/server.py::api_erase` | 用请求体里的 `confirm_token` 反向构造 `ScanResult`：`SR(..., confirm_token=confirm_token)`，随后 `erase_targets(..., confirm_token=confirm_token)` 恒等成立 | **二次确认令牌形同虚设**：任意字符串 token 都能触发真实擦除（已实测：错误 token 仍返回 `done` 且文件被删除）。CLI 与 orchestrator 层校验正常 | 扫描时把 `token → (paths, 过期时间)` 存服务端字典，擦除时按 token 取回文件清单；或 token 改为 `HMAC(secret, root|count|nonce)`，服务端验签而非字符串比对 | 未修复，已用 `test_api_rejects_invalid_token`（xfail）锁定 |
| **P2** | 中 | `.gitignore` | `results/*` 全量忽略，仅保留 `.gitkeep` | 实验 CSV / PNG / 报告无法随仓库分发，A 打包时报告缺图，第三方 clone 后需自行重跑 | 增加例外：`!results/**/*.csv`、`!results/**/*.png`、`!results/**/*.md` | 未修复（属 A 的文件，已在交付说明中提出） |
| **P3** | 低 | `app/api/server.py::api_verify` | 优先接受客户端上传的 `records` 数组做校验 | 校验对象可被调用方替换，只能证明「这份数据未被改」，不能证明「记录库未被改」 | 默认走 `record_file`（服务端路径），`records` 仅作预览用途并明确提示 | 未修复 |
| **P4** | 低 | `app/api/server.py::api_erase` 异常分支 | `except PermissionError as e:` 与 `except Exception:` 只置 `state=failed`，丢弃 `e` 的详情 | 前端只能显示通用失败文案，用户无法判断是「令牌失效」还是「路径被拒」 | 给 `TaskStatus` 增加 `error: str \| None` 字段（需 A 同步接口文档） | 未修复 |
| **P5** | 低 | `app/api/server.py::api_erase` | 只校验 `paths` 非空，不校验这些路径是否来自同一次扫描（与 P1 同源） | 可绕过「先扫描再确认」的流程约束，直接对白名单内任意路径发起擦除 | 同 P1：文件清单以服务端 token 记录为准，忽略客户端 `paths` | 未修复 |
| **P6** | 中 | `tests/test_smoke.py::test_erase_mock_flow` | 冒烟测试直接 `scan_paths(samples)` 并擦除整目录 | 每跑一次 `pytest`，`samples/manifest.json` 与 `samples/.gitkeep` 就被真实删除：实验脚本因缺 manifest 失败、`git status` 出现删除、答辩演示数据被破坏（已实测复现） | 冒烟测试改用白名单内的独立目录（如 `data/testdata/_smoke/`），或测试结束自动 `init-samples` 重建 | 未修复（D 侧以 `python main.py init-samples` 兜底） |

### 复现 P1

```bash
python main.py serve &
curl -s -X POST http://127.0.0.1:8000/api/erase \
  -H "Content-Type: application/json" \
  -d '{"confirm_token":"totally-wrong","algo":"single","rounds":1,
       "operator":"attacker","paths":["<白名单内的真实文件>"]}'
# 返回 {"task_id": "..."}；轮询 /api/tasks/{id} 得到 state=done，文件已被删除
```

对应自动化用例：

```bash
pytest tests/test_functional.py::test_api_rejects_invalid_token -v   # 当前 xfail
pytest tests/test_functional.py::test_t4_cancel_confirmation_keeps_files -v  # orchestrator 层正常，pass
```

---

## 二、开发过程中发现并已修正的问题（D 自查）

| ID | 问题 | 原因 | 修正 |
|----|------|------|------|
| D-1 | 恢复实验初次统计「魔数命中」按整盘计数，同一镜像里两条记录的命中数完全一样 | 统计范围写成了整个镜像，命中无法归属到文件 | 改为按文件原占用区间 `data[offset:offset+size]` 扫描，逐文件归属（`scan_image`） |
| D-2 | 恢复实验真实文件层 0 行输出 | 样本路径漏了 `samples/` 前缀，`PROJECT_ROOT / path` 指向不存在的位置 | 统一改用 `SAMPLE_DIR / path`，并对缺失样本跳过 |
| D-3 | 性能报告出现「dod3 约 1.08×，接近理论 3 倍」的自相矛盾结论 | 结论文案写死，未跟随实测数据 | 结论改为完全由数据生成：按档位计算倍率、吞吐、批量均值，并标注固定开销影响 |
| D-4 | 界面路径列只剩公共前缀，看不到文件名 | 长路径用尾部省略号截断 | 拆成「文件名 + 目录」两行；同根目录下用相对路径（`relPath`） |
| D-5 | 性能/恢复图 x 轴标签被裁 | `tight_layout` 对旋转标签留白不足 | `savefig(..., bbox_inches="tight")` |
| D-6 | 100MB 档位曲线非单调（1 遍比 3 遍还慢） | 单次测量受后台 I/O 干扰 | 重复次数提升到 5 取中位数；`--report-only` 支持不重跑实验即可重出报告 |
| D-7 | 演示样本被 GUI 实验擦除后无法再演示 | 样本被真实删除 | `generate_samples.py` 幂等重建；演示前 `python main.py init-samples` |

---

## 三、环境与工具链错误（非产品缺陷）

| ID | 现象 | 处理 |
|----|------|------|
| E-1 | `git clone https://github.com/XiuHaoran1029/SecureWipe.git` 失败：`schannel: server closed abruptly` / `CONNECT tunnel failed, response 502` | 代理对 git 的 CONNECT 不通；改用 `git -c http.sslBackend=openssl -c http.proxy= clone`，可直接连通 |
| E-2 | 性能实验跑到批量 100 文件时进程被中断，提示 `[safe-delete][SAFE_DELETE_BULK_CONFIRM_REQUIRED] {"count":50,"threshold":50}` | 单条命令删除超过 50 个文件触发安全守卫；跑 1000 小文件实验需 `dangerouslyDisableSandbox`（仅对测试目录 `data/testdata/exp_perf` 生效，脚本结束即清理） |
| E-3 | `pip install -r requirements.txt` 后 `TestClient` 用例被 skip | `httpx` 未在 `requirements.txt` 中（A 的依赖清单），仅测试需要；已本地安装，并在用例里 `importorskip`，缺依赖时自动跳过 |
| E-4 | `npm install` 报代理相关错误 | 走系统代理可正常安装（约 35 s，31 个包）；离线环境可用已提交的 `package-lock.json` |
| E-5 | `pytest` 结束时报 `garbage-*: trash-failed [Errno 53]` | pytest 清理临时目录时与 safe-delete 的回收站机制冲突，不影响用例结果（48 passed / 1 xfailed） |

---

## 四、遗留风险

1. **P1 未修复前，Web 界面的二次确认只是 UI 约束**，不能作为安全边界；答辩演示时建议说明「令牌校验在 orchestrator 层生效，HTTP 层修复中」。
2. `results/` 不在版本库内（P2），报告引用图表时需确认本地已跑过实验脚本。
3. 性能数据与磁盘/杀毒软件强相关，跨机器复现只保证趋势，不保证绝对值。
4. P6 未修复前，每次 `pytest` 后都需重新执行 `python main.py init-samples`，否则 `samples/manifest.json` 缺失会导致 `exp_recover.py` 直接退出。
