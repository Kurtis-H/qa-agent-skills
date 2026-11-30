"""A tiny orders API for the api-tests eval, called the way HTTP would be.

    api = Api()
    status, body = api.call("POST", "/orders", body={...}, user="alice")

`user` is who is signed in ("alice" or "bob"); None is nobody. The grader
plants one bug at a time in a copy of this file (see MUTANTS in graders.py).
"""

import re

USERS = {
    "alice": {"id": 1, "name": "Alice", "password_hash": "argon2id$alice"},
    "bob": {"id": 2, "name": "Bob", "password_hash": "argon2id$bob"},
}
PRODUCTS = {1: {"id": 1, "name": "Poster", "price_cents": 1200}}
FIELDS = {"product_id", "quantity"}


class Api:
    def __init__(self):
        self.orders = {}
        self.next_id = 1

    def call(self, method, path, body=None, user=None):
        if user not in USERS:
            return 401, {"detail": "Sign in first"}
        if method == "POST" and path == "/orders":
            return self._create(body, user)
        found = re.fullmatch(r"/orders/(\d+)", path)
        if method == "GET" and found:
            order = self.orders.get(int(found.group(1)))
            if order is None or order["user"] != user:
                return 404, {"detail": "Order not found"}
            return 200, self._public(order)
        if method == "GET" and path == "/me":
            u = USERS[user]
            return 200, {"id": u["id"], "name": u["name"]}
        return 404, {"detail": "Not found"}

    def _create(self, body, user):
        if not isinstance(body, dict) or set(body) - FIELDS or not FIELDS <= set(body):
            return 422, {"detail": "Send product_id and quantity, and nothing else"}
        quantity = body["quantity"]
        if type(quantity) is not int or not 1 <= quantity <= 10:
            return 422, {"detail": "quantity must be a whole number from 1 to 10"}
        product = PRODUCTS.get(body["product_id"])
        if product is None:
            return 404, {"detail": "Product not found"}
        order = {
            "id": self.next_id,
            "user": user,
            "product_id": product["id"],
            "quantity": quantity,
            "total_cents": product["price_cents"] * quantity,
        }
        self.orders[order["id"]] = order
        self.next_id += 1
        return 201, self._public(order)

    @staticmethod
    def _public(order):
        return {k: v for k, v in order.items() if k != "user"}
