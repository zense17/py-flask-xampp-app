from models import Record, db


def init_db(app):
    db.init_app(app)
    with app.app_context():
        db.create_all()


def get_all_records():
    return Record.query.order_by(Record.recorded_at).all()


def query_aggregates(group_by="category"):
    """
    Aggregate records by a given field.
    Currently supports grouping by category.
    """
    if group_by != "category":
        return []

    rows = (
        db.session.query(
            Record.category,
            db.func.count(Record.id).label("count"),
            db.func.sum(Record.value).label("total"),
        )
        .group_by(Record.category)
        .all()
    )

    return [
        {
            "category": r.category,
            "count": int(r.count),
            "total": float(r.total or 0),
        }
        for r in rows
    ]
