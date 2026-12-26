-- R2: продление аренды и список людей с доступом.
CREATE TABLE access_people (
    id INTEGER PRIMARY KEY,
    full_name TEXT NOT NULL CHECK (length(trim(full_name)) > 0),
    phone TEXT NOT NULL UNIQUE CHECK (length(trim(phone)) > 0)
);
CREATE TABLE access_grants (
    id INTEGER PRIMARY KEY,
    rental_id INTEGER NOT NULL REFERENCES rentals (id),
    person_id INTEGER NOT NULL REFERENCES access_people (id),
    status TEXT NOT NULL DEFAULT 'allowed' CHECK (status IN ('allowed', 'denied')),
    UNIQUE (rental_id, person_id)
);
CREATE INDEX access_grants_rental_status_idx ON access_grants (rental_id, status);
