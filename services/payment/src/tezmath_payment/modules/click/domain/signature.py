"""Click request signature check (MD5 is mandated by the Click protocol)."""

import hashlib


def click_sign_matches(
    *,
    click_trans_id: int,
    service_id: int,
    merchant_trans_id: str,
    amount: float,
    action: int,
    sign_time: str,
    sign_string: str,
    secret_key: str,
) -> bool:
    key = f"{click_trans_id}{service_id}{secret_key}{merchant_trans_id}{amount}{action}{sign_time}"
    expected = hashlib.md5(key.encode(), usedforsecurity=False).hexdigest()
    return expected == sign_string
