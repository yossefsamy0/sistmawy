"""Offline licensing: trial + device-bound activation keys.

Keys are Ed25519-signed payloads. Only the PUBLIC key lives in the app,
so publishing the source does not let anyone forge keys; the private
key stays in Youssef's own key-generator tool, never in this repo.
Activation needs no internet: the shop reads its device code, Youssef
generates a key for that code, the shop pastes it in settings.
"""
import base64
import hashlib
import json
import os
import platform
import socket
import uuid
from datetime import date, timedelta

# Ed25519 public key (hex). Private half is NOT in this repository.
PUBLIC_KEY_HEX = "8fe0635c17c338f633367387a2becb4fac8c875dab1e92c979b82e8a63017ff9"

TRIAL_DAYS = 14
PLANS = {"basic": "أساسي", "pro": "احترافي", "trial": "تجريبي"}
# Features the basic plan does not include (trial gets everything).
PRO_FEATURES = {"debts", "supplier_debts", "closing", "export",
                "wholesale", "labels", "tax"}

# --- Ed25519 verification (RFC 8032, pure python, verify only) ---
_Q = 2 ** 255 - 19
_L = 2 ** 252 + 27742317777372353535851937790883648493
_D = (-121665 * pow(121666, _Q - 2, _Q)) % _Q
_I = pow(2, (_Q - 1) // 4, _Q)


def _xrecover(y):
    xx = (y * y - 1) * pow(_D * y * y + 1, _Q - 2, _Q)
    x = pow(xx, (_Q + 3) // 8, _Q)
    if (x * x - xx) % _Q != 0:
        x = (x * _I) % _Q
    if x % 2 != 0:
        x = _Q - x
    return x


_BY = (4 * pow(5, _Q - 2, _Q)) % _Q
_B = (_xrecover(_BY), _BY)


def _edwards(P, Q):
    x1, y1 = P
    x2, y2 = Q
    denom = pow(1 + _D * x1 * x2 * y1 * y2, _Q - 2, _Q)
    x3 = (x1 * y2 + x2 * y1) * denom % _Q
    denom = pow(1 - _D * x1 * x2 * y1 * y2, _Q - 2, _Q)
    y3 = (y1 * y2 + x1 * x2) * denom % _Q
    return x3, y3


def _scalarmult(P, e):
    if e == 0:
        return (0, 1)
    Q = _scalarmult(P, e // 2)
    Q = _edwards(Q, Q)
    if e & 1:
        Q = _edwards(Q, P)
    return Q


def _decode_int(s):
    return int.from_bytes(s, "little")


def _decode_point(s):
    y = _decode_int(s) & ((1 << 255) - 1)
    x = _xrecover(y)
    if x & 1 != (s[31] >> 7):
        x = _Q - x
    return (x, y)


def _encode_point(P):
    x, y = P
    bits = [(y >> i) & 1 for i in range(255)] + [x & 1]
    return bytes(sum(bits[i * 8 + j] << j for j in range(8))
                 for i in range(32))


def ed25519_verify(public_key, message, signature):
    """True if signature is a valid Ed25519 signature of message."""
    try:
        if len(public_key) != 32 or len(signature) != 64:
            return False
        R = _decode_point(signature[:32])
        A = _decode_point(public_key)
        S = _decode_int(signature[32:])
        if S >= _L:
            return False
        h = _decode_int(hashlib.sha512(
            signature[:32] + public_key + message).digest())
        return _scalarmult(_B, S) == _edwards(R, _scalarmult(A, h))
    except Exception:
        return False


# --- Device code ---
def _machine_id():
    """Stable per-device identifier; Windows MachineGuid when available."""
    try:
        import winreg
        with winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE,
                r"SOFTWARE\Microsoft\Cryptography") as key:
            return str(winreg.QueryValueEx(key, "MachineGuid")[0])
    except Exception:
        pass
    return f"{socket.gethostname()}|{uuid.getnode()}|{platform.machine()}"


def device_code(machine_id=None):
    """Short code the shop reads out, e.g. A1B2-C3D4-E5F6."""
    digest = hashlib.sha256(
        ("SISTMAWY|" + (machine_id or _machine_id())).encode()).hexdigest()
    raw = digest[:12].upper()
    return "-".join(raw[i:i + 4] for i in range(0, 12, 4))


def _b32decode(text):
    text = text.strip().upper().replace("-", "").replace(" ", "")
    return base64.b32decode(text + "=" * (-len(text) % 8))


def parse_key(key_text):
    """Verify a key's signature; return payload dict or raise ValueError."""
    parts = (key_text or "").strip().split(".")
    if len(parts) != 3 or parts[0].upper() != "SIST1":
        raise ValueError("مفتاح التفعيل مش بصيغة صحيحة. انسخه كامل زي ما وصلك.")
    try:
        payload_bytes = _b32decode(parts[1])
        signature = _b32decode(parts[2])
        payload = json.loads(payload_bytes.decode("utf-8"))
    except Exception:
        raise ValueError("مفتاح التفعيل تالف أو ناقص. انسخه كامل زي ما وصلك.")
    public = bytes.fromhex(PUBLIC_KEY_HEX)
    if not ed25519_verify(public, payload_bytes, signature):
        raise ValueError("مفتاح التفعيل غير صحيح. اتأكد إنك نسخته كامل.")
    if payload.get("plan") not in ("basic", "pro"):
        raise ValueError("مفتاح التفعيل لباقة غير معروفة")
    return payload


def license_status(conn, today=None, machine_id=None):
    """{'state': trial|active|expired, 'plan', 'days_left', 'device', ...}

    Trial starts on first run (stored once). An activated key is checked
    against this device and its expiry every start, fully offline, so a
    paying shop is never blocked by a cut internet connection.
    """
    from . import core
    today = today or date.today()
    code = device_code(machine_id)
    key_text = core.get_setting(conn, "license_key", "")
    if key_text:
        try:
            payload = parse_key(key_text)
        except ValueError:
            return {"state": "expired", "plan": None, "days_left": 0,
                    "device": code, "reason": "مفتاح التفعيل المحفوظ غير صحيح"}
        if payload.get("device") != code:
            return {"state": "expired", "plan": payload.get("plan"),
                    "days_left": 0, "device": code,
                    "reason": "المفتاح ده متفعل على جهاز تاني"}
        expires = payload.get("expires")  # ISO date or None = lifetime
        if expires:
            try:
                left = (date.fromisoformat(expires) - today).days
            except ValueError:
                left = -1
            if left < 0:
                return {"state": "expired", "plan": payload.get("plan"),
                        "days_left": 0, "device": code, "expires": expires,
                        "reason": "اشتراكك خلص، جدد التفعيل عشان تكمل"}
            return {"state": "active", "plan": payload["plan"],
                    "days_left": left, "device": code, "expires": expires,
                    "shop": payload.get("shop", "")}
        return {"state": "active", "plan": payload["plan"],
                "days_left": None, "device": code, "expires": None,
                "shop": payload.get("shop", "")}
    start = core.get_setting(conn, "trial_start", "")
    if not start:
        start = today.isoformat()
        core.set_setting(conn, "trial_start", start)
    try:
        used = (today - date.fromisoformat(start)).days
    except ValueError:
        used = TRIAL_DAYS
    left = TRIAL_DAYS - used
    if left < 0:
        return {"state": "expired", "plan": "trial", "days_left": 0,
                "device": code, "reason": "النسخة التجريبية خلصت"}
    return {"state": "trial", "plan": "trial", "days_left": left,
            "device": code, "expires": (today + timedelta(days=left)).isoformat()}


def activate(conn, key_text, machine_id=None):
    """Store a key after verifying signature + device. Returns status."""
    from . import core
    payload = parse_key(key_text)
    if payload.get("device") != device_code(machine_id):
        raise ValueError(
            "المفتاح ده معمول لجهاز تاني. ابعت كود جهازك "
            f"({device_code(machine_id)}) واطلب مفتاح جديد.")
    core.set_setting(conn, "license_key", key_text.strip())
    core.audit(conn, "license", "license_activated",
               f"{payload['plan']} expires={payload.get('expires')}")
    return license_status(conn, machine_id=machine_id)


def feature_allowed(status, feature):
    if status["state"] == "expired":
        return False
    if status["plan"] in ("trial", "pro"):
        return True
    return feature not in PRO_FEATURES


def require_active(conn, machine_id=None):
    status = license_status(conn, machine_id=machine_id)
    if status["state"] == "expired":
        raise ValueError(
            (status.get("reason") or "الترخيص منتهي")
            + ". فعّل النسخة من الإعدادات عشان تكمل بيع وشراء، "
              "وبياناتك وتقاريرك زي ما هي.")
    return status
