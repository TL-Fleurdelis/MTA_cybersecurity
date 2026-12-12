"""Kiểm thử lớp 1: xác thực thông điệp (HMAC-SHA256 và Ed25519)."""
import pytest

from robot import make_credentials, sign, verify

PKT = {"id": 3, "seq": 7, "timestamp": 12.0, "x": 10.5, "y": -4.25, "vx": 1.0, "vy": 0.5,
       "heading": 0.46, "battery": 77.3, "mode": 0, "task_id": 5}


@pytest.mark.parametrize("scheme", ["hmac", "ed25519"])
def test_valid_signature(scheme):
    sk, vk = make_credentials(3, 0, scheme)
    assert verify(sign(dict(PKT), sk), vk)


@pytest.mark.parametrize("scheme", ["hmac", "ed25519"])
@pytest.mark.parametrize("field,value", [("x", 25.5), ("battery", 99.0), ("mode", 2),
                                         ("task_id", 9), ("seq", 8), ("heading", 1.0)])
def test_tampered_field_rejected(scheme, field, value):
    sk, vk = make_credentials(3, 0, scheme)
    p = sign(dict(PKT), sk)
    p[field] = value
    assert not verify(p, vk)


@pytest.mark.parametrize("scheme", ["hmac", "ed25519"])
def test_wrong_key_rejected(scheme):
    sk, _ = make_credentials(3, 0, scheme)
    _, other_vk = make_credentials(4, 0, scheme)
    assert not verify(sign(dict(PKT), sk), other_vk)


@pytest.mark.parametrize("bad", [{}, {"sig": "zz"}, {"sig": ""}])
def test_malformed_packet_rejected(bad):
    _, vk = make_credentials(3, 0, "hmac")
    p = dict(PKT)
    p.pop("x")
    p.update(bad)
    assert not verify(p, vk)


def test_ed25519_verifier_cannot_forge():
    """Bên nhận chỉ giữ khóa công khai, không có phương thức ký -> chống chối bỏ."""
    _, vk = make_credentials(3, 0, "ed25519")
    assert not hasattr(vk, "sign")
