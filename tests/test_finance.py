from decimal import Decimal

import pytest


@pytest.fixture
def data(user):
    """Uma conta com R$ 100,00, uma receita, uma despesa e três transações."""
    account = user.post("/accounts", json={"name": "Banco", "initial_balance": "100.00"}).json()
    salary = user.post("/categories", json={"name": "Salário", "kind": "income"}).json()
    food = user.post("/categories", json={"name": "Mercado", "kind": "expense"}).json()
    transactions = []
    for category, amount, day in (
        (salary, "3000.00", "2026-01-31"),
        (food, "0.10", "2026-01-01"),
        (food, "0.20", "2026-02-01"),
    ):
        response = user.post(
            "/transactions",
            json={
                "account_id": account["id"],
                "category_id": category["id"],
                "amount": amount,
                "occurred_on": day,
            },
        )
        assert response.status_code == 201, response.text
        transactions.append(response.json())
    return {"account": account, "salary": salary, "food": food, "transactions": transactions}


def payload(data, **changes):
    base = {
        "account_id": data["account"]["id"],
        "category_id": data["food"]["id"],
        "amount": "10.00",
        "occurred_on": "2026-01-15",
    }
    return base | changes


def test_balance_is_exact(user, data):
    [account] = user.get("/accounts").json()
    assert Decimal(account["balance"]) == Decimal("3099.70")


def test_account_without_transactions_keeps_initial_balance(user):
    response = user.post("/accounts", json={"name": "Nova", "initial_balance": "-50.25"})
    assert Decimal(response.json()["balance"]) == Decimal("-50.25")


def test_update_account(user, data):
    url = f"/accounts/{data['account']['id']}"
    response = user.put(url, json={"name": "Carteira", "initial_balance": "0"})
    assert response.json()["name"] == "Carteira"
    assert Decimal(user.get(url).json()["balance"]) == Decimal("2999.70")


def test_duplicate_names_conflict(user, data):
    assert user.post("/accounts", json={"name": "Banco"}).status_code == 409
    category = {"name": "Mercado", "kind": "expense"}
    assert user.post("/categories", json=category).status_code == 409


def test_rename_category(user, data):
    url = f"/categories/{data['food']['id']}"
    assert user.patch(url, json={"name": "Feira"}).json()["name"] == "Feira"
    assert [c["name"] for c in user.get("/categories").json()] == ["Feira", "Salário"]


@pytest.mark.parametrize("amount", ["0", "-1", "1.999", "99999999999.00"])
def test_invalid_amounts_are_rejected(user, data, amount):
    response = user.post("/transactions", json=payload(data, amount=amount))
    assert response.status_code == 422


@pytest.mark.parametrize(
    ("query", "indexes"),
    [
        ("", [2, 0, 1]),
        ("start=2026-01-01&end=2026-01-31", [0, 1]),
        ("kind=expense", [2, 1]),
        ("kind=income", [0]),
    ],
)
def test_list_filters(user, data, query, indexes):
    page = user.get(f"/transactions?{query}").json()
    assert [t["id"] for t in page["items"]] == [data["transactions"][i]["id"] for i in indexes]
    assert page["total"] == len(indexes)


def test_pagination_keeps_full_total(user, data):
    page = user.get("/transactions?limit=1&offset=1").json()
    assert [t["id"] for t in page["items"]] == [data["transactions"][0]["id"]]
    assert page["total"] == 3


def test_update_and_delete_transaction(user, data):
    url = f"/transactions/{data['transactions'][1]['id']}"
    changed = payload(data, amount="50.00", description="Compras")
    assert user.put(url, json=changed).json()["description"] == "Compras"
    assert Decimal(user.get(url).json()["amount"]) == Decimal("50.00")
    assert user.delete(url).status_code == 204
    assert user.get(url).status_code == 404


def test_cannot_delete_account_or_category_in_use(user, data):
    assert user.delete(f"/accounts/{data['account']['id']}").status_code == 409
    assert user.delete(f"/categories/{data['food']['id']}").status_code == 409
    for transaction in data["transactions"]:
        user.delete(f"/transactions/{transaction['id']}")
    assert user.delete(f"/accounts/{data['account']['id']}").status_code == 204
    assert user.delete(f"/categories/{data['food']['id']}").status_code == 204


def test_monthly_report_includes_first_and_last_day_only_of_that_month(user, data):
    report = user.get("/reports/monthly?year=2026&month=1").json()
    assert Decimal(report["income"]) == Decimal("3000.00")
    assert Decimal(report["expense"]) == Decimal("0.10")
    assert Decimal(report["net"]) == Decimal("2999.90")
    assert [c["name"] for c in report["by_category"]] == ["Salário", "Mercado"]


def test_empty_month_report(user):
    report = user.get("/reports/monthly?year=2026&month=6").json()
    assert Decimal(report["net"]) == 0
    assert report["by_category"] == []


def test_users_cannot_reach_each_others_data(user, data, login):
    other = {"headers": login("bia@example.com")}
    account = f"/accounts/{data['account']['id']}"
    category = f"/categories/{data['food']['id']}"
    transaction = f"/transactions/{data['transactions'][0]['id']}"

    assert user.get("/accounts", **other).json() == []
    assert user.get("/categories", **other).json() == []
    assert user.get("/transactions", **other).json() == {"items": [], "total": 0}
    assert user.get("/reports/monthly?year=2026&month=1", **other).json()["by_category"] == []

    for url in (account, transaction):
        assert user.get(url, **other).status_code == 404
    for url in (account, category, transaction):
        assert user.delete(url, **other).status_code == 404
    assert user.patch(category, json={"name": "X"}, **other).status_code == 404
    assert user.put(account, json={"name": "X"}, **other).status_code == 404
    assert user.put(transaction, json=payload(data), **other).status_code == 404
    assert user.post("/transactions", json=payload(data), **other).status_code == 404


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}
