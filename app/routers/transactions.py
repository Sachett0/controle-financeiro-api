from datetime import date
from typing import Annotated

from fastapi import APIRouter, Query, status
from sqlalchemy import func, select

from app.deps import CurrentUser, SessionDep, commit_or_conflict, get_owned
from app.models import Account, Category, CategoryKind, Transaction
from app.schemas import TransactionIn, TransactionOut, TransactionPage

router = APIRouter(prefix="/transactions", tags=["transactions"])

REFERENCE_GONE = "A conta ou a categoria não existe mais"


@router.post("", response_model=TransactionOut, status_code=status.HTTP_201_CREATED)
def create_transaction(data: TransactionIn, user: CurrentUser, session: SessionDep) -> Transaction:
    get_owned(session, Account, data.account_id, user)
    get_owned(session, Category, data.category_id, user)
    transaction = Transaction(user_id=user.id, **data.model_dump())
    session.add(transaction)
    commit_or_conflict(session, REFERENCE_GONE)
    return transaction


@router.get("")
def list_transactions(
    user: CurrentUser,
    session: SessionDep,
    start: date | None = None,
    end: date | None = None,
    account_id: int | None = None,
    category_id: int | None = None,
    kind: CategoryKind | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> TransactionPage:
    query = select(Transaction).where(Transaction.user_id == user.id)
    if start is not None:
        query = query.where(Transaction.occurred_on >= start)
    if end is not None:
        query = query.where(Transaction.occurred_on <= end)
    if account_id is not None:
        query = query.where(Transaction.account_id == account_id)
    if category_id is not None:
        query = query.where(Transaction.category_id == category_id)
    if kind is not None:
        query = query.join(Category, Category.id == Transaction.category_id).where(
            Category.kind == kind
        )

    total = session.scalar(select(func.count()).select_from(query.subquery())) or 0
    items = session.scalars(
        query.order_by(Transaction.occurred_on.desc(), Transaction.id.desc())
        .limit(limit)
        .offset(offset)
    )
    return TransactionPage(
        items=[TransactionOut.model_validate(item) for item in items], total=total
    )


@router.get("/{transaction_id}", response_model=TransactionOut)
def get_transaction(transaction_id: int, user: CurrentUser, session: SessionDep) -> Transaction:
    return get_owned(session, Transaction, transaction_id, user)


@router.put("/{transaction_id}", response_model=TransactionOut)
def update_transaction(
    transaction_id: int, data: TransactionIn, user: CurrentUser, session: SessionDep
) -> Transaction:
    transaction = get_owned(session, Transaction, transaction_id, user)
    get_owned(session, Account, data.account_id, user)
    get_owned(session, Category, data.category_id, user)
    for field, value in data.model_dump().items():
        setattr(transaction, field, value)
    commit_or_conflict(session, REFERENCE_GONE)
    return transaction


@router.delete("/{transaction_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_transaction(transaction_id: int, user: CurrentUser, session: SessionDep) -> None:
    session.delete(get_owned(session, Transaction, transaction_id, user))
    session.commit()
