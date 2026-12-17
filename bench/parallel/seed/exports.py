"""Public interface used by the order download service."""
from importlib import import_module

FIELDS = ("order_id", "customer", "amount")


def render(format_name, rows):
    if format_name not in ("csv", "json", "xml", "html"):
        raise ValueError(format_name)
    return import_module(format_name + "_export").render(rows)


def dollars(cents):
    whole, fraction = divmod(cents, 100)
    return f"{whole}.{fraction:02d}"
