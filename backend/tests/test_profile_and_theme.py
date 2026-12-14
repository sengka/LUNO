"""Profil düzenleme, avatar yükleme ve tema tercihi testleri (US-028, US-049, #333, #357)."""

from app.core.security import create_access_token, get_password_hash
from app.models.user import SystemRole, User


def _create_user_with_headers(db, email: str, full_name: str = "Ayşe Yılmaz") -> tuple[User, dict]:
    user = User(
        full_name=full_name,
        email=email,
        hashed_password=get_password_hash("Test1234!"),
        role=SystemRole.EKIP_UYESI.value,
        theme="LIGHT",
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    token = create_access_token({"sub": str(user.id), "role": user.role})
    return user, {"Authorization": f"Bearer {token}"}


def test_update_profile_full_name_and_theme(client, db_session):
    user, headers = _create_user_with_headers(db_session, "profil@example.com")
    other, _ = _create_user_with_headers(db_session, "diger@example.com", "Diğer Kişi")

    resp = client.patch(
        "/api/v1/auth/me",
        json={"full_name": "Ayşe Yılmaz Demir", "theme": "DARK"},
        headers=headers,
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["full_name"] == "Ayşe Yılmaz Demir"
    assert data["theme"] == "DARK"

    # Başka kullanıcının profili değişmez
    db_session.refresh(other)
    assert other.full_name == "Diğer Kişi"
    assert other.theme == "LIGHT"

    # Tema tekrar LIGHT yapılabilir
    resp_light = client.patch("/api/v1/auth/me", json={"theme": "LIGHT"}, headers=headers)
    assert resp_light.status_code == 200
    assert resp_light.json()["theme"] == "LIGHT"
    assert resp_light.json()["full_name"] == "Ayşe Yılmaz Demir"


def test_update_profile_validation_and_auth(client, db_session):
    _, headers = _create_user_with_headers(db_session, "val@example.com")

    assert client.patch("/api/v1/auth/me", json={"full_name": "Yeni Ad"}).status_code == 401

    resp_bad_theme = client.patch("/api/v1/auth/me", json={"theme": "BLUE"}, headers=headers)
    assert resp_bad_theme.status_code == 422
    assert resp_bad_theme.json()["error"]["code"] == "VALIDATION_ERROR"

    resp_short_name = client.patch("/api/v1/auth/me", json={"full_name": "A"}, headers=headers)
    assert resp_short_name.status_code == 422


def test_upload_avatar_success_and_limits(client, db_session):
    _, headers = _create_user_with_headers(db_session, "avatar@example.com")

    # Geçerli PNG (gerçek PNG imzası ile)
    png_bytes = b"\x89PNG\r\n\x1a\nfake-png-bytes"
    resp = client.put(
        "/api/v1/auth/me/avatar",
        files={"file": ("avatar.png", png_bytes, "image/png")},
        headers=headers,
    )
    assert resp.status_code == 200
    avatar_url = resp.json()["avatar_url"]
    assert avatar_url is not None
    assert avatar_url.startswith("/api/v1/auth/avatars/")

    # Yüklenen avatar storage üzerinden okunabilir
    fetch_resp = client.get(avatar_url)
    assert fetch_resp.status_code == 200
    assert fetch_resp.content == png_bytes

    # Sahte uzantı (PNG adı + PDF içeriği) -> içerik kontrolü reddeder (415)
    resp_spoofed = client.put(
        "/api/v1/auth/me/avatar",
        files={"file": ("sahte.png", b"%PDF-1.4\nfake", "image/png")},
        headers=headers,
    )
    assert resp_spoofed.status_code == 415
    assert resp_spoofed.json()["error"]["code"] == "UNSUPPORTED_FILE_TYPE"

    # Desteklenmeyen dosya türü -> 415
    resp_bad_type = client.put(
        "/api/v1/auth/me/avatar",
        files={"file": ("doc.pdf", b"%PDF-1.4", "application/pdf")},
        headers=headers,
    )
    assert resp_bad_type.status_code == 415
    assert resp_bad_type.json()["error"]["code"] == "UNSUPPORTED_FILE_TYPE"

    # 2 MB'dan büyük dosya -> 413
    too_big = b"\xff\xd8\xff" + b"0" * (2 * 1024 * 1024)
    resp_big = client.put(
        "/api/v1/auth/me/avatar",
        files={"file": ("big.jpg", too_big, "image/jpeg")},
        headers=headers,
    )
    assert resp_big.status_code == 413
    assert resp_big.json()["error"]["code"] == "FILE_TOO_LARGE"
