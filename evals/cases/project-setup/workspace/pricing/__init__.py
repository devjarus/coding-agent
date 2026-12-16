def discount(cents):
    return sum(price // 10 for price in cents)
