from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from fastapi.testclient import TestClient

from app.main import create_app


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(tmp_path / "test.sqlite3")) as test_client:
        yield test_client


@pytest.fixture
def account(client):
    response = client.post("/subscribers", json={"phone": "+7 (700) 000-00-07", "name": "Иван"})
    assert response.status_code == 201
    return f"/subscribers/{response.json()['id']}"


def top_up(client, account, amount, key="payment-1"):
    return client.post(f"{account}/top-up", json={"amount": amount}, headers={"Idempotency-Key": key})


def charge(client, account, amount):
    return client.post(f"{account}/charge", json={"amount": amount, "description": "Абонентская плата"})


def test_insufficient_funds_leave_balance_and_history_intact(client, account):
    operation = top_up(client, account, "10.00").json()

    rejected = charge(client, account, "10.01")

    assert rejected.status_code == 409
    assert rejected.json()["detail"] == "Недостаточно средств на балансе."
    assert client.get(account).json()["balance"] == "10.00"
    assert client.get(f"{account}/operations").json()["items"] == [operation]


def test_top_up_replays_original_result_after_later_charge(client, account):
    first = top_up(client, account, "100.15", "payment-123")
    assert first.status_code == 200
    assert charge(client, account, "11.01").status_code == 200

    repeated = top_up(client, account, "100.15", "payment-123")

    assert repeated.status_code == 200
    assert repeated.json() == first.json()
    assert client.get(account).json()["balance"] == "89.14"
    assert len(client.get(f"{account}/operations").json()["items"]) == 2


@pytest.mark.parametrize("bad_amount", ["0", "0.00", "-10.00", "кошелёк", "0.001", "NaN", "1e2", 5, None])
def test_invalid_amount_rejected_by_both_operations(client, account, bad_amount):
    assert top_up(client, account, bad_amount).status_code == 422
    assert charge(client, account, bad_amount).status_code == 422
    assert client.get(account).json()["balance"] == "0.00"
    assert client.get(f"{account}/operations").json()["items"] == []


def test_key_required_and_cannot_repeat_with_different_amount(client, account):
    missing = client.post(f"{account}/top-up", json={"amount": "30.00"})
    assert missing.status_code == 422
    assert top_up(client, account, "30.00").status_code == 200
    conflict = top_up(client, account, "30.01")
    assert conflict.status_code == 409
    assert client.get(account).json()["balance"] == "30.00"


def test_phone_lookup_and_duplicate_number(client, account):
    found = client.get("/subscribers", params={"phone": "77000000007"})
    assert found.status_code == 200
    assert found.json() == client.get(account).json()
    duplicate = client.post("/subscribers", json={"phone": "+77000000007", "name": "Олег"})
    assert duplicate.status_code == 409
    for suffix in ("", "/operations"):
        assert client.get(f"/subscribers/999{suffix}").status_code == 404


def test_cursor_has_no_duplicates_after_new_operation(client, account):
    saved = [top_up(client, account, "0.10", str(i)).json() for i in range(3)]
    history = f"{account}/operations"
    first = client.get(history, params={"limit": 2}).json()
    assert first["items"] == [saved[2], saved[1]]
    new = top_up(client, account, "0.20", "later").json()
    assert new["balance_after"] == "0.50"

    second = client.get(history, params={"limit": 2, "before_id": first["next_cursor"]}).json()

    assert second == {"items": [saved[0]], "next_cursor": None}
    assert client.get(history, params={"limit": 0}).status_code == 422


def test_concurrent_charges_cannot_overdraw_account(client, account):
    assert top_up(client, account, "100.00").status_code == 200
    barrier = Barrier(2, timeout=5)

    def submit():
        barrier.wait()
        return charge(client, account, "70.00").status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = list(pool.map(lambda _: submit(), range(2)))

    assert sorted(statuses) == [200, 409]
    assert client.get(account).json()["balance"] == "30.00"
    assert [item["type"] for item in client.get(f"{account}/operations").json()["items"]] == ["charge", "top_up"]


def test_concurrent_top_ups_with_same_key_write_once(client, account):
    barrier = Barrier(2, timeout=5)

    def submit():
        barrier.wait()
        return top_up(client, account, "45.50")

    with ThreadPoolExecutor(max_workers=2) as pool:
        first, second = pool.submit(submit), pool.submit(submit)
        first_response, second_response = first.result(), second.result()

    assert first_response.status_code == second_response.status_code == 200
    assert first_response.json() == second_response.json()
    assert client.get(account).json()["balance"] == "45.50"
    assert client.get(f"{account}/operations").json()["items"] == [first_response.json()]


def test_migration_reopen_preserves_data(tmp_path):
    path = tmp_path / "reopen.sqlite"
    with TestClient(create_app(path)) as client:
        subscriber = client.post("/subscribers", json={"phone": "+77000000003", "name": "Иван"}).json()
        account = f"/subscribers/{subscriber['id']}"
        assert top_up(client, account, "8.50").status_code == 200

    with TestClient(create_app(path)) as client:
        assert client.get(account).json()["balance"] == "8.50"
        assert len(client.get(f"{account}/operations").json()["items"]) == 1


def test_charge_can_be_retried_with_a_key(client, account):
    assert top_up(client, account, "50.00").status_code == 200
    headers = {"Idempotency-Key": "operator-request"}
    body = {"amount": "15.00", "description": "Услуга"}
    first = client.post(f"{account}/charge", json=body, headers=headers)
    repeated = client.post(f"{account}/charge", json=body, headers=headers)

    assert first.status_code == repeated.status_code == 200
    assert first.json() == repeated.json()
    assert client.get(account).json()["balance"] == "35.00"
