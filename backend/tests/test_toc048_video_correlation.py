from datetime import datetime, timedelta, timezone
import uuid

from app.models import (
    Camera,
    Category,
    ClipRequest,
    Magasin,
    Product,
    StockMagasin,
    StoreSetting,
    VideoEvent,
)


def _seed_pos_with_camera(env):
    db = env["db"]
    btq_a = env["boutique_a"]
    mag_a1 = env["magasin_a1"]
    mag_a2 = env["magasin_a2"]
    merchant = env["merchant"]

    cam = Camera(
        boutique_id=btq_a.id,
        magasin_id=mag_a1.id,
        name="Caisse 1",
        location="caisse",
        stream_key="cam_a1_caisse",
        is_active=True,
        status="online",
    )
    cat = Category(boutique_id=btq_a.id, name="Divers")
    db.add_all([cam, cat])
    db.flush()
    prod = Product(boutique_id=btq_a.id, name="Article Test", category_sync_id=cat.sync_id, price=1000.0, cost_price=500.0, stock=100.0)
    db.add(prod)
    db.flush()
    db.add_all([
        StockMagasin(boutique_id=btq_a.id, magasin_id=mag_a1.id, product_sync_id=prod.sync_id, quantity=50.0, cost_price=500.0),
        StockMagasin(boutique_id=btq_a.id, magasin_id=mag_a2.id, product_sync_id=prod.sync_id, quantity=50.0, cost_price=500.0),
    ])
    db.commit()
    return cam, prod, env["make_headers"](merchant, btq_a, mag_a1), env["make_headers"](merchant, btq_a, mag_a2)


def test_offline_sync_delayed_cancel_idempotence_and_no_camera_noop(multi_tenant_env):
    client = multi_tenant_env["client"]
    db = multi_tenant_env["db"]
    btq_a = multi_tenant_env["boutique_a"]
    mag_a1 = multi_tenant_env["magasin_a1"]
    mag_a2 = multi_tenant_env["magasin_a2"]
    cam, prod, hdr_a1, hdr_a2 = _seed_pos_with_camera(multi_tenant_env)

    past_time = datetime.now(timezone.utc) - timedelta(hours=3)
    cancelled_id = str(uuid.uuid4())
    push_payload = {
        "is_initial_sync": False,
        "ventes": [
            {
                "sync_id": cancelled_id,
                "magasin_id": mag_a1.id,
                "ticket_number": "OFF-001",
                "total_amount": 2000.0,
                "paid_amount": 2000.0,
                "discount_amount": 0.0,
                "payment_method": "Espèces",
                "status": "cancelled",
                "created_at": (past_time - timedelta(minutes=2)).isoformat(),
                "updated_at": past_time.isoformat(),
                "deleted_at": past_time.isoformat(),
                "items": [
                    {
                        "sync_id": str(uuid.uuid4()),
                        "product_sync_id": prod.sync_id,
                        "product_name": prod.name,
                        "quantity": 2.0,
                        "unit_price": 1000.0,
                        "cost_price": 500.0,
                        "total": 2000.0,
                    }
                ],
            }
        ],
    }

    res1 = client.post("/api/v1/sync/push", headers=hdr_a1, json=push_payload)
    assert res1.status_code == 200, res1.text
    events = db.query(VideoEvent).filter(VideoEvent.boutique_id == btq_a.id, VideoEvent.vente_sync_id == cancelled_id).all()
    assert len(events) == 1
    ev = events[0]
    assert ev.event_type == "sale_cancelled"
    assert ev.camera_id == cam.id
    req = db.query(ClipRequest).filter(ClipRequest.video_event_id == ev.id).first()
    assert req is not None
    w_start = req.window_start.replace(tzinfo=timezone.utc) if req.window_start.tzinfo is None else req.window_start
    w_end = req.window_end.replace(tzinfo=timezone.utc) if req.window_end.tzinfo is None else req.window_end
    assert abs((w_start - (past_time - timedelta(seconds=15))).total_seconds()) < 2
    assert abs((w_end - (past_time + timedelta(seconds=15))).total_seconds()) < 2

    # Replay same sync_id -> idempotent (no duplicate)
    push_payload["ventes"][0]["updated_at"] = (past_time + timedelta(seconds=5)).isoformat()
    res2 = client.post("/api/v1/sync/push", headers=hdr_a1, json=push_payload)
    assert res2.status_code == 200
    assert db.query(VideoEvent).filter(VideoEvent.vente_sync_id == cancelled_id).count() == 1

    # Magasin A2 has no camera -> refund creates no VideoEvent and still succeeds
    sale_a2 = client.post(
        "/api/v1/ventes",
        headers=hdr_a2,
        json={"magasin_id": mag_a2.id, "paid_amount": 1000.0, "items": [{"product_sync_id": prod.sync_id, "quantity": 1.0}]},
    )
    assert sale_a2.status_code == 201
    sale_a2_id = sale_a2.json()["sync_id"]
    ref_a2 = client.post(f"/api/v1/ventes/{sale_a2_id}/refund", headers=hdr_a2, json={"reason": "Retour test"})
    assert ref_a2.status_code == 200
    assert db.query(VideoEvent).filter(VideoEvent.vente_sync_id == sale_a2_id).count() == 0


def test_discount_threshold_cash_discrepancy_and_after_hours(multi_tenant_env):
    client = multi_tenant_env["client"]
    db = multi_tenant_env["db"]
    btq_a = multi_tenant_env["boutique_a"]
    mag_a1 = multi_tenant_env["magasin_a1"]
    _, prod, hdr_a1, _ = _seed_pos_with_camera(multi_tenant_env)

    # Discount 19.9% (< 20% threshold) -> no event
    res_low = client.post(
        "/api/v1/ventes",
        headers=hdr_a1,
        json={"magasin_id": mag_a1.id, "discount_amount": 199.0, "paid_amount": 801.0, "items": [{"product_sync_id": prod.sync_id, "quantity": 1.0}]},
    )
    assert res_low.status_code == 201
    assert db.query(VideoEvent).filter(VideoEvent.vente_sync_id == res_low.json()["sync_id"]).count() == 0

    # Discount 20.0% -> triggers high_discount
    res_high = client.post(
        "/api/v1/ventes",
        headers=hdr_a1,
        json={"magasin_id": mag_a1.id, "discount_amount": 200.0, "paid_amount": 800.0, "items": [{"product_sync_id": prod.sync_id, "quantity": 1.0}]},
    )
    assert res_high.status_code == 201
    ev_disc = db.query(VideoEvent).filter(VideoEvent.vente_sync_id == res_high.json()["sync_id"]).all()
    assert [e.event_type for e in ev_disc] == ["high_discount"]

    # Cash session close with discrepancy -> triggers cash_discrepancy
    sess_open = client.post("/api/v1/cash-sessions/open", headers=hdr_a1, json={"magasin_id": mag_a1.id, "opening_balance": 10000.0})
    assert sess_open.status_code == 201
    sess_id = sess_open.json()["id"]
    sess_close = client.post(f"/api/v1/cash-sessions/{sess_id}/close", headers=hdr_a1, json={"declared_cash": 5000.0})
    assert sess_close.status_code == 200
    ev_cash = db.query(VideoEvent).filter(VideoEvent.cash_session_id == sess_id).all()
    assert [e.event_type for e in ev_cash] == ["cash_discrepancy"]

    # After-hours decaissement when opening/closing hours configured (08:00 - 20:00)
    db.add_all([
        StoreSetting(boutique_id=btq_a.id, key="surveillance_opening_hour", value="08:00"),
        StoreSetting(boutique_id=btq_a.id, key="surveillance_closing_hour", value="20:00"),
    ])
    db.commit()
    late_dt = datetime(2026, 12, 8, 22, 30, 0, tzinfo=timezone.utc).isoformat()
    res_dec = client.post(
        "/api/v1/decaissements",
        headers=hdr_a1,
        json={"magasin_id": mag_a1.id, "title": "Sortie tardive", "amount": 5000.0, "category": "Transport", "date": late_dt},
    )
    assert res_dec.status_code == 201, res_dec.text
    ev_dec = db.query(VideoEvent).filter(VideoEvent.decaissement_sync_id == res_dec.json()["sync_id"]).all()
    assert [e.event_type for e in ev_dec] == ["after_hours_expense"]
