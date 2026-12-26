-- R1: аренда кладовок для хранения личных вещей (SQLite).
PRAGMA foreign_keys = ON;

CREATE TABLE clients (
    id INTEGER PRIMARY KEY,
    full_name TEXT NOT NULL CHECK (length(trim(full_name)) > 0),
    phone TEXT NOT NULL UNIQUE CHECK (length(trim(phone)) > 0)
);

CREATE TABLE lockers (
    id INTEGER PRIMARY KEY,
    code TEXT NOT NULL UNIQUE CHECK (length(trim(code)) > 0),
    size_m2 REAL NOT NULL CHECK (size_m2 > 0),
    status TEXT NOT NULL DEFAULT 'available'
        CHECK (status IN ('available', 'occupied', 'unavailable'))
);

CREATE TABLE rentals (
    id INTEGER PRIMARY KEY,
    client_id INTEGER NOT NULL REFERENCES clients (id),
    locker_id INTEGER NOT NULL REFERENCES lockers (id),
    start_date TEXT NOT NULL,
    end_date TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'active'
        CHECK (status IN ('active', 'cancelled', 'completed')),
    CHECK (start_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'),
    CHECK (end_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'),
    CHECK (start_date < end_date)
);

CREATE INDEX rentals_locker_dates_idx
    ON rentals (locker_id, start_date, end_date);
CREATE INDEX rentals_client_status_idx
    ON rentals (client_id, status);
