MAX_MINOR = 99_999_999_999_999

MIGRATIONS = (
    (
        f"""
        CREATE TABLE subscribers (
            id INTEGER PRIMARY KEY,
            phone TEXT NOT NULL UNIQUE,
            name TEXT NOT NULL,
            balance_minor INTEGER NOT NULL DEFAULT 0
                CHECK (balance_minor BETWEEN 0 AND {MAX_MINOR})
        ) STRICT
        """,
        f"""
        CREATE TABLE operations (
            id INTEGER PRIMARY KEY,
            subscriber_id INTEGER NOT NULL REFERENCES subscribers(id),
            type TEXT NOT NULL CHECK (type IN ('top_up', 'charge')),
            amount_minor INTEGER NOT NULL CHECK (amount_minor BETWEEN 1 AND {MAX_MINOR}),
            description TEXT NOT NULL CHECK (length(description) BETWEEN 1 AND 250),
            created_at TEXT NOT NULL,
            balance_after_minor INTEGER NOT NULL
                CHECK (balance_after_minor BETWEEN 0 AND {MAX_MINOR}),
            idempotency_key TEXT,
            CHECK (type <> 'top_up' OR idempotency_key IS NOT NULL)
        ) STRICT
        """,
        """
        CREATE UNIQUE INDEX operations_idempotency
        ON operations (subscriber_id, type, idempotency_key)
        WHERE idempotency_key IS NOT NULL
        """,
        """
        CREATE INDEX operations_history
        ON operations (subscriber_id, id DESC)
        """,
    ),
)
