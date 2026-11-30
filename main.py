"""CLI 入口（A 维护）。

用法示例：
    python main.py scan ./samples
    python main.py erase ./samples --algo dod3 --rounds 3 --operator A --yes
    python main.py verify
    python main.py export --format csv --output results/records.csv
    python main.py audit --limit 50
    python main.py serve --port 8000
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

# 保证从任意工作目录运行都能找到包
sys.path.insert(0, str(Path(__file__).resolve().parent))

from app.models import AlgoType  # noqa: E402


def _fmt_size(n: int) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} TB"


def cmd_scan(args) -> int:
    from app.orchestrator import scan_paths

    try:
        result = scan_paths(args.path, recursive=not args.no_recursive)
    except PermissionError as e:
        print(f"[拒绝] {e}")
        return 2
    except FileNotFoundError as e:
        print(f"[错误] {e}")
        return 1

    print(f"扫描目标: {result.root}")
    print(f"共 {len(result.files)} 个文件，总大小 {_fmt_size(result.total_size)}")
    print(f"确认令牌: {result.confirm_token}")
    print("-" * 60)
    for item in result.files:
        mark = "⚠" if item.risk_level == "high" else " "
        print(f" {mark} {_fmt_size(item.size_bytes):>10}  {item.path}")
    return 0


def cmd_erase(args) -> int:
    from app.orchestrator import erase_targets, scan_paths

    try:
        scan = scan_paths(args.path, recursive=not args.no_recursive)
    except PermissionError as e:
        print(f"[拒绝] {e}")
        return 2
    except FileNotFoundError as e:
        print(f"[错误] {e}")
        return 1

    if not scan.files:
        print("未发现可擦除文件。")
        return 0

    algo = AlgoType(args.algo)
    print(f"即将以算法 [{algo.value}] x {args.rounds} 遍擦除 {len(scan.files)} 个文件：")
    for item in scan.files:
        print(f"  {item.path}")
    print(f"总计: {_fmt_size(scan.total_size)}")

    if not args.yes:
        answer = input("\n此操作不可恢复！输入 YES 确认执行: ").strip()
        if answer != "YES":
            print("已取消，未修改任何文件。")
            return 0

    def on_done(idx, total, result):
        status = "OK " if result.success else "FAIL"
        print(f"  [{idx}/{total}] {status} {result.path}"
              + (f"  ({result.error})" if result.error else ""))

    records = erase_targets(
        scan, algo=algo, rounds=args.rounds,
        operator=args.operator, confirm_token=scan.confirm_token,
        on_file_done=on_done,
    )
    ok = sum(1 for r in records if r.file.success)
    fail = len(records) - ok
    print(f"\n完成：成功 {ok}，失败 {fail}。销毁记录已写入。")
    return 0 if fail == 0 else 1


def cmd_verify(args) -> int:
    from app.orchestrator import run_verify

    record_file = Path(args.record_file) if args.record_file else None
    result = run_verify(record_file)
    status = "✓ 校验通过" if result.valid else "✗ 校验失败"
    print(f"{status}（共 {result.total} 条记录）")
    print(f"详情: {result.detail}")
    return 0 if result.valid else 1


def cmd_export(args) -> int:
    from app.orchestrator import run_export

    output = Path(args.output) if args.output else Path(f"data/destroy_records.{args.format}")
    path = run_export(args.format, output)
    print(f"已导出: {path}")
    return 0


def cmd_audit(args) -> int:
    from audit import export_log, query_events

    if args.export:
        path = export_log(Path(args.export), fmt=args.format)
        print(f"已导出审计日志: {path}")
        return 0

    events = query_events(action=args.action, operator=args.operator, limit=args.limit)
    if not events:
        print("无审计事件。")
        return 0
    print(f"共 {len(events)} 条事件（时间倒序）：")
    print("-" * 70)
    for ev in events:
        detail = f"  {ev.detail}" if ev.detail else ""
        print(f"{ev.timestamp}  [{ev.action:<6}] {ev.result:<8} {ev.target}{detail}")
    return 0


def cmd_serve(args) -> int:
    import uvicorn

    print(f"启动 FastAPI 服务: http://{args.host}:{args.port}")
    print(f"API 文档: http://{args.host}:{args.port}/docs")
    uvicorn.run("app.api.server:app", host=args.host, port=args.port, reload=args.reload)
    return 0


def cmd_init_samples(args) -> int:
    script = Path(__file__).parent / "scripts" / "generate_samples.py"
    if not script.exists():
        print("[错误] scripts/generate_samples.py 尚未提供（成员 D 负责）。")
        return 1
    import subprocess

    return subprocess.call([sys.executable, str(script), "--output", args.output])


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="secure-erase",
        description="面向敏感文件的安全擦除与销毁验证工具",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_scan = sub.add_parser("scan", help="扫描目标目录/文件")
    p_scan.add_argument("path", help="目标路径")
    p_scan.add_argument("--no-recursive", action="store_true", help="不递归子目录")
    p_scan.set_defaults(func=cmd_scan)

    p_erase = sub.add_parser("erase", help="安全擦除目标")
    p_erase.add_argument("path", help="目标路径")
    p_erase.add_argument("--algo", choices=[a.value for a in AlgoType], default="dod3",
                         help="擦除算法（默认 dod3）")
    p_erase.add_argument("--rounds", type=int, default=3, help="覆写遍数（random_n 时生效）")
    p_erase.add_argument("--operator", default=None, help="操作者标识")
    p_erase.add_argument("--yes", action="store_true", help="跳过交互确认")
    p_erase.add_argument("--no-recursive", action="store_true", help="不递归子目录")
    p_erase.set_defaults(func=cmd_erase)

    p_verify = sub.add_parser("verify", help="校验销毁证明哈希链")
    p_verify.add_argument("record_file", nargs="?", default=None, help="销毁记录文件路径")
    p_verify.set_defaults(func=cmd_verify)

    p_export = sub.add_parser("export", help="导出销毁记录报告")
    p_export.add_argument("--format", choices=["json", "csv"], default="json")
    p_export.add_argument("--output", "-o", default=None, help="输出文件路径")
    p_export.set_defaults(func=cmd_export)

    p_audit = sub.add_parser("audit", help="查看/导出审计日志")
    p_audit.add_argument("--action", default=None, help="按操作类型过滤")
    p_audit.add_argument("--operator", default=None, help="按操作者过滤")
    p_audit.add_argument("--limit", type=int, default=50, help="返回条数")
    p_audit.add_argument("--export", default=None, help="导出到文件路径")
    p_audit.add_argument("--format", choices=["jsonl", "csv"], default="jsonl")
    p_audit.set_defaults(func=cmd_audit)

    p_serve = sub.add_parser("serve", help="启动 FastAPI 后端服务")
    p_serve.add_argument("--host", default="127.0.0.1")
    p_serve.add_argument("--port", type=int, default=8000)
    p_serve.add_argument("--reload", action="store_true", help="开发模式自动重载")
    p_serve.set_defaults(func=cmd_serve)

    p_init = sub.add_parser("init-samples", help="生成测试样本数据")
    p_init.add_argument("--output", default="samples", help="输出目录")
    p_init.set_defaults(func=cmd_init_samples)

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    if args.command == "erase" and not args.operator:
        from app.config import load_config
        args.operator = load_config().operator_default
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
