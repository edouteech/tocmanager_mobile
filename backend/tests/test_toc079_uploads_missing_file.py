from fastapi.testclient import TestClient

from app.main import app


def test_missing_uploaded_file_returns_clean_404():
    with TestClient(app) as tc:
        res = tc.get("/api/v1/uploads/files/00000000-0000-0000-0000-000000000000/missing-file.png")
    assert res.status_code == 404, res.text
    body = res.json()
    assert "detail" in body


def test_upload_path_traversal_attempt_returns_400_or_404():
    with TestClient(app) as tc:
        res_encoded = tc.get("/api/v1/uploads/files/00000000-0000-0000-0000-000000000000/..%2F..%2Fetc%2Fpasswd")
        res_invalid = tc.get("/api/v1/uploads/files/..%2Fetc/passwd.png")
    assert res_encoded.status_code in (400, 404), res_encoded.text
    assert res_invalid.status_code in (400, 404), res_invalid.text
