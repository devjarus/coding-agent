"""Connect freight quotes, checkout, warehouse holds and durable delivery."""
import billing
import routes


class NoRoute(Exception):
    """No shipment meets the routing requirements."""


class OverBudget(Exception):
    """The full invoice exceeds the order limit."""


def place(inventory, outbox, order):
    key = order["id"]
    route = routes.plan(order["legs"], order["origin"], order["destination"],
                        order["ready_at"], order["weight"], **order.get("routing", {}))
    if route is None:
        raise NoRoute(key)
    if not order["lines"]:
        raise ValueError("expected at least one order line")
    total = billing.invoice(order["lines"], shipping_cents=route["cost"])["total_cents"]
    if "max_total_cents" in order:
        limit = order["max_total_cents"]
        if type(limit) is not int or limit < 0:
            raise ValueError("invalid order limit")
        if total > limit:
            raise OverBudget(key)

    items = {}
    for line in order["lines"]:
        sku = line["sku"]
        items[sku] = items.get(sku, 0) + line["qty"]
    try:
        previous = inventory.status(key)
    except KeyError:
        previous = None
    if previous == "released":
        raise ValueError("cannot reuse a released order")
    lots = inventory.reserve(key, items)
    receipt = dict(id=key, lots=lots, route=route, total_cents=total)
    try:
        outbox.put(key, receipt)
    except Exception:
        # A failed replay must not cancel a successful placement.
        if previous is None and inventory.status(key) == "held":
            inventory.release(key)
        raise
    return receipt


def _dispatch(inventory, outbox, message):
    key = message["key"]
    state = inventory.status(key)
    if state == "held":
        inventory.ship(key)
    outbox.ack(key, message["token"])
    return key if state in ("held", "shipped") else None


def dispatch_one(inventory, outbox, worker):
    message = outbox.claim(worker)
    if message is not None:
        return _dispatch(inventory, outbox, message)
    return None


def dispatch_many(inventory, outbox, worker, limit):
    shipped = []
    for message in outbox.claim_many(worker, limit):
        key = _dispatch(inventory, outbox, message)
        if key is not None:
            shipped.append(key)
    return shipped
