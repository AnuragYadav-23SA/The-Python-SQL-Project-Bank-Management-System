"""PIN hashing and validation (PBKDF2-HMAC-SHA256 with per-user salt)."""
import hashlib
import hmac
import re
import secrets

ITERATIONS = 200_000
_PIN_RE = re.compile(r"^\d{4,6}$")


def validate_pin(pin: str) -> bool:
    return bool(_PIN_RE.match(pin or ""))


def hash_pin(pin: str, iterations: int = ITERATIONS) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", pin.encode(), bytes.fromhex(salt), iterations)
    return f"pbkdf2_sha256${iterations}${salt}${digest.hex()}"


def verify_pin(pin: str, stored: str) -> bool:
    try:
        _, iterations, salt, digest = stored.split("$")
        candidate = hashlib.pbkdf2_hmac(
            "sha256", pin.encode(), bytes.fromhex(salt), int(iterations)
        )
        return hmac.compare_digest(candidate.hex(), digest)
    except (ValueError, TypeError):
        return False
