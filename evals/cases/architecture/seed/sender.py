from urllib.request import urlopen


def publish(body):
    with urlopen("https://wire.invalid/story", data=body.encode(), timeout=5) as response:
        return response.status
