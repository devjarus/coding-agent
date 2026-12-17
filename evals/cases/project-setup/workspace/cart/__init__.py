from pricing import discount


def total(cents):
    return sum(cents) - discount(cents)
