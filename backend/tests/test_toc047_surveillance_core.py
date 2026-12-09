from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.core.permissions import has_surveillance_live_access
from app.models import AuditLog, Camera, EdgeNode, Magasin, VideoEvent
from app.services.surveillance_service import hash_edge_token


def test_permissions_surveillance_live_granularity():
    assert has_surveillance_live_access("owner") is True
    assert has_surveillance_live_access("store_admin") is True
    assert has_surveillance_live_access("manager") is False
    assert has_surveillance_live_access("manager", ["surveillance.live"]) is True
    assert has_surveillance_live_access("cashier") is False


def test_edge_node_and_camera_crud_with_auto_stream_key_and_audit(multi_tenant_env):
    client = multi_tenant_env["client"]
    db = multi_tenant_env["db"]
    btq_a = multi_tenant_env["boutique_a"]
    mag_a1 = multi_tenant_env["magasin_a1"]
    merchant = multi_tenant_env["merchant"]
    headers = multi_tenant_env["make_headers"](merchant, btq_a, mag_a1)

    res_node = client.post(
        "/api/v1/surveillance/edge-nodes",
        headers=headers,
        json={"magasin_id": mag_a1.id, "name": "Mini-PC Akpakpa", "firmware_version": "1.0.0"},
    )
    assert res_node.status_code == 201, res_node.text
    node_data = res_node.json()
    plain_token = node_data["plain_api_token"]
    assert plain_token.startswith(f"tm_edge_{btq_a.id}_")

    node_row = db.query(EdgeNode).filter(EdgeNode.id == node_data["id"]).first()
    assert node_row is not None
    assert node_row.api_token_hash == hash_edge_token(plain_token)

    res_rot = client.post(
        f"/api/v1/surveillance/edge-nodes/{node_row.id}/rotate-token",
        headers=headers,
    )
    assert res_rot.status_code == 200
    rotated_token = res_rot.json()["plain_api_token"]
    assert rotated_token != plain_token
    db.refresh(node_row)
    assert node_row.api_token_hash == hash_edge_token(rotated_token)

    res_cam_auto = client.post(
        "/api/v1/surveillance/cameras",
        headers=headers,
        json={"magasin_id": mag_a1.id, "edge_node_id": node_row.id, "name": "Caisse Principale", "location": "caisse"},
    )
    assert res_cam_auto.status_code == 201, res_cam_auto.text
    cam_auto = res_cam_auto.json()
    assert cam_auto["stream_key"].startswith("a1_caisse_principale")
    assert cam_auto["magasin_name"] == mag_a1.name

    res_cam_dup_name = client.post(
        "/api/v1/surveillance/cameras",
        headers=headers,
        json={"magasin_id": mag_a1.id, "name": "Caisse Principale", "location": "caisse"},
    )
    assert res_cam_dup_name.status_code == 201
    assert res_cam_dup_name.json()["stream_key"] != cam_auto["stream_key"]

    res_patch = client.patch(
        f"/api/v1/surveillance/cameras/{cam_auto['id']}",
        headers=headers,
        json={"name": "Caisse 1 Modifiee", "location": "entree", "is_active": False},
    )
    assert res_patch.status_code == 200
    assert res_patch.json()["location"] == "entree"
    assert res_patch.json()["is_active"] is False

    res_del = client.delete(f"/api/v1/surveillance/cameras/{cam_auto['id']}", headers=headers)
    assert res_del.status_code == 204
    assert db.query(Camera).filter(Camera.id == cam_auto["id"]).first() is None

    audit_actions = {row.action for row in db.query(AuditLog).filter(AuditLog.boutique_id == btq_a.id).all()}
    assert {"EDGE_NODE_CREATE", "EDGE_NODE_ROTATE_TOKEN", "CAMERA_CREATE", "CAMERA_UPDATE", "CAMERA_DELETE"}.issubset(audit_actions)


def test_tenant_isolation_rbac_utc_and_lookup(multi_tenant_env):
    client = multi_tenant_env["client"]
    db = multi_tenant_env["db"]
    btq_a = multi_tenant_env["boutique_a"]
    btq_b = multi_tenant_env["boutique_b"]
    mag_a1 = multi_tenant_env["magasin_a1"]
    merchant = multi_tenant_env["merchant"]
    cashier = multi_tenant_env["cashier"]

    mag_b1 = Magasin(boutique_id=btq_b.id, name="Magasin B1", code="B1", is_active=True)
    db.add(mag_b1)
    db.commit()

    hdr_a = multi_tenant_env["make_headers"](merchant, btq_a)
    hdr_b = multi_tenant_env["make_headers"](merchant, btq_b)
    hdr_cashier = multi_tenant_env["make_headers"](cashier, btq_a, mag_a1)

    assert client.get("/api/v1/surveillance/cameras", headers=hdr_cashier).status_code == 403
    assert client.post(
        "/api/v1/surveillance/cameras",
        headers=hdr_cashier,
        json={"magasin_id": mag_a1.id, "name": "Test", "location": "caisse"},
    ).status_code == 403

    res_foreign_mag = client.post(
        "/api/v1/surveillance/cameras",
        headers=hdr_a,
        json={"magasin_id": mag_b1.id, "name": "Intrusion", "location": "caisse"},
    )
    assert res_foreign_mag.status_code == 404

    res_cam_a = client.post(
        "/api/v1/surveillance/cameras",
        headers=hdr_a,
        json={"magasin_id": mag_a1.id, "name": "Cam A", "location": "caisse", "stream_key": "cam_a_01"},
    )
    assert res_cam_a.status_code == 201
    cam_a_id = res_cam_a.json()["id"]

    assert client.patch(
        f"/api/v1/surveillance/cameras/{cam_a_id}",
        headers=hdr_b,
        json={"name": "Hijack"},
    ).status_code == 404

    now_naive = datetime.now(timezone.utc).replace(tzinfo=None)
    ev = VideoEvent(
        boutique_id=btq_a.id,
        magasin_id=mag_a1.id,
        camera_id=cam_a_id,
        source="pos_correlation",
        event_type="sale_refund",
        severity="high",
        started_at=now_naive - timedelta(seconds=15),
        ended_at=now_naive + timedelta(seconds=15),
    )
    db.add(ev)
    db.commit()

    res_events = client.get("/api/v1/surveillance/events", headers=hdr_a)
    assert res_events.status_code == 200
    body = res_events.json()
    assert body["summary"]["pending"] == 1
    assert body["items"][0]["started_at"].endswith("Z")
    assert client.get("/api/v1/surveillance/events", headers=hdr_b).json()["total"] == 0

    res_lookup = client.post(
        "/api/v1/surveillance/events/lookup",
        headers=hdr_a,
        json={"vente_sync_ids": [], "cash_session_ids": [], "decaissement_sync_ids": []},
    )
    assert res_lookup.status_code == 200
    assert res_lookup.json() == {"ventes": {}, "cash_sessions": {}, "decaissements": {}}
