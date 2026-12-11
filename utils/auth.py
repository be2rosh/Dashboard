"""Password hashing helpers for the RevenueOS Admin login."""
import base64
import hashlib
import hmac
import secrets

DEFAULT_ITERATIONS = 600_000
MIN_ITERATIONS = 100_000
MAX_ITERATIONS = 2_000_000


def hash_password(password: str, iterations: int = DEFAULT_ITERATIONS) -> tuple[str, str]:
    """Return a fresh base64 salt and PBKDF2-HMAC-SHA256 password hash."""
    if not isinstance(password, str) or not password:
        raise ValueError("Password must be a non-empty string.")
    rounds = int(iterations)
    if not MIN_ITERATIONS <= rounds <= MAX_ITERATIONS:
        raise ValueError("PBKDF2 iterations are outside the permitted range.")
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, rounds)
    return base64.b64encode(salt).decode("ascii"), base64.b64encode(digest).decode("ascii")


def verify_password(
    password: str,
    salt_b64: str,
    expected_hash_b64: str,
    iterations: int = DEFAULT_ITERATIONS,
) -> bool:
    """Verify a password using PBKDF2-HMAC-SHA256."""
    if not isinstance(password, str) or not isinstance(salt_b64, str) or not isinstance(expected_hash_b64, str):
        return False
    try:
        rounds = int(iterations)
        if not MIN_ITERATIONS <= rounds <= MAX_ITERATIONS:
            return False
        salt = base64.b64decode(salt_b64, validate=True)
        expected = base64.b64decode(expected_hash_b64, validate=True)
        if len(salt) < 16 or len(expected) != hashlib.sha256().digest_size:
            return False
        actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, rounds)
        return hmac.compare_digest(actual, expected)
    except (ValueError, TypeError):
        return False
