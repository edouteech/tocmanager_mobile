import uuid
from fastapi.testclient import TestClient

from app.main import app


def _create_owner_headers(tc: TestClient):
    tag = uuid.uuid4().hex[:8]
    reg = tc.post(
        "/api/v1/saas/auth/register-credentials",
        json={
            "full_name": f"Owner {tag}",
            "username_or_email": f"toc083-{tag}@boutique.bj",
            "password": "Password123!",
        },
    )
    assert reg.status_code == 200, reg.text
    prov = tc.post(
        "/api/v1/saas/tenant/provision",
        headers={"Authorization": f"Bearer {reg.json()['access_token']}"},
        json={"boutique_name": f"Btq {tag}", "plan_code": "free"},
    )
    assert prov.status_code == 200, prov.text
    data = prov.json()
    return {
        "Authorization": f"Bearer {data['access_token']}",
        "X-Boutique-Id": data["boutique_id"],
        "X-Magasin-Id": data["magasin_id"],
    }


def test_sync_push_marks_product_with_failed_category_as_deferred():
    with TestClient(app) as tc:
        headers_a = _create_owner_headers(tc)
        headers_b = _create_owner_headers(tc)

        cat_id = str(uuid.uuid4())
        prod_id = str(uuid.uuid4())

        # Create category in boutique A
        res_a = tc.post(
            "/api/v1/sync/push",
            headers=headers_a,
            json={"categories": [{"sync_id": cat_id, "name": "Cat A"}]},
        )
        assert res_a.status_code == 200, res_a.text
        assert cat_id in res_a.json()["synced_uuids"]

        # Boutique B tries to push same category sync_id (fails cross-boutique) + dependent product
        res_b = tc.post(
            "/api/v1/sync/push",
            headers=headers_b,
            json={
                "categories": [{"sync_id": cat_id, "name": "Hijack Cat"}],
                "products": [
                    {
                        "sync_id": prod_id,
                        "name": "Dependent Prod",
                        "category_sync_id": cat_id,
                        "price": 1000,
                        "stock": 5,
                    }
                ],
            },
        )
        assert res_b.status_code == 200, res_b.text
        body = res_b.json()
        assert prod_id not in body["synced_uuids"]
        assert any("DEFERRED_CATEGORY_DEPENDENCY" in e and prod_id in e for e in body["errors"])

        # After pushing a valid category in boutique B, retrying the product succeeds
        valid_cat_id = str(uuid.uuid4())
        res_retry = tc.post(
            "/api/v1/sync/push",
            headers=headers_b,
            json={
                "categories": [{"sync_id": valid_cat_id, "name": "Cat B Valid"}],
                "products": [
                    {
                        "sync_id": prod_id,
                        "name": "Dependent Prod",
                        "category_sync_id": valid_cat_id,
                        "price": 1000,
                        "stock": 5,
                    }
                ],
            },
        )
        assert res_retry.status_code == 200, res_retry.text
        retry_body = res_retry.json()
        assert valid_cat_id in retry_body["synced_uuids"]
        assert prod_id in retry_body["synced_uuids"]
