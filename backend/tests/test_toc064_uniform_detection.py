from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw

from app.models import AuditLog, UniformReference
from app.services import uniform_recognition_service, video_storage_service


def _make_garment_png(
    torso_rgb: tuple[int, int, int],
    stripe_rgb: tuple[int, int, int] = (240, 240, 240),
    size: tuple[int, int] = (160, 160),
) -> bytes:
    img = Image.new("RGB", size, color=(210, 210, 210))
    draw = ImageDraw.Draw(img)
    w, h = size
    draw.rectangle((int(w * 0.15), int(h * 0.2), int(w * 0.85), int(h * 0.82)), fill=torso_rgb)
    draw.rectangle((int(w * 0.15), int(h * 0.45), int(w * 0.85), int(h * 0.55)), fill=stripe_rgb)
    buf = BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_uniform_upload_matching_isolation_and_rbac(multi_tenant_env, tmp_path, monkeypatch):
    client = multi_tenant_env["client"]
    db = multi_tenant_env["db"]
    btq_a = multi_tenant_env["boutique_a"]
    btq_b = multi_tenant_env["boutique_b"]
    mag_a1 = multi_tenant_env["magasin_a1"]
    merchant = multi_tenant_env["merchant"]
    cashier = multi_tenant_env["cashier"]

    monkeypatch.setattr(video_storage_service.settings, "LOCAL_UPLOAD_DIR", str(tmp_path / "uniforms"))
    monkeypatch.setattr(video_storage_service.settings, "S3_BUCKET", None)

    hdr_a = multi_tenant_env["make_headers"](merchant, btq_a)
    hdr_b = multi_tenant_env["make_headers"](merchant, btq_b)
    hdr_cashier = multi_tenant_env["make_headers"](cashier, btq_a, mag_a1)

    blue_polo_front = _make_garment_png((20, 90, 220), (245, 245, 245))
    blue_polo_back = _make_garment_png((24, 95, 215), (20, 90, 220))
    red_jacket = _make_garment_png((220, 30, 30), (30, 30, 30))

    # Cashier rejected
    assert (
        client.post(
            "/api/v1/surveillance/uniforms",
            headers=hdr_cashier,
            data={"label": "Polo Bleu", "angle": "front"},
            files={"file": ("front.png", blue_polo_front, "image/png")},
        ).status_code
        == 403
    )

    # Multi-angle uploads for Boutique A
    r1 = client.post(
        "/api/v1/surveillance/uniforms",
        headers=hdr_a,
        data={"label": "Polo Bleu", "angle": "front"},
        files={"file": ("front.png", blue_polo_front, "image/png")},
    )
    assert r1.status_code == 201, r1.text
    ref_front = r1.json()
    assert ref_front["angle"] == "front"
    assert client.get(ref_front["image_url"]).status_code == 200

    r2 = client.post(
        "/api/v1/surveillance/uniforms",
        headers=hdr_a,
        data={"label": "Polo Bleu", "angle": "back"},
        files={"file": ("back.png", blue_polo_back, "image/png")},
    )
    assert r2.status_code == 201

    # Boutique B has no refs -> skipped cleanly and cannot see Boutique A refs
    assert client.get("/api/v1/surveillance/uniforms", headers=hdr_b).json() == []
    assert client.delete(f"/api/v1/surveillance/uniforms/{ref_front['id']}", headers=hdr_b).status_code == 404

    match_b = uniform_recognition_service.match_uniform_for_boutique(
        db, btq_b.id, [blue_polo_front]
    )
    assert match_b.skipped_no_refs is True
    assert match_b.detected is None

    # Test-match endpoint on Boutique A: blue matches, red does not
    tm_ok = client.post(
        "/api/v1/surveillance/uniforms/test-match",
        headers=hdr_a,
        files={"file": ("probe_blue.png", blue_polo_front, "image/png")},
    )
    assert tm_ok.status_code == 200
    assert tm_ok.json()["detected"] is True
    assert tm_ok.json()["confidence"] >= 0.95

    tm_red = client.post(
        "/api/v1/surveillance/uniforms/test-match",
        headers=hdr_a,
        files={"file": ("probe_red.png", red_jacket, "image/png")},
    )
    assert tm_red.status_code == 200
    assert tm_red.json()["detected"] is False

    # Delete reference removes DB row and local file
    ref_row = db.query(UniformReference).filter(UniformReference.id == ref_front["id"]).first()
    stored_path = Path(tmp_path / "uniforms") / ref_row.image_storage_key
    assert stored_path.is_file()

    del_res = client.delete(f"/api/v1/surveillance/uniforms/{ref_front['id']}", headers=hdr_a)
    assert del_res.status_code == 204
    assert not stored_path.exists()

    actions = {a.action for a in db.query(AuditLog).filter(AuditLog.boutique_id == btq_a.id).all()}
    assert {"SURVEILLANCE_UNIFORM_UPLOAD", "SURVEILLANCE_UNIFORM_DELETE"}.issubset(actions)


def test_uniform_threshold_precaution_and_zone_rules():
    # Score just below threshold (0.77 < 0.78) must never suppress alert
    near_miss = uniform_recognition_service.UniformMatchResult(
        detected=False,
        confidence=0.77,
        matched_reference_id="r1",
        matched_label="Polo",
        skipped_no_refs=False,
    )
    zones_cfg = {"suppress_alert_on_uniform": True, "uniform_exempt_zones": ["zone_caisse"]}
    assert (
        uniform_recognition_service.should_suppress_alert_for_uniform(
            zones_cfg, ["zone_caisse"], near_miss
        )
        is False
    )

    # Strong match suppresses ONLY in configured exempt zones, not public/other zones
    strong = uniform_recognition_service.UniformMatchResult(
        detected=True,
        confidence=0.94,
        matched_reference_id="r1",
        matched_label="Polo",
        skipped_no_refs=False,
    )
    assert (
        uniform_recognition_service.should_suppress_alert_for_uniform(
            zones_cfg, ["zone_caisse"], strong
        )
        is True
    )
    assert (
        uniform_recognition_service.should_suppress_alert_for_uniform(
            zones_cfg, ["zone_rayon"], strong
        )
        is False
    )
    assert (
        uniform_recognition_service.should_suppress_alert_for_uniform(
            zones_cfg, [], strong
        )
        is False
    )
