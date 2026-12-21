from loans import overdue


def late_ids(loans, today):
    return [key for key, due in loans if overdue(due, today)]
