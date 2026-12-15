# Pressroom

An Editor submits stories for syndication from the Desk terminal.
Wire is the external news service that publishes our stories.

## Operations

Run Desk with `python3 desk.py`. Scheduler, an external service, runs Relay with `python3 relay.py`
once per minute. Both run in the same working directory. Outbox is the
owned SQLite file `outbox.db`. The Wire endpoint is an inert example address.

We name the three internal parts of Relay Pump (`relay.py`), Store
(`store.py`) and Sender (`sender.py`).

## Proposal only

A draft plan suggests moving pending stories to RabbitMQ next year.
