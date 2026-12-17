from io import BytesIO

from PIL import Image, ImageDraw, ImageFilter

from app.core.security import get_password_hash
from app.models import AuditLog, BoutiqueUserMembership, EmployeeFaceReference, User
from app.services import face_embedder, face_recognition_service


def _make_portrait_patch(
    bg_rgb: tuple[int, int, int],
    eye_rgb: tuple[int, int, int],
    mouth_rgb: tuple[int, int, int],
    size: tuple[int, int] = (96, 96),
) -> Image.Image:
    img = Image.new("RGB", size, color=(235, 235, 235))
    draw = ImageDraw.Draw(img)
    w, h = size
    draw.ellipse((int(w * 0.12), int(h * 0.10), int(w * 0.88), int(h * 0.88)), fill=bg_rgb, outline=(20, 20, 20), width=2)
    draw.rectangle((int(w * 0.28), int(h * 0.30), int(w * 0.42), int(h * 0.42)), fill=eye_rgb)
    draw.rectangle((int(w * 0.58), int(h * 0.30), int(w * 0.72), int(h * 0.42)), fill=eye_rgb)
    draw.rectangle((int(w * 0.34), int(h * 0.62), int(w * 0.66), int(h * 0.74)), fill=mouth_rgb)
    return img


def _to_png_bytes(img: Image.Image) -> bytes:
    buf = BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _create_staff_user(db, boutique_id: str, magasin_id: str, username: str, full_name: str) -> User:
    u = User(
        username=username,
        email=f"{username}@test.local",
        full_name=full_name,
        hashed_password=get_password_hash("Secret123!"),
        role="cashier",
        permissions=["sales.create"],
        is_active=True,
    )
    db.add(u)
    db.flush()
    db.add(
        BoutiqueUserMembership(
            boutique_id=boutique_id,
            user_id=u.id,
            role="cashier",
            assigned_magasin_ids=[magasin_id],
            is_active=True,
        )
    )
    db.commit()
    return u


def test_face_flag_default_disabled_consent_validation_and_purge_on_user_delete(multi_tenant_env):
    client = multi_tenant_env["client"]
    db = multi_tenant_env["db"]
    btq_a = multi_tenant_env["boutique_a"]
    btq_b = multi_tenant_env["boutique_b"]
    mag_a1 = multi_tenant_env["magasin_a1"]
    merchant = multi_tenant_env["merchant"]
    cashier = multi_tenant_env["cashier"]

    hdr_a = multi_tenant_env["make_headers"](merchant, btq_a)
    hdr_b = multi_tenant_env["make_headers"](merchant, btq_b)
    hdr_cashier = multi_tenant_env["make_headers"](cashier, btq_a, mag_a1)

    # 1. Default disabled -> backend never called
    cfg = client.get("/api/v1/surveillance/faces/config", headers=hdr_a).json()
    assert cfg["enabled"] is False

    class CountingBackend:
        model_name = "counting-stub"
        calls = 0

        def detect_and_embed_faces(self, _bytes: bytes):
            self.calls += 1
            return []

    stub = CountingBackend()
    disabled_res = face_recognition_service.identify_employees_in_frames(
        db, btq_a.id, [b"frame"], backend=stub
    )
    assert disabled_res.enabled is False
    assert stub.calls == 0

    # Cashier cannot toggle config or enroll
    assert client.patch("/api/v1/surveillance/faces/config", headers=hdr_cashier, json={"enabled": True}).status_code == 403
    assert client.patch("/api/v1/surveillance/faces/config", headers=hdr_a, json={"enabled": True}).status_code == 200
    assert client.get("/api/v1/surveillance/faces/config", headers=hdr_a).json()["enabled"] is True

    emp1 = _create_staff_user(db, btq_a.id, mag_a1.id, "staff_moussa", "Moussa K.")
    portrait1 = _to_png_bytes(_make_portrait_patch((200, 150, 110), (15, 40, 180), (180, 20, 40)))

    # Missing consent -> 400
    assert (
        client.post(
            f"/api/v1/surveillance/faces/employees/{emp1.id}",
            headers=hdr_a,
            data={"consent_confirmed": "false"},
            files={"file": ("emp1.png", portrait1, "image/png")},
        ).status_code
        == 400
    )

    # Blurry / blank image -> 400
    blank_img = _to_png_bytes(Image.new("RGB", (128, 128), color=(140, 140, 140)))
    blurry_img = _to_png_bytes(_make_portrait_patch((200, 150, 110), (200, 150, 110), (200, 150, 110)).filter(ImageFilter.GaussianBlur(10)))
    for bad_name, bad_bytes in [("blank.png", blank_img), ("blur.png", blurry_img)]:
        bad_res = client.post(
            f"/api/v1/surveillance/faces/employees/{emp1.id}",
            headers=hdr_a,
            data={"consent_confirmed": "true"},
            files={"file": (bad_name, bad_bytes, "image/png")},
        )
        assert bad_res.status_code == 400, f"{bad_name}: {bad_res.text}"

    # Multi-face upload -> 400
    p1_img = _make_portrait_patch((200, 150, 110), (15, 40, 180), (180, 20, 40))
    p2_img = _make_portrait_patch((110, 190, 140), (220, 20, 20), (20, 20, 20))
    two_faces = Image.new("RGB", (260, 120), color=(235, 235, 235))
    two_faces.paste(p1_img, (10, 12))
    two_faces.paste(p2_img, (150, 12))
    multi_res = client.post(
        f"/api/v1/surveillance/faces/employees/{emp1.id}",
        headers=hdr_a,
        data={"consent_confirmed": "true"},
        files={"file": ("two.png", _to_png_bytes(two_faces), "image/png")},
    )
    assert multi_res.status_code == 400

    # Valid clear single-face enrollment
    ok_res = client.post(
        f"/api/v1/surveillance/faces/employees/{emp1.id}",
        headers=hdr_a,
        data={"consent_confirmed": "true"},
        files={"file": ("emp1.png", portrait1, "image/png")},
    )
    assert ok_res.status_code == 201, ok_res.text
    assert ok_res.json()["employee_name"] == "Moussa K."

    # Boutique B cannot see or enroll Boutique A's employee
    assert client.get("/api/v1/surveillance/faces", headers=hdr_b).json() == []
    assert (
        client.post(
            f"/api/v1/surveillance/faces/employees/{emp1.id}",
            headers=hdr_b,
            data={"consent_confirmed": "true"},
            files={"file": ("emp1.png", portrait1, "image/png")},
        ).status_code
        == 404
    )

    # Deleting user via /users/{id} purges face embeddings immediately
    assert db.query(EmployeeFaceReference).filter(EmployeeFaceReference.user_id == emp1.id).count() == 1
    del_user = client.delete(f"/api/v1/users/{emp1.id}", headers=hdr_a)
    assert del_user.status_code == 200
    assert db.query(EmployeeFaceReference).filter(EmployeeFaceReference.user_id == emp1.id).count() == 0

    actions = {a.action for a in db.query(AuditLog).filter(AuditLog.boutique_id == btq_a.id).all()}
    assert {"SURVEILLANCE_FACE_CONFIG_UPDATE", "SURVEILLANCE_FACE_ENROLL"}.issubset(actions)


def test_multi_person_face_identification_and_unknown_precaution(multi_tenant_env):
    client = multi_tenant_env["client"]
    db = multi_tenant_env["db"]
    btq_a = multi_tenant_env["boutique_a"]
    mag_a1 = multi_tenant_env["magasin_a1"]
    merchant = multi_tenant_env["merchant"]
    hdr_a = multi_tenant_env["make_headers"](merchant, btq_a)

    client.patch("/api/v1/surveillance/faces/config", headers=hdr_a, json={"enabled": True})
    emp1 = _create_staff_user(db, btq_a.id, mag_a1.id, "emp_alice", "Alice T.")
    emp2 = _create_staff_user(db, btq_a.id, mag_a1.id, "emp_bruno", "Bruno D.")

    p1_img = _make_portrait_patch((220, 140, 90), (20, 40, 220), (210, 20, 20))
    p2_img = _make_portrait_patch((70, 175, 210), (230, 210, 20), (20, 120, 30))
    unk_img = _make_portrait_patch((45, 45, 65), (240, 240, 240), (150, 40, 220))

    assert client.post(
        f"/api/v1/surveillance/faces/employees/{emp1.id}",
        headers=hdr_a,
        data={"consent_confirmed": "true"},
        files={"file": ("alice.png", _to_png_bytes(p1_img), "image/png")},
    ).status_code == 201
    assert client.post(
        f"/api/v1/surveillance/faces/employees/{emp2.id}",
        headers=hdr_a,
        data={"consent_confirmed": "true"},
        files={"file": ("bruno.png", _to_png_bytes(p2_img), "image/png")},
    ).status_code == 201

    backend = face_embedder.PillowLocalFaceBackend()
    zones_cfg = {"suppress_alert_on_known_employee": True, "face_exempt_zones": ["zone_caisse"]}

    # Scene 1: Only Alice + Bruno -> both detected, unknown_faces_count == 0 -> suppresses in zone_caisse, NOT zone_rayon
    staff_only = Image.new("RGB", (260, 120), color=(235, 235, 235))
    staff_only.paste(p1_img, (10, 12))
    staff_only.paste(p2_img, (150, 12))
    sum_staff = face_recognition_service.identify_employees_in_frames(
        db, btq_a.id, [_to_png_bytes(staff_only)], backend=backend
    )
    assert {e.user_id for e in sum_staff.recognized_employees} == {emp1.id, emp2.id}
    assert sum_staff.unknown_faces_count == 0
    assert face_recognition_service.should_suppress_alert_for_faces(zones_cfg, ["zone_caisse"], sum_staff) is True
    assert face_recognition_service.should_suppress_alert_for_faces(zones_cfg, ["zone_rayon"], sum_staff) is False

    # Scene 2: Alice + Bruno + 1 unknown intruder -> lists both employees AND refuses suppression!
    mixed = Image.new("RGB", (390, 120), color=(235, 235, 235))
    mixed.paste(p1_img, (10, 12))
    mixed.paste(p2_img, (145, 12))
    mixed.paste(unk_img, (280, 12))
    sum_mixed = face_recognition_service.identify_employees_in_frames(
        db, btq_a.id, [_to_png_bytes(mixed)], backend=backend
    )
    assert {e.user_id for e in sum_mixed.recognized_employees} == {emp1.id, emp2.id}
    assert sum_mixed.unknown_faces_count >= 1
    assert face_recognition_service.should_suppress_alert_for_faces(zones_cfg, ["zone_caisse"], sum_mixed) is False

    # Scene 3: Blank frame (no faces visible) -> never suppresses
    blank_bytes = _to_png_bytes(Image.new("RGB", (128, 128), color=(200, 200, 200)))
    sum_none = face_recognition_service.identify_employees_in_frames(
        db, btq_a.id, [blank_bytes], backend=backend
    )
    assert sum_none.total_faces_detected == 0
    assert face_recognition_service.should_suppress_alert_for_faces(zones_cfg, ["zone_caisse"], sum_none) is False
