import uuid
from fastapi.testclient import TestClient
from sqlalchemy import event

from app.core.database import Base, SessionLocal, engine
from app.main import app
from app.models import Client
from app.services.pagination_service import paginate_sqlalchemy


def _create_owner_headers(tc: TestClient):
    tag = uuid.uuid4().hex[:8]
    reg = tc.post(
        "/api/v1/saas/auth/register-credentials",
        json={
            "full_name": f"Owner {tag}",
            "username_or_email": f"toc081-{tag}@boutique.bj",
            "password": "Password123!",
        },
    )
    assert reg.status_code == 200, reg.text
    prov = tc.post(
        "/api/v1/saas/tenant/provision",
        headers={"Authorization": f"Bearer {reg.json()['access_token']}"},
        json={"boutique_name": f"Btq {tag}", "plan_code": "pro"},
    )
    assert prov.status_code == 200, prov.text
    data = prov.json()
    return {
        "Authorization": f"Bearer {data['access_token']}",
        "X-Boutique-Id": data["boutique_id"],
        "X-Magasin-Id": data["magasin_id"],
    }


def test_paginate_sqlalchemy_strips_order_by_from_count_query():
    Base.metadata.create_all(bind=engine)
    captured_sql = []

    def _capture(conn, cursor, statement, parameters, context, executemany):
        captured_sql.append(statement)

    db = SessionLocal()
    event.listen(engine, "before_cursor_execute", _capture)
    try:
        ordered = db.query(Client).order_by(Client.name.asc())
        result = paginate_sqlalchemy(ordered, page=1, limit=10)
    finally:
        event.remove(engine, "before_cursor_execute", _capture)
        db.close()

    assert result["page"] == 1
    count_queries = [sql for sql in captured_sql if "count(" in sql.lower()]
    assert len(count_queries) == 1
    assert "order by" not in count_queries[0].lower(), f"COUNT query contained ORDER BY: {count_queries[0]}"


def test_paginated_endpoints_strip_order_by_from_count_sql():
    endpoints = (
        "/api/v1/clients?paginated=true&page=1&limit=20",
        "/api/v1/suppliers?paginated=true&page=1&limit=20",
        "/api/v1/ventes?paginated=true&page=1&limit=20",
        "/api/v1/decaissements?paginated=true&page=1&limit=20",
        "/api/v1/approvisionnements?paginated=true&page=1&limit=20",
    )

    with TestClient(app) as tc:
        headers = _create_owner_headers(tc)

        for path in endpoints:
            captured_sql = []

            def _capture(conn, cursor, statement, parameters, context, executemany):
                captured_sql.append(statement)

            event.listen(engine, "before_cursor_execute", _capture)
            try:
                res = tc.get(path, headers=headers)
            finally:
                event.remove(engine, "before_cursor_execute", _capture)

            assert res.status_code == 200, f"{path} failed: {res.text}"
            body = res.json()
            assert "items" in body and "total" in body and "page" in body, f"{path} invalid envelope: {body}"
            count_queries = [sql for sql in captured_sql if "count(" in sql.lower()]
            assert len(count_queries) >= 1, f"{path} produced no COUNT query: {captured_sql}"
            for sql in count_queries:
                assert "order by" not in sql.lower(), f"{path} COUNT query contained ORDER BY: {sql}"
