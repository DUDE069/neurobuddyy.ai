-- Hospital Location & Coordinate Verification Schema (SQLite)
-- All coordinates, place_ids, and map URIs must originate from live backend geocoding APIs.

CREATE TABLE IF NOT EXISTS hospitals (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    name              TEXT NOT NULL,
    town              TEXT NOT NULL DEFAULT '',
    district          TEXT NOT NULL DEFAULT '',
    state             TEXT NOT NULL DEFAULT '',
    search_query      TEXT NOT NULL UNIQUE,
    latitude          REAL,
    longitude         REAL,
    place_id          TEXT,
    mappls_eloc       TEXT,
    formatted_address TEXT,
    google_maps_uri   TEXT,
    coord_source      TEXT CHECK (
        coord_source IS NULL OR coord_source IN (
            'google_places_verified',
            'google_places_only',
            'mappls_fallback',
            'manual_verified'
        )
    ),
    confidence_score  INTEGER NOT NULL DEFAULT 0 CHECK (confidence_score >= 0 AND confidence_score <= 100),
    is_verified       INTEGER NOT NULL DEFAULT 0 CHECK (is_verified IN (0, 1)),
    needs_review      INTEGER NOT NULL DEFAULT 0 CHECK (needs_review IN (0, 1)),
    review_reason     TEXT,
    last_verified_at  TEXT,
    created_at        TEXT NOT NULL,
    updated_at        TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_hospitals_verified ON hospitals (is_verified);
CREATE INDEX IF NOT EXISTS idx_hospitals_location ON hospitals (state, district, town);
CREATE INDEX IF NOT EXISTS idx_hospitals_name ON hospitals (name);

CREATE TABLE IF NOT EXISTS query_cache (
    normalized_query  TEXT PRIMARY KEY,
    hospital_id       INTEGER,
    response_json     TEXT NOT NULL,
    cached_at_epoch   INTEGER NOT NULL,
    FOREIGN KEY (hospital_id) REFERENCES hospitals(id) ON DELETE SET NULL
);
