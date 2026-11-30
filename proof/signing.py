"""本机密钥签名（可选加分项）—— Ed25519 签名，密钥落盘到 data/signing_key.pem。

设计要点：
1. cryptography 库缺失时所有函数静默降级（sign 返回 None），不影响主流程；
2. 签名对象与哈希链一致：canonical_json(payload) + prev_hash（不含 signature 字段本身）；
3. 私钥只存本机 data/ 目录，不入 git。
"""

from __future__ import annotations

import base64
import json

from .config import signing_key_path

try:
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import (
        Ed25519PrivateKey,
        Ed25519PublicKey,
    )
    _HAS_CRYPTO = True
except ImportError:  # cryptography 未安装 → 签名功能降级
    _HAS_CRYPTO = False


def _load_or_create_private_key():
    """加载本机私钥；不存在则生成并保存（PEM，无口令）。失败返回 None。"""
    if not _HAS_CRYPTO:
        return None
    key_path = signing_key_path()
    try:
        key_path.parent.mkdir(parents=True, exist_ok=True)
        if key_path.exists():
            return serialization.load_pem_private_key(
                key_path.read_bytes(), password=None
            )
        key = Ed25519PrivateKey.generate()
        key_path.write_bytes(
            key.private_bytes(
                encoding=serialization.Encoding.PEM,
                format=serialization.PrivateFormat.PKCS8,
                encryption_algorithm=serialization.NoEncryption(),
            )
        )
        return key
    except Exception:
        return None


def sign_data(data: str) -> str | None:
    """对字符串签名，返回 base64 编码签名；不可用时返回 None。"""
    key = _load_or_create_private_key()
    if key is None:
        return None
    try:
        raw = key.sign(data.encode("utf-8"))
        return base64.b64encode(raw).decode("ascii")
    except Exception:
        return None


def verify_signature(record) -> bool:
    """验真一条 DestroyRecord 的签名。

    规则：
    - signature 为空 → False（未签名不算验真通过）；
    - 用本机公钥重签验证：sign(canonical_json(payload) + prev_hash)。
    """
    if not _HAS_CRYPTO or record.signature is None:
        return False
    try:
        key = _load_or_create_private_key()
        if key is None:
            return False
        payload = {
            **record.file.model_dump(mode="json"),
            "timestamp": record.timestamp,
            "operator": record.operator,
        }
        data = json.dumps(
            payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")
        ) + record.prev_hash
        pub = key.public_key()
        pub.verify(base64.b64decode(record.signature), data.encode("utf-8"))
        return True
    except Exception:
        return False
