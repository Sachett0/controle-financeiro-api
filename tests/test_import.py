from datetime import date
from decimal import Decimal

import pytest

from app import statement
from app.statement import StatementError, parse_amount, parse_statement

CSV = """Data;Descrição;Valor
05/01/2026;Salário;3.000,00
06/01/2026;Padaria;-10,50
06/01/2026;Padaria;-10,50
"""


@pytest.fixture
def ids(user):
    account = user.post("/accounts", json={"name": "Banco"}).json()
    income = user.post("/categories", json={"name": "Entradas", "kind": "income"}).json()
    expense = user.post("/categories", json={"name": "Saídas", "kind": "expense"}).json()
    return {
        "account_id": account["id"],
        "income_category_id": income["id"],
        "expense_category_id": expense["id"],
    }


def send(user, ids, content=CSV, **kwargs):
    raw = content if isinstance(content, bytes) else content.encode()
    files = {"file": ("extrato.csv", raw, "text/csv")}
    return user.post("/transactions/import", data=ids, files=files, **kwargs)


def balance(user):
    return Decimal(user.get("/accounts").json()[0]["balance"])


def test_import_sets_kind_by_sign_and_keeps_equal_purchases(user, ids):
    response = send(user, ids)
    assert response.status_code == 201, response.text
    assert response.json() == {"imported": 3, "skipped": 0}
    assert balance(user) == Decimal("2979.00")
    assert user.get("/transactions?kind=expense").json()["total"] == 2


def test_importing_again_only_adds_new_entries(user, ids):
    send(user, ids)
    assert send(user, ids).json() == {"imported": 0, "skipped": 3}
    longer = CSV + "07/01/2026;Mercado;-100,00\n"
    assert send(user, ids, longer).json() == {"imported": 1, "skipped": 3}
    assert balance(user) == Decimal("2879.00")


def test_edited_transaction_is_not_imported_again(user, ids):
    send(user, ids)
    item = user.get("/transactions?kind=income").json()["items"][0]
    url = f"/transactions/{item.pop('id')}"
    assert user.put(url, json=item | {"description": "Editado"}).status_code == 200
    assert send(user, ids).json() == {"imported": 0, "skipped": 3}


def test_same_file_can_go_to_another_account(user, ids):
    send(user, ids)
    other = user.post("/accounts", json={"name": "Outro"}).json()
    response = send(user, ids | {"account_id": other["id"]})
    assert response.json() == {"imported": 3, "skipped": 0}


def test_invalid_lines_are_reported_and_nothing_is_saved(user, ids):
    bad = CSV + "31/02/2026;Data;-1,00\n07/01/2026;Valor;abc\n"
    response = send(user, ids, bad)
    assert response.status_code == 422
    detail = response.json()["detail"]
    assert detail["error_count"] == 2
    assert [error["line"] for error in detail["errors"]] == [5, 6]
    assert user.get("/transactions").json()["total"] == 0


def test_swapped_categories_are_rejected(user, ids):
    swapped = ids | {
        "income_category_id": ids["expense_category_id"],
        "expense_category_id": ids["income_category_id"],
    }
    assert send(user, swapped).status_code == 422


def test_large_file_is_rejected(user, ids):
    assert send(user, ids, b"x" * (1024 * 1024 + 1)).status_code == 413


def test_import_requires_token_and_ownership(user, ids, login):
    assert send(user, ids, headers={"Authorization": ""}).status_code == 401
    assert send(user, ids, headers=login("bia@example.com")).status_code == 404


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("1.234,56", "1234.56"),
        ("-1234,5", "-1234.50"),
        ("-1234.56", "-1234.56"),
        ("- R$ 1.234.567,89", "-1234567.89"),
        ("+10", "10"),
    ],
)
def test_amount_formats(text, expected):
    assert parse_amount(text) == Decimal(expected)


@pytest.mark.parametrize(
    "text", ["", "0,00", "1.234", "1,234.56", "12.34,56", "1,999", "NaN", "1e5", "9" * 11, "9" * 40]
)
def test_ambiguous_or_invalid_amounts(text):
    with pytest.raises(ValueError):
        parse_amount(text)


@pytest.mark.parametrize(
    "content",
    [
        "Data,Valor,Identificador,Descrição\n05/01/2026,-10.50,abc,Pão\n".encode(),
        "\ufeffdate,description,amount\r\n2026-01-05,Pão,-10.50\r\n".encode(),
        "Conta: 123\nPeríodo: janeiro\n\nData Lançamento;Histórico;Valor;Saldo\n"
        "05/01/2026;Pão;-10,50;5,00\n".encode("cp1252"),
    ],
    ids=["com-id", "bom-e-iso", "preambulo-cp1252"],
)
def test_file_formats(content):
    [entry] = parse_statement(content)
    assert (entry.occurred_on, entry.description, entry.amount) == (
        date(2026, 1, 5),
        "Pão",
        Decimal("-10.50"),
    )


def test_unquoted_decimal_comma_is_an_error_instead_of_wrong_amount():
    with pytest.raises(StatementError) as error:
        parse_statement(b"data,descricao,valor\n05/01/2026,Padaria,-10,50\n")
    assert error.value.errors[0].line == 2


def test_bank_id_identifies_the_entry():
    template = "data,valor,identificador,descricao\n05/01/2026,-1.00,{},{}\n"
    first, renamed, other = (
        parse_statement(template.format(*values).encode())[0].import_key
        for values in (("a", "Loja"), ("a", "Loja SA"), ("b", "Loja"))
    )
    assert first == renamed != other


@pytest.mark.parametrize(
    "content",
    [
        b"",
        b"a,b,c\n1,2,3\n",
        b"data;descricao;valor\n",
        b"PK\x03\x04\x00\x00",
        b"data,valor,id,descricao\n05/01/2026,1.00,a,X\n05/01/2026,1.00,a,X\n",
    ],
    ids=["vazio", "sem-cabecalho", "sem-linhas", "binario", "id-repetido"],
)
def test_unusable_files(content):
    with pytest.raises(StatementError):
        parse_statement(content)


def test_row_limit(monkeypatch):
    monkeypatch.setattr(statement, "MAX_ROWS", 2)
    with pytest.raises(StatementError, match="limite"):
        parse_statement(CSV.encode())
