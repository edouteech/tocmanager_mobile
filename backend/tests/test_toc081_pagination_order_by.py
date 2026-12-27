from sqlalchemy import event

from app.core.database import SessionLocal, engine
from app.models import Client
from app.services.pagination_service import paginate_sqlalchemy


def test_paginate_sqlalchemy_strips_order_by_from_count_query():
    from app.core.database import Base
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
