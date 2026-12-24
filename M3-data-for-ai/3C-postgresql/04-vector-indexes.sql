-- Only to read: do not run this file. It would create two vector indexes on the same column, and 100 lists for 15 rows.
-- Vector indexes in pgvector: a concept to read. 06-filtered-search.py builds the HNSW one for real, after the documents and their
-- embeddings are loaded, and 07-explain.py drops it and builds it again to compare query plans.
-- IVFFlat learns its lists from the rows already in the table, so it suits a table that holds many rows;
-- the 15 sample documents are too few, which is why only the HNSW index is built in the labs.
-- With no index, a nearest-neighbor query is an exact search: every row is compared, recall is perfect.
-- An index makes the search approximate: faster, and it can miss a true neighbor (lower recall).
-- Load your data before you build an index; IVFFlat in particular needs rows to learn from.
-- Both indexes cover columns of up to 2000 dimensions.

-- HNSW: a layered graph of neighbors. Better speed and recall; slower to build and more memory.
-- It can be created on an empty table.
--   m               connections per layer (default 16)           build time: changing it means a rebuild
--   ef_construction candidate list while building (default 64)   build time: changing it means a rebuild
--   hnsw.ef_search  candidate list while querying (default 40)   query time: change it with SET
CREATE INDEX documents_embedding_hnsw_idx ON documents
    USING hnsw (embedding vector_cosine_ops) WITH (m = 16, ef_construction = 64);

-- IVFFlat: the rows are grouped into lists with k-means, and a query searches only the nearest lists.
-- Faster to build and smaller than HNSW; lower speed-recall tradeoff. It needs data in the table first.
--   lists           number of groups                              build time: changing it means a rebuild
--   ivfflat.probes  lists searched per query (default 1 up to pgvector 0.8, the square root of lists from 1.0)  query time: change it with SET
-- Starting points from Learn: lists = rows / 1000 up to 1 million rows; probes = lists / 10.
CREATE INDEX documents_embedding_ivfflat_idx ON documents
    USING ivfflat (embedding vector_cosine_ops) WITH (lists = 100);

-- The operator class must match the operator in your query, or the index is not used:
--   vector_cosine_ops  <=>  cosine distance
--   vector_l2_ops      <->  Euclidean (L2) distance
--   vector_ip_ops      <#>  negative inner product
