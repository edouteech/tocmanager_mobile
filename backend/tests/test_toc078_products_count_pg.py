import uuid
from fastapi.testclient import TestClient
from sqlalchemy import event

from app.core.database import engine
from app.main import app

client = TestClient(app)


def _create_owner_headers(tc: TestClient):
    tag = uuid.uuid4().hex[:8]
    reg = tc.post(
        "/api/v1/saas/auth/register-credentials",
        json={
            "full_name": f"Owner {tag}",
            "username_or_email": f"toc078-{tag}@boutique.bj",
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


def test_products_paginated_count_has_no_order_by():
    with TestClient(app) as tc:
        headers = _create_owner_headers(tc)
        created = tc.post(
            "/api/v1/products",
            headers=headers,
            json={"name": "Produit Test PG", "price": 1500, "cost_price": 1000, "stock": 10},
        )
        assert created.status_code in (200, 201), created.text

        for sort in ("name_asc", "price_asc", "price_desc", "stock_asc", "stock_desc"):
            captured_sql = []

            def _capture(conn, cursor, statement, parameters, context, executemany):
                captured_sql.append(statement)

            event.listen(engine, "before_cursor_execute", _capture)
            try:
                res = tc.get(
                    f"/api/v1/products?paginated=true&page=1&limit=50&sort={sort}",
                    headers=headers,
                )
            finally:
                event.remove(engine, "before_cursor_execute", _capture)

            assert res.status_code == 200, res.text
            body = res.json()
            assert body["total"] >= 1
            count_queries = [sql for sql in captured_sql if "count(products.sync_id)" in sql.lower()]
            assert len(count_queries) >= 1
            for sql in count_queries:
                assert "order by" not in sql.lower(), f"COUNT query must not contain ORDER BY ({sort}): {sql}"
