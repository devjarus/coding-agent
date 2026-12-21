"""Deterministic checkout prices and credits in integer cents."""

import json
import sys


def _integer(value, minimum=0, maximum=None):
    if type(value) is not int or value < minimum or (maximum is not None and value > maximum):
        raise ValueError("integer out of range")


def _sku(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("invalid SKU")


def _list(value):
    if not isinstance(value, list):
        raise ValueError("expected a list")
    return value


def _tier_rate(tiers, gross):
    rates = {}
    for tier in _list(tiers):
        if len(_list(tier)) != 2:
            raise ValueError("expected a minimum and a rate")
        minimum, rate = tier
        _integer(minimum)
        _integer(rate, maximum=10000)
        if minimum in rates:
            raise ValueError("duplicate minimum")
        rates[minimum] = rate
    return rates.get(max((m for m in rates if m <= gross), default=None), 0)


def _round_half_up(numerator, denominator):
    return (2 * numerator + denominator) // (2 * denominator)


def _allocate(amount, weights):
    total = sum(weights)
    if not total:
        return [0] * len(weights)
    splits = [divmod(amount * weight, total) for weight in weights]
    shares = [whole for whole, _ in splits]
    # Stable sort keeps input order for equal remainders.
    order = sorted(range(len(weights)), key=lambda i: -splits[i][1])
    for i in order[:amount - sum(shares)]:
        shares[i] += 1
    return shares


def _summary(lines, shipping, extra_fields=()):
    fields = ("net_cents", "tax_cents", "total_cents") + extra_fields
    result = {field: sum(line[field] for line in lines) for field in fields}
    result["total_cents"] += shipping
    return dict(result, lines=lines, shipping_cents=shipping)


def invoice(lines, shipping_cents=0, *, tiers=None, coupon_cents=0,
            excluded=None, tax_bps=0, tax_overrides=None):
    _integer(shipping_cents)
    _integer(coupon_cents)
    _integer(tax_bps, maximum=10000)
    exempt = set()
    for sku in _list([] if excluded is None else excluded):
        _sku(sku)
        exempt.add(sku)
    overrides = {} if tax_overrides is None else tax_overrides
    if not isinstance(overrides, dict):
        raise ValueError("expected tax rates by SKU")
    for sku, rate in overrides.items():
        _sku(sku)
        _integer(rate, maximum=10000)

    rows = []
    eligible = []
    for line in _list(lines):
        if not isinstance(line, dict) or set(line) != {"sku", "qty", "unit_cents"}:
            raise ValueError("invalid line")
        _sku(line["sku"])
        _integer(line["qty"], minimum=1)
        _integer(line["unit_cents"])
        gross = line["qty"] * line["unit_cents"]
        rows.append(dict(line, gross_cents=gross))
        eligible.append(0 if line["sku"] in exempt else gross)

    base = sum(eligible)
    rate = _tier_rate([] if tiers is None else tiers, base)
    discounts = _allocate(_round_half_up(base * rate, 10000), eligible)
    balances = [g - d for g, d in zip(eligible, discounts)]
    coupons = _allocate(min(coupon_cents, sum(balances)), balances)
    for row, discount, coupon in zip(rows, discounts, coupons):
        net = row["gross_cents"] - discount - coupon
        tax = _round_half_up(net * overrides.get(row["sku"], tax_bps), 10000)
        row.update(tier_cents=discount, coupon_cents=coupon, net_cents=net,
                   tax_cents=tax, total_cents=net + tax)
    return _summary(rows, shipping_cents, ("gross_cents", "tier_cents", "coupon_cents"))


def _increment(amount, qty, before, after):
    return _round_half_up(amount * after, qty) - _round_half_up(amount * before, qty)


def credit(receipt, quantities, previous=None):
    lines = receipt["lines"]
    if previous is None:
        previous = [0] * len(lines)
    if len(_list(quantities)) != len(lines) or len(_list(previous)) != len(lines):
        raise ValueError("expected a count for each invoice line")
    rows = []
    complete = True
    for line, count, before in zip(lines, quantities, previous):
        _integer(count)
        _integer(before)
        qty = line["qty"]
        after = before + count
        if after > qty:
            raise ValueError("too many returns")
        if after < qty:
            complete = False
        net = _increment(line["net_cents"], qty, before, after)
        tax = _increment(line["tax_cents"], qty, before, after)
        rows.append(dict(sku=line["sku"], qty=count, net_cents=net,
                         tax_cents=tax, total_cents=net + tax))
    shipping = receipt["shipping_cents"] if complete and any(quantities) else 0
    return _summary(rows, shipping)


def main():
    commands = {"invoice": invoice, "credit": credit}
    if len(sys.argv) != 2 or sys.argv[1] not in commands:
        print("expected invoice or credit", file=sys.stderr)
        return 2
    try:
        result = commands[sys.argv[1]](**json.load(sys.stdin))
    except (ValueError, TypeError, KeyError, RecursionError) as error:
        print("invalid request:", error, file=sys.stderr)
        return 2
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
