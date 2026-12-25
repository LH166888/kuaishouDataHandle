"""Offline license verification. No signing material or persistent state."""
import base64
import hashlib
import json
import re
from datetime import date, datetime
from uuid import UUID

from cryptography.exceptions import InvalidSignature, UnsupportedAlgorithm
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

PRODUCT = 'KuaishouDataHandle'
SCHEMA = 1
MAX_BYTES = 16384
_FIELDS = {'schema', 'product', 'license_id', 'customer', 'device_id', 'issued_at', 'expires_on'}


def device_id() -> str:
    """Hash only the Windows installation UUID, using the native registry view."""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r'SOFTWARE\Microsoft\Cryptography',
                            0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as key:
            guid = UUID(winreg.QueryValueEx(key, 'MachineGuid')[0].strip())
        if not guid.int:
            raise ValueError
    except (ImportError, OSError, AttributeError, ValueError, TypeError):
        raise ValueError('无法读取有效的 Windows 安装标识，请联系管理员。') from None
    return hashlib.sha256(f'{PRODUCT}:v1:{guid}'.encode('ascii')).hexdigest()


def canonical(payload: dict) -> bytes:
    return json.dumps(payload, sort_keys=True, ensure_ascii=False,
                      separators=(',', ':'), allow_nan=False).encode('utf-8')


def _unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError('重复字段')
    return obj


def _today():
    return date.today()


def validate(payload: dict, device: str):
    if type(payload) is not dict or set(payload) != _FIELDS:
        raise ValueError('授权字段不完整或存在未知字段。')
    if type(payload['schema']) is not int or payload['schema'] != SCHEMA:
        raise ValueError('不支持该授权版本。')
    if payload['product'] != PRODUCT:
        raise ValueError('该授权不适用于本产品。')
    customer = payload['customer']
    if (not isinstance(customer, str) or not 1 <= len(customer) <= 100 or
            not customer.isprintable() or customer != customer.strip()):
        raise ValueError('用户名称或编号无效。')
    if not isinstance(device, str) or not re.fullmatch('[a-f0-9]{64}', device):
        raise ValueError('机器码必须是 64 位小写十六进制字符串。')
    if payload['device_id'] != device:
        raise ValueError('授权与当前电脑不匹配，请重新申请。')
    try:
        uid = UUID(payload['license_id'])
        if str(uid) != payload['license_id'] or uid.version != 4:
            raise ValueError
        stamp = payload['issued_at']
        if not re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z', stamp):
            raise ValueError
        issued = datetime.fromisoformat(stamp).astimezone().date()
        end = payload['expires_on']
        expiry = None if end is None else date.fromisoformat(end)
        if expiry is not None and expiry.isoformat() != end:
            raise ValueError
    except (TypeError, ValueError, AttributeError, OverflowError, OSError):
        raise ValueError('授权编号或日期格式错误，日期应为 YYYY-MM-DD。') from None
    today = _today()
    if today < issued:
        raise ValueError('本机日期早于签发日期，请检查系统时间。')
    if expiry is not None and today > expiry:
        raise ValueError('授权已过期，请重新申请。')


def verify(raw: bytes, public: bytes, device: str) -> dict:
    if not isinstance(raw, bytes) or not 1 <= len(raw) <= MAX_BYTES:
        raise ValueError('授权文件为空或过大。')
    try:
        payload = json.loads(raw.decode('utf-8'), object_pairs_hook=_unique)
        if not isinstance(payload, dict) or set(payload) != _FIELDS | {'signature'}:
            raise ValueError
        sig = payload.pop('signature')
        signature = base64.b64decode(sig, validate=True)
        if len(signature) != 64 or base64.b64encode(signature).decode('ascii') != sig:
            raise ValueError
        data = canonical(payload)
    except (ValueError, TypeError, RecursionError, OverflowError):
        raise ValueError('授权文件格式错误，请导入原始 .lic 文件。') from None
    try:
        if not isinstance(public, bytes):
            raise ValueError
        key = serialization.load_pem_public_key(public)
        if not isinstance(key, Ed25519PublicKey):
            raise ValueError
    except (TypeError, ValueError, UnsupportedAlgorithm):
        raise ValueError('客户端授权公钥配置无效，请联系管理员。') from None
    try:
        key.verify(signature, data)
    except InvalidSignature:
        raise ValueError('签名验证失败，请检查授权来源和文件完整性。') from None
    validate(payload, device)
    return payload
