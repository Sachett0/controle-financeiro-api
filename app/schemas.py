from datetime import date
from decimal import Decimal
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, Field, StringConstraints

from app.models import CategoryKind

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
Email = Annotated[EmailStr, AfterValidator(str.lower)]
Money = Annotated[Decimal, Field(max_digits=12, decimal_places=2)]
PositiveMoney = Annotated[Decimal, Field(gt=0, max_digits=12, decimal_places=2)]


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class UserCreate(BaseModel):
    email: Email
    password: str = Field(min_length=8, max_length=128)


class UserOut(ORMModel):
    id: int
    email: str


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"  # noqa: S105


class AccountIn(BaseModel):
    name: Name
    initial_balance: Money = Decimal("0.00")


class AccountOut(BaseModel):
    id: int
    name: str
    initial_balance: Decimal
    balance: Decimal


class CategoryCreate(BaseModel):
    name: Name
    kind: CategoryKind


class CategoryRename(BaseModel):
    name: Name


class CategoryOut(ORMModel):
    id: int
    name: str
    kind: CategoryKind


class TransactionIn(BaseModel):
    account_id: int
    category_id: int
    amount: PositiveMoney
    description: str = Field(default="", max_length=200)
    occurred_on: date


class TransactionOut(ORMModel):
    id: int
    account_id: int
    category_id: int
    amount: Decimal
    description: str
    occurred_on: date


class TransactionPage(BaseModel):
    items: list[TransactionOut]
    total: int


class ImportResult(BaseModel):
    imported: int
    skipped: int


class BudgetCreate(BaseModel):
    category_id: int
    amount: PositiveMoney


class BudgetUpdate(BaseModel):
    amount: PositiveMoney


class BudgetOut(ORMModel):
    id: int
    category_id: int
    amount: Decimal


class BudgetStatus(BudgetOut):
    category_name: str
    spent: Decimal
    remaining: Decimal


class CategoryTotal(BaseModel):
    category_id: int
    name: str
    kind: CategoryKind
    total: Decimal


class MonthlyReport(BaseModel):
    year: int
    month: int
    income: Decimal
    expense: Decimal
    net: Decimal
    by_category: list[CategoryTotal]
