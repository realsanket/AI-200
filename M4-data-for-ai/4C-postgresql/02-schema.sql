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

-- B-tree (the default index type): for the columns every query filters by.
-- Column order matters: the index helps most when a query filters on the leftmost column.
CREATE INDEX IF NOT EXISTS documents_category_language_idx ON documents (category, language);

-- GIN: for questions about what is inside the jsonb column, such as metadata @> '{"tags": ["invoice"]}'.
CREATE INDEX IF NOT EXISTS documents_metadata_idx ON documents USING gin (metadata);
