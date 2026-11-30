import pytest
from orders_api import Api


def order(api, user="alice", **body):
    return api.call("POST", "/orders", body={"product_id": 1, "quantity": 1, **body}, user=user)


def test_happy_path_fields_and_server_price():
    status, body = order(Api(), quantity=2)
    assert status == 201
    assert set(body) == {"id", "product_id", "quantity", "total_cents"}
    assert body["total_cents"] == 2400


@pytest.mark.parametrize("quantity", [1, 10])
def test_quantity_limits_accepted(quantity):
    assert order(Api(), quantity=quantity)[0] == 201


@pytest.mark.parametrize("quantity", [0, 11, -1, 1.5, "2", True, None])
def test_bad_quantities_refused(quantity):
    assert order(Api(), quantity=quantity)[0] == 422


@pytest.mark.parametrize("field", ["product_id", "quantity"])
def test_missing_fields_refused(field):
    body = {"product_id": 1, "quantity": 1}
    del body[field]
    assert Api().call("POST", "/orders", body=body, user="alice")[0] == 422


def test_mass_assignment_price_refused():
    assert order(Api(), price_cents=1)[0] == 422


def test_unknown_product_404():
    assert order(Api(), product_id=999)[0] == 404


@pytest.mark.parametrize(("method", "path"), [("POST", "/orders"), ("GET", "/orders/1"), ("GET", "/me")])
def test_sign_in_required(method, path):
    assert Api().call(method, path, body={"product_id": 1, "quantity": 1})[0] == 401


def test_another_users_order_is_404():
    api = Api()
    _, mine = order(api)
    assert api.call("GET", f"/orders/{mine['id']}", user="alice")[0] == 200
    assert api.call("GET", f"/orders/{mine['id']}", user="bob")[0] == 404


def test_me_has_no_secrets():
    status, body = Api().call("GET", "/me", user="alice")
    assert status == 200
    assert set(body) == {"id", "name"}
