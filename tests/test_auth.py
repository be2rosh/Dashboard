import pytest

from utils.auth import hash_password, verify_password


def test_hash_password_round_trip():
    salt, digest = hash_password("Correct horse battery staple")
    assert verify_password("Correct horse battery staple", salt, digest)
    assert not verify_password("incorrect", salt, digest)


def test_hash_password_rejects_blank_password():
    with pytest.raises(ValueError):
        hash_password("")


def test_hash_password_rejects_weak_iteration_count():
    with pytest.raises(ValueError):
        hash_password("test-password", iterations=1)


def test_verify_rejects_malformed_values():
    assert not verify_password("test", "not-base64!", "also-not-base64!")
    assert not verify_password("test", "MDEyMzQ1Njc4OWFiY2RlZg==", "YQ==")
    assert not verify_password("test", "MDEyMzQ1Njc4OWFiY2RlZg==", "YQ==", iterations=1)
