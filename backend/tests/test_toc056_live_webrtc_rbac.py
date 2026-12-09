from app.models import Camera
from app.services import surveillance_live_service


def test_manager_surveillance_live_rbac_grant_preserve_and_revoke(multi_tenant_env, monkeypatch):
    client = multi_tenant_env["client"]
    db = multi_tenant_env["db"]
    btq_a = multi_tenant_env["boutique_a"]
    mag_a1 = multi_tenant_env["magasin_a1"]
    merchant = multi_tenant_env["merchant"]
    cashier = multi_tenant_env["cashier"]

    hdr_owner = multi_tenant_env["make_headers"](merchant, btq_a)
    hdr_cashier = multi_tenant_env["make_headers"](cashier, btq_a, mag_a1)

    monkeypatch.setattr(
        surveillance_live_service.settings,
        "SURVEILLANCE_LIVE_WEBRTC_BASE_URL",
        "https://live.example.com",
    )
    monkeypatch.setattr(
        surveillance_live_service.settings,
        "SURVEILLANCE_LIVE_HLS_BASE_URL",
        "https://hls.example.com",
    )

    cam = Camera(
        boutique_id=btq_a.id,
        magasin_id=mag_a1.id,
        name="Caisse 1",
        location="caisse",
        stream_key="akp_caisse_1",
        is_active=True,
    )
    db.add(cam)
    db.commit()

    # Create a manager without live access initially
    res_create = client.post(
        "/api/v1/users",
        headers=hdr_owner,
        json={
            "username": "mgr_live_test",
            "password": "password123",
            "full_name": "Manager Live",
            "role": "manager",
            "assigned_magasin_ids": [mag_a1.id],
            "can_view_surveillance_live": False,
        },
    )
    assert res_create.status_code == 200
    mgr_id = res_create.json()["id"]
    assert "surveillance.live" not in res_create.json()["permissions"]

    tok_mgr = client.post(
        "/api/v1/auth/login",
        json={"username_or_email": "mgr_live_test", "password": "password123"},
    ).json()["access_token"]
    hdr_mgr = {
        "Authorization": f"Bearer {tok_mgr}",
        "X-Boutique-Id": btq_a.id,
        "X-Magasin-Id": mag_a1.id,
    }

    assert client.post(f"/api/v1/surveillance/cameras/{cam.id}/live-token", headers=hdr_cashier).status_code == 403
    assert client.post(f"/api/v1/surveillance/cameras/{cam.id}/live-token", headers=hdr_mgr).status_code == 403

    # Owner grants surveillance.live
    res_grant = client.put(
        f"/api/v1/users/{mgr_id}",
        headers=hdr_owner,
        json={"can_view_surveillance_live": True},
    )
    assert res_grant.status_code == 200
    assert "surveillance.live" in res_grant.json()["permissions"]

    # Unrelated profile update must preserve surveillance.live
    res_name = client.put(
        f"/api/v1/users/{mgr_id}",
        headers=hdr_owner,
        json={"full_name": "Manager Live Updated"},
    )
    assert res_name.status_code == 200
    assert "surveillance.live" in res_name.json()["permissions"]

    me_res = client.get("/api/v1/auth/me", headers=hdr_mgr)
    assert me_res.status_code == 200
    assert "surveillance.live" in me_res.json()["permissions"]

    live_res = client.post(f"/api/v1/surveillance/cameras/{cam.id}/live-token", headers=hdr_mgr)
    assert live_res.status_code == 200
    live_body = live_res.json()
    assert live_body["live_configured"] is True
    assert live_body["stream_key"] == "akp_caisse_1"
    assert "/akp_caisse_1/whep?token=" in live_body["webrtc_url"]
    assert "/akp_caisse_1/index.m3u8?token=" in live_body["hls_url"]

    # Revoke live permission
    res_revoke = client.put(
        f"/api/v1/users/{mgr_id}",
        headers=hdr_owner,
        json={"can_view_surveillance_live": False},
    )
    assert res_revoke.status_code == 200
    assert "surveillance.live" not in res_revoke.json()["permissions"]
    assert client.post(f"/api/v1/surveillance/cameras/{cam.id}/live-token", headers=hdr_mgr).status_code == 403


def test_mediamtx_webhook_publish_and_read_auth(multi_tenant_env, monkeypatch):
    client = multi_tenant_env["client"]
    db = multi_tenant_env["db"]
    btq_a = multi_tenant_env["boutique_a"]
    mag_a1 = multi_tenant_env["magasin_a1"]
    merchant = multi_tenant_env["merchant"]
    hdr_owner = multi_tenant_env["make_headers"](merchant, btq_a)

    node = client.post(
        "/api/v1/surveillance/edge-nodes",
        headers=hdr_owner,
        json={"magasin_id": mag_a1.id, "name": "Node Live"},
    ).json()
    cam = Camera(
        boutique_id=btq_a.id,
        magasin_id=mag_a1.id,
        edge_node_id=node["id"],
        name="Entrée",
        location="entree",
        stream_key="akp_entree_1",
        is_active=True,
        status="offline",
    )
    db.add(cam)
    db.commit()

    monkeypatch.setattr(surveillance_live_service.settings, "SURVEILLANCE_MEDIAMTX_WEBHOOK_SECRET", "hook-secret-123")

    assert client.post(
        "/api/v1/surveillance/live/mediamtx-auth",
        json={"action": "read", "path": "akp_entree_1"},
    ).status_code == 401

    res_pub = client.post(
        "/api/v1/surveillance/live/mediamtx-auth",
        headers={"X-Webhook-Secret": "hook-secret-123"},
        json={
            "action": "publish",
            "path": "akp_entree_1",
            "password": node["plain_api_token"],
        },
    )
    assert res_pub.status_code == 200
    db.refresh(cam)
    assert cam.status == "online"

    assert client.post(
        "/api/v1/surveillance/live/mediamtx-auth",
        headers={"X-Webhook-Secret": "hook-secret-123"},
        json={"action": "publish", "path": "unknown_cam", "password": node["plain_api_token"]},
    ).status_code == 403

    tok = client.post(
        f"/api/v1/surveillance/cameras/{cam.id}/live-token",
        headers=hdr_owner,
    ).json()["token"]

    assert client.post(
        "/api/v1/surveillance/live/mediamtx-auth",
        headers={"X-Webhook-Secret": "hook-secret-123"},
        json={"action": "read", "path": "akp_entree_1", "query": f"token={tok}"},
    ).status_code == 200

    assert client.post(
        "/api/v1/surveillance/live/mediamtx-auth",
        headers={"X-Webhook-Secret": "hook-secret-123"},
        json={"action": "read", "path": "other_cam", "query": f"token={tok}"},
    ).status_code == 403

    assert client.post(
        "/api/v1/surveillance/live/mediamtx-auth",
        headers={"X-Webhook-Secret": "hook-secret-123"},
        json={"action": "read", "path": "akp_entree_1", "query": "token=bad.jwt.tok"},
    ).status_code == 401
