from datetime import datetime, time, timedelta

from sqlalchemy import func
from app.database.connection import SessionLocal
from app.models.call import Call
from app.models.order import Order
from app.models.crew import Crew


def get_report(start_date, end_date):
    if start_date > end_date:
        raise ValueError("Начальная дата позже конечной")

    start = datetime.combine(start_date, time.min)
    end = datetime.combine(end_date + timedelta(days=1), time.min)

    with SessionLocal() as session:
        calls = session.query(Call).filter(
            Call.created_at >= start, Call.created_at < end
        )
        orders = session.query(Order).filter(
            Order.created_at >= start, Order.created_at < end
        )
        call_counts = dict(calls.with_entities(
            Call.status, func.count(Call.id)
        ).group_by(Call.status).all())
        order_counts = dict(orders.with_entities(
            Order.status, func.count(Order.id)
        ).group_by(Order.status).all())
        priority_counts = dict(orders.with_entities(
            Order.priority, func.count(Order.id)
        ).group_by(Order.priority).all())
        avg_duration = calls.filter(
            Call.status == "answered", Call.duration.is_not(None)
        ).with_entities(func.avg(Call.duration)).scalar()

        crews = session.query(Crew).order_by(Crew.name).all()
        crew_counts = orders.with_entities(
            Order.crew_id, Order.status, func.count(Order.id)
        ).group_by(Order.crew_id, Order.status).all()
        by_crew = {}
        for crew_id, status, count in crew_counts:
            counts = by_crew.setdefault(crew_id, {})
            counts[status] = count

        crew_rows = []
        for crew in crews:
            counts = by_crew.pop(crew.id, {})
            crew_rows.append((crew.name, sum(counts.values()),
                              counts.get("Новая", 0), counts.get("В работе", 0),
                              counts.get("Выполнена", 0), counts.get("Отменена", 0)))
        for crew_id, counts in by_crew.items():
            name = "Не назначена" if crew_id is None else f"Исполнитель #{crew_id} (не найден)"
            crew_rows.append((name, sum(counts.values()),
                              counts.get("Новая", 0), counts.get("В работе", 0),
                              counts.get("Выполнена", 0), counts.get("Отменена", 0)))

        return {
            "calls_total": sum(call_counts.values()),
            "calls": call_counts,
            "avg_duration": avg_duration,
            "orders_total": sum(order_counts.values()),
            "orders": order_counts,
            "priorities": priority_counts,
            "crews": crew_rows,
        }
