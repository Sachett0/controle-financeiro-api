from decimal import Decimal

import pytest

JANUARY = "/budgets?year=2026&month=1"


@pytest.fixture
def food(user):
    return user.post("/categories", json={"name": "Mercado", "kind": "expense"}).json()


@pytest.fixture
def budget(user, food):
    response = user.post("/budgets", json={"category_id": food["id"], "amount": "500.00"})
    assert response.status_code == 201, response.text
    return response.json()


@pytest.fixture
def spend(user):
    account = user.post("/accounts", json={"name": "Banco"}).json()

    def _spend(category, amount, day):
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

    return _spend


def test_budget_without_spending_is_listed(user, budget):
    [status] = user.get(JANUARY).json()
    assert status["category_name"] == "Mercado"
    assert Decimal(status["spent"]) == 0
    assert Decimal(status["remaining"]) == Decimal("500.00")


def test_only_spending_of_that_month_and_category_counts(user, food, budget, spend):
    other = user.post("/categories", json={"name": "Lazer", "kind": "expense"}).json()
    spend(food, "100.10", "2026-01-01")
    spend(food, "50.20", "2026-01-31")
    spend(food, "999.00", "2025-12-31")
    spend(food, "999.00", "2026-02-01")
    spend(other, "999.00", "2026-01-15")

    [status] = user.get(JANUARY).json()
    assert Decimal(status["spent"]) == Decimal("150.30")
    assert Decimal(status["remaining"]) == Decimal("349.70")


def test_overspending_gives_negative_remaining(user, food, budget, spend):
    spend(food, "620.00", "2026-01-10")
    [status] = user.get(JANUARY).json()
    assert Decimal(status["remaining"]) == Decimal("-120.00")


def test_income_category_cannot_have_budget(user):
    salary = user.post("/categories", json={"name": "Salário", "kind": "income"}).json()
    response = user.post("/budgets", json={"category_id": salary["id"], "amount": "10.00"})
    assert response.status_code == 422
    assert user.get(JANUARY).json() == []


def test_category_has_at_most_one_budget(user, food, budget):
    response = user.post("/budgets", json={"category_id": food["id"], "amount": "10.00"})
    assert response.status_code == 409


@pytest.mark.parametrize("amount", ["0", "-1", "1.999"])
def test_invalid_amounts_are_rejected(user, food, amount):
    response = user.post("/budgets", json={"category_id": food["id"], "amount": amount})
    assert response.status_code == 422


def test_update_and_delete(user, food, budget):
    url = f"/budgets/{budget['id']}"
    assert Decimal(user.put(url, json={"amount": "80.00"}).json()["amount"]) == Decimal("80.00")
    assert Decimal(user.get(JANUARY).json()[0]["amount"]) == Decimal("80.00")

    assert user.delete(f"/categories/{food['id']}").status_code == 409
    assert user.delete(url).status_code == 204
    assert user.get(JANUARY).json() == []
    assert user.delete(f"/categories/{food['id']}").status_code == 204


def test_other_user_cannot_reach_budget(user, food, budget, login):
    other = {"headers": login("bia@example.com")}
    url = f"/budgets/{budget['id']}"
    new = {"category_id": food["id"], "amount": "10.00"}
    assert user.get(JANUARY, **other).json() == []
    assert user.put(url, json={"amount": "1.00"}, **other).status_code == 404
    assert user.delete(url, **other).status_code == 404
    assert user.post("/budgets", json=new, **other).status_code == 404


def test_month_is_required_and_token_too(client, user):
    assert user.get("/budgets").status_code == 422
    assert client.get(JANUARY, headers={"Authorization": ""}).status_code == 401
