"""数据模型 —— 全项目唯一数据结构来源（A 维护，字段名冻结）。

详见 interfaces.md 第 2 节。任何模块不得另行定义同名结构。
"""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field


class AlgoType(str, Enum):
    """擦除算法类型。"""

    SINGLE = "single"      # 算法 A：单遍随机字节覆写
    DOD3 = "dod3"          # 算法 B：三遍 0x00 → 随机 → 0xFF
    RANDOM_N = "random_n"  # 算法 C：N 遍随机覆写（rounds 指定 N）


class EraseResult(BaseModel):
    """单文件擦除结果（B 返回）。"""

    path: str
    algo: AlgoType
    rounds: int
    sha256_before: str
    size_bytes: int
    elapsed_ms: int
    success: bool
    error: str | None = None


class DestroyRecord(BaseModel):
    """销毁证明记录（C 生成）。"""

    file: EraseResult
    timestamp: str
    operator: str
    prev_hash: str
    record_hash: str
    signature: str | None = None


class AuditEvent(BaseModel):
    """审计事件（C 记录）。"""

    timestamp: str
    operator: str
    action: str  # scan | erase | verify | export | startup
    target: str
    result: str  # success | failure | denied
    detail: str | None = None


class ScanItem(BaseModel):
    """扫描到的单个文件。"""

    path: str
    size_bytes: int
    ext: str
    risk_level: str = "normal"  # high | normal


class ScanResult(BaseModel):
    """扫描结果 + 二次确认令牌。"""

    root: str
    files: list[ScanItem] = Field(default_factory=list)
    total_size: int = 0
    confirm_token: str = ""


class VerifyResult(BaseModel):
    """哈希链校验结果。"""

    valid: bool
    total: int
    broken_at: int | None = None
    detail: str


class TaskStatus(BaseModel):
    """异步擦除任务状态（FastAPI 轮询用）。"""

    task_id: str
    state: str = "pending"  # pending | running | done | failed
    progress: float = 0.0
    current_file: str | None = None
    results: list[EraseResult] = Field(default_factory=list)
    records: list[DestroyRecord] = Field(default_factory=list)
    error: str | None = None
