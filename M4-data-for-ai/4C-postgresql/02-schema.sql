-- The support documents: one row per article, its metadata beside its text.
CREATE TABLE IF NOT EXISTS documents (
    id          integer PRIMARY KEY,                 -- a primary key gets a B-tree index automatically
    title       text NOT NULL,
    category    text NOT NULL,                       -- Security, Billing, Account
    language    text NOT NULL DEFAULT 'en',
    content     text NOT NULL,
    metadata    jsonb NOT NULL DEFAULT '{}',         -- flexible attributes: jsonb, not json
    created_at  timestamptz NOT NULL DEFAULT now()   -- timestamptz stores UTC
);

-- Secondary indexes are built after the bulk load: see 02-indexes.sql
