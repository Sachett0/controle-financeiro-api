from decimal import Decimal

from fastapi import APIRouter
from sqlalchemy import func, select

from app.deps import CurrentUser, SessionDep
from app.models import Category, CategoryKind, Transaction
from app.periods import Month, Year, month_bounds
from app.schemas import CategoryTotal, MonthlyReport

router = APIRouter(prefix="/reports", tags=["reports"])


@router.get("/monthly")
def monthly_report(
    user: CurrentUser,
    session: SessionDep,
    year: Year,
    month: Month,
) -> MonthlyReport:
    first_day, last_day = month_bounds(year, month)
    total = func.sum(Transaction.amount)
    rows = session.execute(
        select(Category.id, Category.name, Category.kind, total)
        .join(Transaction, Transaction.category_id == Category.id)
        .where(
            Transaction.user_id == user.id,
            Transaction.occurred_on >= first_day,
            Transaction.occurred_on <= last_day,
        )
        .group_by(Category.id, Category.name, Category.kind)
        .order_by(total.desc(), Category.name)
    )
    by_category = [
        CategoryTotal(category_id=id_, name=name, kind=kind, total=amount)
        for id_, name, kind, amount in rows
    ]

    def total_of(kind: CategoryKind) -> Decimal:
        return sum((c.total for c in by_category if c.kind == kind), Decimal("0.00"))

    income, expense = total_of(CategoryKind.INCOME), total_of(CategoryKind.EXPENSE)
    return MonthlyReport(
        year=year,
        month=month,
        income=income,
        expense=expense,
        net=income - expense,
        by_category=by_category,
    )
