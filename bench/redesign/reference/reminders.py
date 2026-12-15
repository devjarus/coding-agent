from messages import message
from selection import late_ids


def send(loans, today, deliver):
    for key in late_ids(loans, today):
        deliver(message(key))
