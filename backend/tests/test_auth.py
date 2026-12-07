import time

from tahta_uykuda.auth import hash_password, make_token, read_token, verify_password


def test_password_hash_roundtrip():
    h = hash_password("doğru-parola")
    assert h.startswith("pbkdf2_sha256$") and "doğru" not in h
    assert verify_password("doğru-parola", h)
    assert not verify_password("yanlış", h)


def test_token_signature_and_expiry():
    secret = b"x" * 32
    tok = make_token(secret, "ayse", "teacher")
    assert read_token(secret, tok)["r"] == "teacher"
    assert read_token(b"y" * 32, tok) is None
    body, sig = tok.split(".")
    assert read_token(secret, body[:-2] + "AA." + sig) is None
    assert read_token(secret, make_token(secret, "a", "admin", ttl=-5)) is None
