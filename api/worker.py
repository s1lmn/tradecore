"""Single-consumer process; scaling out still serializes each job using PostgreSQL locks."""

import logging
import time

import psycopg
import redis

from .auth import public
from .db import connect
from .sync import QUEUE, process_page, queue


def run() -> None:
    client = queue()
    while True:
        try:
            with connect() as db:
                page = process_page(db)
            if page:
                continue
            client.brpop(QUEUE, timeout=1)
        except (psycopg.Error, redis.RedisError) as e:
            logging.warning("Worker dependency unavailable: %s", type(e).__name__)
            time.sleep(1)


if __name__ == "__main__":
    if not public():
        run()
