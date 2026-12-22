from dataclasses import asdict
from typing import Annotated

from fastapi import APIRouter, Form, HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.deps import CurrentUser, SessionDep, commit_or_conflict, get_owned
from app.models import Account, Category, CategoryKind, Transaction, User
from app.schemas import ImportResult
from app.statement import StatementError, parse_statement

router = APIRouter(prefix="/transactions", tags=["transactions"])

MAX_BYTES = 1024 * 1024
MAX_REPORTED_ERRORS = 50


def _check_category(session: Session, category_id: int, kind: CategoryKind, user: User) -> None:
    if get_owned(session, Category, category_id, user).kind != kind:
        raise HTTPException(422, f"A categoria {category_id} não é do tipo {kind}")


@router.post("/import", status_code=status.HTTP_201_CREATED)
def import_statement(
    file: UploadFile,
    account_id: Annotated[int, Form()],
    income_category_id: Annotated[int, Form()],
    expense_category_id: Annotated[int, Form()],
    user: CurrentUser,
    session: SessionDep,
) -> ImportResult:
    """Importa um extrato CSV. Valor positivo vira receita e negativo vira despesa.

    Lançamentos já importados nesta conta são ignorados. Se houver linha inválida,
    nada é gravado.
    """
    get_owned(session, Account, account_id, user)
    _check_category(session, income_category_id, CategoryKind.INCOME, user)
    _check_category(session, expense_category_id, CategoryKind.EXPENSE, user)

    content = file.file.read(MAX_BYTES + 1)
    if len(content) > MAX_BYTES:
        raise HTTPException(413, "O arquivo passa do limite de 1 MB")
    try:
        entries = parse_statement(content)
    except StatementError as error:
        detail = {
            "message": error.message,
            "error_count": len(error.errors),
            "errors": [asdict(item) for item in error.errors[:MAX_REPORTED_ERRORS]],
        }
        raise HTTPException(422, detail) from error

    known = set(
        session.scalars(
            select(Transaction.import_key).where(
                Transaction.account_id == account_id,
                Transaction.import_key.in_([entry.import_key for entry in entries]),
            )
        )
    )
    new = [entry for entry in entries if entry.import_key not in known]
    session.add_all(
        Transaction(
            user_id=user.id,
            account_id=account_id,
            category_id=income_category_id if entry.amount > 0 else expense_category_id,
            amount=abs(entry.amount),
            description=entry.description,
            occurred_on=entry.occurred_on,
            import_key=entry.import_key,
        )
        for entry in new
    )
    commit_or_conflict(session, "Os dados mudaram durante a importação. Tente de novo")
    return ImportResult(imported=len(new), skipped=len(entries) - len(new))
