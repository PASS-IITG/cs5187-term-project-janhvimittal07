DROP TABLE IF EXISTS top CASCADE;
CREATE TABLE top (k int NOT NULL, a int,
                  b int GENERATED ALWAYS AS (CASE WHEN a > 0 THEN a END) VIRTUAL NOT NULL)
  PARTITION BY LIST (k);
CREATE TABLE p1 PARTITION OF top (b GENERATED ALWAYS AS (a + 100) VIRTUAL) FOR VALUES IN (1);
INSERT INTO top (k, a) VALUES (1, -1), (1, 5);    -- accepted: NOT NULL is checked with p1's expression (99, 105)
SELECT a, b FROM top ORDER BY a;                   -- read with top's expression: b is NULL for a = -1, despite NOT NULL
SELECT count(*) FROM top WHERE b IS NULL;          -- 0 (planner drops the qual: b is NOT NULL)
SELECT sum(CASE WHEN b IS NULL THEN 1 ELSE 0 END) FROM top;  -- 1
SELECT count(*) FROM top WHERE b IS NOT NULL;      -- 2, yet one of the two rows shows b as NULL
