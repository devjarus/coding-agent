from loans import overdue


def status(due, today):
    return "late" if overdue(due, today) else "current"
