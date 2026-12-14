-- Built after the bulk load, so the load does not maintain them row by row.

-- B-tree (the default index type): for the columns every query filters by.
-- Column order matters: the index helps most when a query filters on the leftmost column.
CREATE INDEX IF NOT EXISTS documents_category_language_idx ON documents (category, language);

-- GIN: for questions about what is inside the jsonb column, such as metadata @> '{"tags": ["invoice"]}'.
CREATE INDEX IF NOT EXISTS documents_metadata_idx ON documents USING gin (metadata);

-- B-tree on the date: range filters such as created_at >= now() - interval '1 day' can use it.
CREATE INDEX IF NOT EXISTS documents_created_at_idx ON documents (created_at);
