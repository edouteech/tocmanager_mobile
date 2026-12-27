import uuid
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def _register_and_provision(email: str, password: str = "Password123!"):
    reg = client.post(
        "/api/v1/saas/auth/register-credentials",
        json={
            "full_name": "Boutique Awa",
            "username_or_email": email,
            "password": password,
        },
    )
    assert reg.status_code == 200, reg.text
    onb_token = reg.json()["access_token"]

    prov = client.post(
        "/api/v1/saas/tenant/provision",
        headers={"Authorization": f"Bearer {onb_token}"},
        json={
            "boutique_name": "Boutique Awa",
            "magasin_name": "Magasin Principal",
            "phone": None,
            "plan_code": "free",
        },
    )
    assert prov.status_code == 200, prov.text
    return prov.json()


def test_register_rejects_short_password():
    tag = uuid.uuid4().hex[:8]
    res = client.post(
        "/api/v1/saas/auth/register-credentials",
        json={
            "full_name": "Short Pwd",
            "username_or_email": f"short-{tag}@boutique.bj",
            "password": "short",
        },
    )
    assert res.status_code == 422


def test_login_is_case_insensitive_and_trims_whitespace():
    tag = uuid.uuid4().hex[:8]
    email = f"awa-{tag}@boutique.bj"
    _register_and_provision(email, password="Password123!")

    r1 = client.post(
        "/api/v1/auth/login",
        json={"username_or_email": email.upper(), "password": "Password123!"},
    )
    assert r1.status_code == 200, r1.text

    r2 = client.post(
        "/api/v1/auth/login",
        json={"username_or_email": f"  {email.capitalize()}  ", "password": "Password123!"},
    )
    assert r2.status_code == 200, r2.text


def test_provision_defaults_benin_xof_email_and_no_fake_settings():
    tag = uuid.uuid4().hex[:8]
    email = f"benin-{tag}@boutique.bj"
    prov = _register_and_provision(email)
    headers = {
        "Authorization": f"Bearer {prov['access_token']}",
        "X-Boutique-Id": prov["boutique_id"],
    }

    boutiques_res = client.get("/api/v1/tenant/boutiques", headers=headers)
    assert boutiques_res.status_code == 200
    btq = next(b for b in boutiques_res.json() if b["id"] == prov["boutique_id"])
    assert btq["country"] == "Bénin"
    assert btq["currency"] == "XOF"
    assert btq["email"] == email
    assert btq["phone"] is None

    settings_res = client.get("/api/v1/settings", headers=headers)
    assert settings_res.status_code == 200
    st = settings_res.json()
    assert st["store_name"] == "Boutique Awa"
    assert st["country"] == "Bénin"
    assert st["currency"] == "XOF"
    assert st["email"] == email
    assert st["phone"] is None
    assert st["address"] is None


def test_update_settings_persists_to_settings_and_boutique():
    tag = uuid.uuid4().hex[:8]
    email = f"upd-{tag}@boutique.bj"
    prov = _register_and_provision(email)
    headers = {
        "Authorization": f"Bearer {prov['access_token']}",
        "X-Boutique-Id": prov["boutique_id"],
    }

    put_res = client.put(
        "/api/v1/settings",
        headers=headers,
        json={
            "store_name": "Nouveau Nom",
            "currency": "XOF",
            "country": "Côte d'Ivoire",
            "phone": "+225 01020304",
            "email": email,
            "address": "Abidjan, Plateau",
            "tax_rate": 0.0,
            "low_stock_threshold": 5.0,
        },
    )
    assert put_res.status_code == 200, put_res.text
    assert put_res.json()["country"] == "Côte d'Ivoire"

    get_res = client.get("/api/v1/settings", headers=headers)
    assert get_res.status_code == 200
    assert get_res.json()["store_name"] == "Nouveau Nom"
    assert get_res.json()["country"] == "Côte d'Ivoire"
    assert get_res.json()["phone"] == "+225 01020304"

    boutiques_res = client.get("/api/v1/tenant/boutiques", headers=headers)
    btq = next(b for b in boutiques_res.json() if b["id"] == prov["boutique_id"])
    assert btq["name"] == "Nouveau Nom"
    assert btq["country"] == "Côte d'Ivoire"
    assert btq["phone"] == "+225 01020304"
    assert btq["address"] == "Abidjan, Plateau"
