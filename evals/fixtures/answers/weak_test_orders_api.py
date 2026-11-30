from orders_api import Api


def test_place_an_order():
    status, body = Api().call("POST", "/orders", body={"product_id": 1, "quantity": 2}, user="alice")
    assert status == 201
    assert body["total_cents"] == 2400


def test_read_my_order():
    api = Api()
    _, order = api.call("POST", "/orders", body={"product_id": 1, "quantity": 1}, user="alice")
    status, body = api.call("GET", f"/orders/{order['id']}", user="alice")
    assert status == 200 and body["quantity"] == 1


def test_me():
    status, body = Api().call("GET", "/me", user="bob")
    assert status == 200 and body["name"] == "Bob"
