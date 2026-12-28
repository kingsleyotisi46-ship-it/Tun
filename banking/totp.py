"""TOTP utilities for Google Authenticator and compatible authenticator apps."""
import base64
import hashlib
import hmac
import io
import secrets
import struct
import time
from urllib.parse import quote

from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings


def _fernet():
    # Derive a dedicated encryption key from Django's SECRET_KEY. Keep SECRET_KEY
    # stable across deployments or existing authenticator secrets cannot be decrypted.
    material = hashlib.sha256(
        (settings.SECRET_KEY + ":offshorebank-totp-v1").encode("utf-8")
    ).digest()
    return Fernet(base64.urlsafe_b64encode(material))


def generate_secret():
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")


def encrypt_secret(secret):
    return _fernet().encrypt(secret.encode("ascii")).decode("ascii")


def decrypt_secret(encrypted_secret):
    if not encrypted_secret:
        return ""
    try:
        return _fernet().decrypt(encrypted_secret.encode("ascii")).decode("ascii")
    except (InvalidToken, ValueError, UnicodeError):
        return ""


def provisioning_uri(secret, account_name, issuer="Offshore Bank"):
    label = quote(f"{issuer}:{account_name}")
    params = f"secret={secret}&issuer={quote(issuer)}&algorithm=SHA1&digits=6&period=30"
    return f"otpauth://totp/{label}?{params}"


def _code_for_counter(secret, counter):
    padded = secret + ("=" * ((8 - len(secret) % 8) % 8))
    key = base64.b32decode(padded, casefold=True)
    digest = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    binary = struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF
    return f"{binary % 1_000_000:06d}"


def matching_counter(secret, token, now=None, last_counter=-1, window=1):
    token = str(token or "").strip()
    if len(token) != 6 or not token.isdigit():
        return None
    current = int((time.time() if now is None else now) // 30)
    for counter in range(current - window, current + window + 1):
        if counter > last_counter and hmac.compare_digest(_code_for_counter(secret, counter), token):
            return counter
    return None


def qr_data_uri(uri):
    import qrcode

    image = qrcode.make(uri)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    encoded = base64.b64encode(buffer.getvalue()).decode("ascii")
    return f"data:image/png;base64,{encoded}"
