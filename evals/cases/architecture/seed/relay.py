import sender
import store


def pump():
    story = store.oldest()
    if story:
        sender.publish(story["body"])
        store.remove(story["rowid"])


if __name__ == "__main__":
    pump()
