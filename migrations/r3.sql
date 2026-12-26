-- R3: очередь по минимальному размеру и выбранному периоду.
CREATE TABLE waitlist (
    id INTEGER PRIMARY KEY,
    client_id INTEGER NOT NULL REFERENCES clients (id),
    min_size_m2 REAL NOT NULL CHECK (min_size_m2 > 0),
    requested_start TEXT NOT NULL,
    requested_end TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'waiting'
        CHECK (status IN ('waiting', 'offered', 'accepted', 'cancelled', 'expired')),
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    locker_id INTEGER REFERENCES lockers (id),
    CHECK (requested_start < requested_end),
    CHECK ((status IN ('waiting', 'cancelled', 'expired') AND locker_id IS NULL)
        OR (status IN ('offered', 'accepted') AND locker_id IS NOT NULL))
);
CREATE INDEX waitlist_queue_idx ON waitlist (status, created_at, id);
CREATE UNIQUE INDEX waitlist_no_duplicate
    ON waitlist (client_id, min_size_m2, requested_start, requested_end)
    WHERE status IN ('waiting', 'offered');
