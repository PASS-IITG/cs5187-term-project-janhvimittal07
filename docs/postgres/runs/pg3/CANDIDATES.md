
## candidate_new - clauses - hunt_pg3_clauses_r2

* kind: norec_diff in config `norec`; signature: `norec_diff@norec: select sum ( case when not row ( i ) is null then N else N end ) from i full join i on i = i`
* detail: norec p=ROW(a.x, b.y) IS NOT NULL: count 1 vs sum(case) 3003
```sql
CREATE TABLE a (id int PRIMARY KEY, x int NOT NULL, y int, b bool NOT NULL, t text NOT NULL);
CREATE TABLE b (id int PRIMARY KEY, x int NOT NULL, y int, b bool NOT NULL);
CREATE TABLE c (id int, x int, y int, b bool, nv int);
INSERT INTO a SELECT i, i % 7, CASE WHEN i % 5 = 0 THEN NULL ELSE i % 11 END, i % 2 = 0, 'v' || (i % 13) FROM generate_series(1, 3000) i;
INSERT INTO c SELECT i % 37, CASE WHEN i % 4 = 0 THEN NULL ELSE i % 8 END, CASE WHEN i % 6 = 0 THEN NULL ELSE i % 10 END, CASE WHEN i % 7 = 0 THEN NULL ELSE i % 2 = 0 END, CASE WHEN i % 9 = 0 THEN NULL ELSE i END FROM generate_series(1, 1500) i;
INSERT INTO a VALUES (900001, 1::integer, NULL, true, 'e');
INSERT INTO b VALUES (900001, 1::integer, 1::integer, false);
INSERT INTO c VALUES (900001, 1::integer, NULL, NULL, NULL);
INSERT INTO a VALUES (900002, (-1)::integer, NULL, true, 'e');
INSERT INTO c VALUES (900002, (-1)::integer, NULL, NULL, NULL);
INSERT INTO a VALUES (900003, 0::integer, NULL, true, 'e');
INSERT INTO c VALUES (900003, 0::integer, NULL, NULL, NULL);
INSERT INTO c VALUES (NULL, NULL, NULL, NULL, NULL), (1, 1, 1, true, 1), (1, 1, 1, true, 1);
ALTER TABLE c ADD CONSTRAINT c_nv_nn NOT NULL nv NOT VALID;
CREATE TABLE ih (id int, x int NOT NULL NO INHERIT);
CREATE TABLE ihc (z int) INHERITS (ih);
INSERT INTO ih SELECT i, i % 4 FROM generate_series(1, 20) i;
INSERT INTO ihc SELECT i, CASE WHEN i % 3 = 0 THEN NULL ELSE i END, i FROM generate_series(15, 40) i;
CREATE TABLE p (id int NOT NULL, x int NOT NULL, y int) PARTITION BY RANGE (id);
CREATE TABLE p1 PARTITION OF p FOR VALUES FROM (MINVALUE) TO (30);
CREATE TABLE p2 PARTITION OF p FOR VALUES FROM (30) TO (MAXVALUE);
INSERT INTO p SELECT i, i % 5, NULLIF(i % 4, 0) FROM generate_series(1, 60) i;
ANALYZE a;
ANALYZE b;
ANALYZE c;
ANALYZE ih;
ANALYZE p;
SELECT COUNT(*) FROM a FULL JOIN b ON a.id = b.id WHERE ROW(a.x, b.y) IS NOT NULL;
SELECT SUM(CASE WHEN NOT ROW(a.x, b.y) IS NULL THEN 1 ELSE 0 END) FROM a FULL JOIN b ON a.id = b.id;
```
Before reporting: search the pgsql-bugs archive and `git log --grep` on master; reduce by hand; confirm on REL_19_STABLE/master.

## candidate_new - clauses - hunt_pg3_clauses_r2

* kind: norec_diff in config `norec`; signature: `norec_diff@norec: select sum ( case when not i in ( select i from i where not ( i ) is null ) then N else N end ) from i as i`
* detail: norec p=NOT o.x IN (SELECT c.y FROM c WHERE (c.y, c.id) IS NOT NULL): count 1 vs sum(case) 0
```sql
CREATE TABLE a (id int PRIMARY KEY, x int NOT NULL, y int, b bool NOT NULL, t text NOT NULL);
CREATE TABLE b (id int PRIMARY KEY, x int NOT NULL, y int, b bool NOT NULL);
CREATE TABLE c (id int, x int, y int, b bool, nv int);
INSERT INTO a SELECT i, i % 7, CASE WHEN i % 5 = 0 THEN NULL ELSE i % 11 END, i % 2 = 0, 'v' || (i % 13) FROM generate_series(1, 60) i;
INSERT INTO c SELECT i % 37, CASE WHEN i % 4 = 0 THEN NULL ELSE i % 8 END, CASE WHEN i % 6 = 0 THEN NULL ELSE i % 10 END, CASE WHEN i % 7 = 0 THEN NULL ELSE i % 2 = 0 END, CASE WHEN i % 9 = 0 THEN NULL ELSE i END FROM generate_series(1, 50) i;
INSERT INTO a VALUES (900001, 0::integer, NULL, true, 'e');
INSERT INTO c VALUES (900001, 0::integer, NULL, NULL, NULL);
INSERT INTO a VALUES (900002, (-2147483647)::integer, NULL, true, 'e');
INSERT INTO b VALUES (900002, (-2147483647)::integer, (-2147483647)::integer, false);
INSERT INTO c VALUES (900002, (-2147483647)::integer, NULL, NULL, NULL);
INSERT INTO a VALUES (900003, 1::integer, NULL, true, 'e');
INSERT INTO b VALUES (900003, 1::integer, 1::integer, false);
INSERT INTO c VALUES (900003, 1::integer, NULL, NULL, NULL);
INSERT INTO c VALUES (NULL, NULL, NULL, NULL, NULL), (1, 1, 1, true, 1), (1, 1, 1, true, 1);
CREATE TABLE ih (id int, x int NOT NULL NO INHERIT);
CREATE TABLE ihc (z int) INHERITS (ih);
INSERT INTO ih SELECT i, i % 4 FROM generate_series(1, 20) i;
INSERT INTO ihc SELECT i, CASE WHEN i % 3 = 0 THEN NULL ELSE i END, i FROM generate_series(15, 40) i;
CREATE TABLE p (id int NOT NULL, x int NOT NULL, y int) PARTITION BY RANGE (id);
CREATE TABLE p1 PARTITION OF p FOR VALUES FROM (MINVALUE) TO (30);
CREATE TABLE p2 PARTITION OF p FOR VALUES FROM (30) TO (MAXVALUE);
INSERT INTO p SELECT i, i % 5, NULLIF(i % 4, 0) FROM generate_series(1, 60) i;
ANALYZE a;
ANALYZE b;
ANALYZE c;
ANALYZE ih;
ANALYZE p;
SELECT COUNT(*) FROM c AS o WHERE NOT o.x IN (SELECT c.y FROM c WHERE (c.y, c.id) IS NOT NULL);
SELECT SUM(CASE WHEN NOT o.x IN (SELECT c.y FROM c WHERE NOT (c.y, c.id) IS NULL) THEN 1 ELSE 0 END) FROM c AS o;
```
Before reporting: search the pgsql-bugs archive and `git log --grep` on master; reduce by hand; confirm on REL_19_STABLE/master.

## candidate_new - clauses - hunt_pg3_clauses_r2

* kind: norec_diff in config `norec`; signature: `norec_diff@norec: select sum ( case when not row ( s . i ) is null then N else N end ) from i left join lateral ( select i from i where i = i ) as s on true`
* detail: norec p=ROW(s.x, a.y) IS NOT NULL: count 0 vs sum(case) 50
```sql
CREATE TABLE a (id int PRIMARY KEY, x int NOT NULL, y int, b bool NOT NULL, t text NOT NULL);
CREATE TABLE b (id int PRIMARY KEY, x int NOT NULL, y int, b bool NOT NULL);
CREATE TABLE c (id int, x int, y int, b bool, nv int);
INSERT INTO a SELECT i, i % 7, CASE WHEN i % 5 = 0 THEN NULL ELSE i % 11 END, i % 2 = 0, 'v' || (i % 13) FROM generate_series(1, 60) i;
INSERT INTO a VALUES (900001, 2147483646::integer, NULL, true, 'e');
INSERT INTO b VALUES (900001, 2147483646::integer, 2147483646::integer, false);
INSERT INTO c VALUES (900001, 2147483646::integer, NULL, NULL, NULL);
INSERT INTO a VALUES (900002, (-2147483648)::integer, NULL, true, 'e');
INSERT INTO c VALUES (900002, (-2147483648)::integer, NULL, NULL, NULL);
INSERT INTO a VALUES (900003, 1::integer, NULL, true, 'e');
INSERT INTO b VALUES (900003, 1::integer, 1::integer, false);
INSERT INTO c VALUES (900003, 1::integer, NULL, NULL, NULL);
INSERT INTO c VALUES (NULL, NULL, NULL, NULL, NULL), (1, 1, 1, true, 1), (1, 1, 1, true, 1);
ALTER TABLE c ADD CONSTRAINT c_nv_nn NOT NULL nv NOT VALID;
CREATE TABLE ih (id int, x int NOT NULL NO INHERIT);
CREATE TABLE ihc (z int) INHERITS (ih);
INSERT INTO ih SELECT i, i % 4 FROM generate_series(1, 20) i;
INSERT INTO ihc SELECT i, CASE WHEN i % 3 = 0 THEN NULL ELSE i END, i FROM generate_series(15, 40) i;
CREATE TABLE p (id int NOT NULL, x int NOT NULL, y int) PARTITION BY RANGE (id);
CREATE TABLE p1 PARTITION OF p FOR VALUES FROM (MINVALUE) TO (30);
CREATE TABLE p2 PARTITION OF p FOR VALUES FROM (30) TO (MAXVALUE);
INSERT INTO p SELECT i, i % 5, NULLIF(i % 4, 0) FROM generate_series(1, 60) i;
ANALYZE a;
ANALYZE b;
ANALYZE c;
ANALYZE ih;
ANALYZE p;
SELECT COUNT(*) FROM a LEFT JOIN LATERAL (SELECT b.id, b.x, b.b FROM b WHERE b.id = a.id) AS s ON TRUE WHERE ROW(s.x, a.y) IS NOT NULL;
SELECT SUM(CASE WHEN NOT ROW(s.x, a.y) IS NULL THEN 1 ELSE 0 END) FROM a LEFT JOIN LATERAL (SELECT b.id, b.x, b.b FROM b WHERE b.id = a.id) AS s ON TRUE;
```
Before reporting: search the pgsql-bugs archive and `git log --grep` on master; reduce by hand; confirm on REL_19_STABLE/master.

## candidate_new - clauses - hunt_pg3_clauses_r2

* kind: norec_diff in config `norec`; signature: `norec_diff@norec: select sum ( case when not ( i ) is null then N else N end ) from ( i join i using ( i ) as i right join i on i = i`
* detail: norec p=(j.x, c.b) IS NOT NULL: count 0 vs sum(case) 8
```sql
CREATE TABLE a (id int PRIMARY KEY, x int NOT NULL, y int, b bool NOT NULL, t text NOT NULL);
CREATE TABLE b (id int PRIMARY KEY, x int NOT NULL, y int, b bool NOT NULL);
CREATE TABLE c (id int, x int, y int, b bool, nv int);
INSERT INTO a SELECT i, i % 7, CASE WHEN i % 5 = 0 THEN NULL ELSE i % 11 END, i % 2 = 0, 'v' || (i % 13) FROM generate_series(1, 4) i;
INSERT INTO c SELECT i % 37, CASE WHEN i % 4 = 0 THEN NULL ELSE i % 8 END, CASE WHEN i % 6 = 0 THEN NULL ELSE i % 10 END, CASE WHEN i % 7 = 0 THEN NULL ELSE i % 2 = 0 END, CASE WHEN i % 9 = 0 THEN NULL ELSE i END FROM generate_series(1, 6) i;
INSERT INTO a VALUES (900001, (-1)::integer, NULL, true, 'e');
INSERT INTO c VALUES (900001, (-1)::integer, NULL, NULL, NULL);
INSERT INTO a VALUES (900002, 0::integer, NULL, true, 'e');
INSERT INTO b VALUES (900002, 0::integer, 0::integer, false);
INSERT INTO c VALUES (900002, 0::integer, NULL, NULL, NULL);
INSERT INTO a VALUES (900003, 2147483646::integer, NULL, true, 'e');
INSERT INTO c VALUES (900003, 2147483646::integer, NULL, NULL, NULL);
INSERT INTO c VALUES (NULL, NULL, NULL, NULL, NULL), (1, 1, 1, true, 1), (1, 1, 1, true, 1);
ALTER TABLE c ADD CONSTRAINT c_nv_nn NOT NULL nv NOT VALID;
CREATE TABLE ih (id int, x int NOT NULL NO INHERIT);
CREATE TABLE ihc (z int) INHERITS (ih);
INSERT INTO ih SELECT i, i % 4 FROM generate_series(1, 20) i;
INSERT INTO ihc SELECT i, CASE WHEN i % 3 = 0 THEN NULL ELSE i END, i FROM generate_series(15, 40) i;
CREATE TABLE p (id int NOT NULL, x int NOT NULL, y int) PARTITION BY RANGE (id);
CREATE TABLE p1 PARTITION OF p FOR VALUES FROM (MINVALUE) TO (30);
CREATE TABLE p2 PARTITION OF p FOR VALUES FROM (30) TO (MAXVALUE);
INSERT INTO p SELECT i, i % 5, NULLIF(i % 4, 0) FROM generate_series(1, 60) i;
CREATE INDEX ON c (x);
ANALYZE a;
ANALYZE b;
ANALYZE c;
ANALYZE ih;
ANALYZE p;
SELECT COUNT(*) FROM (b JOIN a USING (x)) AS j RIGHT JOIN c ON j.x = c.y WHERE (j.x, c.b) IS NOT NULL;
SELECT SUM(CASE WHEN NOT (j.x, c.b) IS NULL THEN 1 ELSE 0 END) FROM (b JOIN a USING (x)) AS j RIGHT JOIN c ON j.x = c.y;
```
Before reporting: search the pgsql-bugs archive and `git log --grep` on master; reduce by hand; confirm on REL_19_STABLE/master.

## candidate_new - clauses - hunt_pg3_clauses_r2

* kind: norec_diff in config `norec`; signature: `norec_diff@norec: select sum ( case when not row ( i ) is null then N else N end ) from i left join i using ( i )`
* detail: norec p=ROW(b.x, x) IS NOT NULL: count 2 vs sum(case) 10
```sql
CREATE TABLE a (id int PRIMARY KEY, x int NOT NULL, y int, b bool NOT NULL, t text NOT NULL);
CREATE TABLE b (id int PRIMARY KEY, x int NOT NULL, y int, b bool NOT NULL);
CREATE TABLE c (id int, x int, y int, b bool, nv int);
INSERT INTO c SELECT i % 37, CASE WHEN i % 4 = 0 THEN NULL ELSE i % 8 END, CASE WHEN i % 6 = 0 THEN NULL ELSE i % 10 END, CASE WHEN i % 7 = 0 THEN NULL ELSE i % 2 = 0 END, CASE WHEN i % 9 = 0 THEN NULL ELSE i END FROM generate_series(1, 6) i;
INSERT INTO a VALUES (900001, (-1)::integer, NULL, true, 'e');
INSERT INTO b VALUES (900001, (-1)::integer, (-1)::integer, false);
INSERT INTO c VALUES (900001, (-1)::integer, NULL, NULL, NULL);
INSERT INTO a VALUES (900002, (-2147483647)::integer, NULL, true, 'e');
INSERT INTO c VALUES (900002, (-2147483647)::integer, NULL, NULL, NULL);
INSERT INTO a VALUES (900003, (-2147483648)::integer, NULL, true, 'e');
INSERT INTO b VALUES (900003, (-2147483648)::integer, (-2147483648)::integer, false);
INSERT INTO c VALUES (900003, (-2147483648)::integer, NULL, NULL, NULL);
INSERT INTO c VALUES (NULL, NULL, NULL, NULL, NULL), (1, 1, 1, true, 1), (1, 1, 1, true, 1);
ALTER TABLE c ADD CONSTRAINT c_nv_nn NOT NULL nv NOT VALID;
CREATE TABLE ih (id int, x int NOT NULL NO INHERIT);
CREATE TABLE ihc (z int) INHERITS (ih);
INSERT INTO ih SELECT i, i % 4 FROM generate_series(1, 20) i;
INSERT INTO ihc SELECT i, CASE WHEN i % 3 = 0 THEN NULL ELSE i END, i FROM generate_series(15, 40) i;
CREATE TABLE p (id int NOT NULL, x int NOT NULL, y int) PARTITION BY RANGE (id);
CREATE TABLE p1 PARTITION OF p FOR VALUES FROM (MINVALUE) TO (30);
CREATE TABLE p2 PARTITION OF p FOR VALUES FROM (30) TO (MAXVALUE);
INSERT INTO p SELECT i, i % 5, NULLIF(i % 4, 0) FROM generate_series(1, 60) i;
CREATE TABLE pv (id int NOT NULL, x int NOT NULL, v int GENERATED ALWAYS AS (nullif(x, 1)) VIRTUAL NOT NULL) PARTITION BY RANGE (id);
CREATE TABLE pv1 PARTITION OF pv (v WITH OPTIONS GENERATED ALWAYS AS (x + 0) VIRTUAL) FOR VALUES FROM (MINVALUE) TO (100);
CREATE TABLE pv2 PARTITION OF pv FOR VALUES FROM (100) TO (MAXVALUE);
INSERT INTO pv SELECT i, i % 3 FROM generate_series(1, 30) i;
INSERT INTO pv SELECT i, 2 + i % 3 FROM generate_series(100, 130) i;
ANALYZE pv;
ANALYZE a;
ANALYZE b;
ANALYZE c;
ANALYZE ih;
ANALYZE p;
SELECT COUNT(*) FROM c LEFT JOIN b USING (x) WHERE ROW(b.x, x) IS NOT NULL;
SELECT SUM(CASE WHEN NOT ROW(b.x, x) IS NULL THEN 1 ELSE 0 END) FROM c LEFT JOIN b USING (x);
```
Before reporting: search the pgsql-bugs archive and `git log --grep` on master; reduce by hand; confirm on REL_19_STABLE/master.

## candidate_new - clauses - hunt_pg3_clauses_r2

* kind: norec_diff in config `norec`; signature: `norec_diff@norec: select sum ( case when not row ( i ) is null then N else N end ) from i left join i on i = i`
* detail: norec p=ROW(ih.x, a.y) IS NOT NULL: count 29 vs sum(case) 60
```sql
CREATE TABLE a (id int PRIMARY KEY, x int NOT NULL, y int, b bool NOT NULL, t text NOT NULL);
CREATE TABLE b (id int PRIMARY KEY, x int NOT NULL, y int, b bool NOT NULL);
CREATE TABLE c (id int, x int, y int, b bool, nv int);
INSERT INTO a SELECT i, i % 7, CASE WHEN i % 5 = 0 THEN NULL ELSE i % 11 END, i % 2 = 0, 'v' || (i % 13) FROM generate_series(1, 60) i;
INSERT INTO c SELECT i % 37, CASE WHEN i % 4 = 0 THEN NULL ELSE i % 8 END, CASE WHEN i % 6 = 0 THEN NULL ELSE i % 10 END, CASE WHEN i % 7 = 0 THEN NULL ELSE i % 2 = 0 END, CASE WHEN i % 9 = 0 THEN NULL ELSE i END FROM generate_series(1, 1500) i;
INSERT INTO a VALUES (900001, 2147483646::integer, NULL, true, 'e');
INSERT INTO b VALUES (900001, 2147483646::integer, 2147483646::integer, false);
INSERT INTO c VALUES (900001, 2147483646::integer, NULL, NULL, NULL);
INSERT INTO a VALUES (900002, 2147483647::integer, NULL, true, 'e');
INSERT INTO b VALUES (900002, 2147483647::integer, 2147483647::integer, false);
INSERT INTO c VALUES (900002, 2147483647::integer, NULL, NULL, NULL);
INSERT INTO a VALUES (900003, 0::integer, NULL, true, 'e');
INSERT INTO c VALUES (900003, 0::integer, NULL, NULL, NULL);
INSERT INTO c VALUES (NULL, NULL, NULL, NULL, NULL), (1, 1, 1, true, 1), (1, 1, 1, true, 1);
CREATE TABLE ih (id int, x int NOT NULL NO INHERIT);
CREATE TABLE ihc (z int) INHERITS (ih);
INSERT INTO ih SELECT i, i % 4 FROM generate_series(1, 20) i;
INSERT INTO ihc SELECT i, CASE WHEN i % 3 = 0 THEN NULL ELSE i END, i FROM generate_series(15, 40) i;
CREATE TABLE p (id int NOT NULL, x int NOT NULL, y int) PARTITION BY RANGE (id);
CREATE TABLE p1 PARTITION OF p FOR VALUES FROM (MINVALUE) TO (30);
CREATE TABLE p2 PARTITION OF p FOR VALUES FROM (30) TO (MAXVALUE);
INSERT INTO p SELECT i, i % 5, NULLIF(i % 4, 0) FROM generate_series(1, 60) i;
CREATE INDEX ON c (x);
ANALYZE a;
ANALYZE b;
ANALYZE c;
ANALYZE ih;
ANALYZE p;
SELECT COUNT(*) FROM a LEFT JOIN ih ON ih.id = a.id WHERE ROW(ih.x, a.y) IS NOT NULL;
SELECT SUM(CASE WHEN NOT ROW(ih.x, a.y) IS NULL THEN 1 ELSE 0 END) FROM a LEFT JOIN ih ON ih.id = a.id;
```
Before reporting: search the pgsql-bugs archive and `git log --grep` on master; reduce by hand; confirm on REL_19_STABLE/master.

## candidate_new - clauses - hunt_pg3_clauses_r2

* kind: norec_diff in config `norec`; signature: `norec_diff@norec: select sum ( case when not row ( i ) is null then N else N end ) from ( i join i using ( i ) as i right join i on i = i`
* detail: norec p=ROW(j.x, c.x) IS NOT NULL: count 858 vs sum(case) 1757
```sql
CREATE TABLE a (id int PRIMARY KEY, x int NOT NULL, y int, b bool NOT NULL, t text NOT NULL);
CREATE TABLE b (id int PRIMARY KEY, x int NOT NULL, y int, b bool NOT NULL);
CREATE TABLE c (id int, x int, y int, b bool, nv int);
INSERT INTO a SELECT i, i % 7, CASE WHEN i % 5 = 0 THEN NULL ELSE i % 11 END, i % 2 = 0, 'v' || (i % 13) FROM generate_series(1, 3000) i;
INSERT INTO c SELECT i % 37, CASE WHEN i % 4 = 0 THEN NULL ELSE i % 8 END, CASE WHEN i % 6 = 0 THEN NULL ELSE i % 10 END, CASE WHEN i % 7 = 0 THEN NULL ELSE i % 2 = 0 END, CASE WHEN i % 9 = 0 THEN NULL ELSE i END FROM generate_series(1, 50) i;
INSERT INTO a VALUES (900001, 1::integer, NULL, true, 'e');
INSERT INTO c VALUES (900001, 1::integer, NULL, NULL, NULL);
INSERT INTO a VALUES (900002, 0::integer, NULL, true, 'e');
INSERT INTO b VALUES (900002, 0::integer, 0::integer, false);
INSERT INTO c VALUES (900002, 0::integer, NULL, NULL, NULL);
INSERT INTO a VALUES (900003, (-2147483647)::integer, NULL, true, 'e');
INSERT INTO b VALUES (900003, (-2147483647)::integer, (-2147483647)::integer, false);
INSERT INTO c VALUES (900003, (-2147483647)::integer, NULL, NULL, NULL);
INSERT INTO c VALUES (NULL, NULL, NULL, NULL, NULL), (1, 1, 1, true, 1), (1, 1, 1, true, 1);
CREATE TABLE ih (id int, x int NOT NULL NO INHERIT);
CREATE TABLE ihc (z int) INHERITS (ih);
INSERT INTO ih SELECT i, i % 4 FROM generate_series(1, 20) i;
INSERT INTO ihc SELECT i, CASE WHEN i % 3 = 0 THEN NULL ELSE i END, i FROM generate_series(15, 40) i;
CREATE TABLE p (id int NOT NULL, x int NOT NULL, y int) PARTITION BY RANGE (id);
CREATE TABLE p1 PARTITION OF p FOR VALUES FROM (MINVALUE) TO (30);
CREATE TABLE p2 PARTITION OF p FOR VALUES FROM (30) TO (MAXVALUE);
INSERT INTO p SELECT i, i % 5, NULLIF(i % 4, 0) FROM generate_series(1, 60) i;
ANALYZE a;
ANALYZE b;
ANALYZE c;
ANALYZE ih;
ANALYZE p;
SELECT COUNT(*) FROM (b JOIN a USING (x)) AS j RIGHT JOIN c ON j.x = c.y WHERE ROW(j.x, c.x) IS NOT NULL;
SELECT SUM(CASE WHEN NOT ROW(j.x, c.x) IS NULL THEN 1 ELSE 0 END) FROM (b JOIN a USING (x)) AS j RIGHT JOIN c ON j.x = c.y;
```
Before reporting: search the pgsql-bugs archive and `git log --grep` on master; reduce by hand; confirm on REL_19_STABLE/master.

## candidate_new - clauses - hunt_pg3_clauses_r2

* kind: norec_diff in config `norec`; signature: `norec_diff@norec: select sum ( case when not ( i ) is null then N else N end ) from i left join i on i = i`
* detail: norec p=(ih.x, a.b) IS NOT NULL: count 4 vs sum(case) 7
```sql
CREATE TABLE a (id int PRIMARY KEY, x int NOT NULL, y int, b bool NOT NULL, t text NOT NULL);
CREATE TABLE b (id int PRIMARY KEY, x int NOT NULL, y int, b bool NOT NULL);
CREATE TABLE c (id int, x int, y int, b bool, nv int);
INSERT INTO a SELECT i, i % 7, CASE WHEN i % 5 = 0 THEN NULL ELSE i % 11 END, i % 2 = 0, 'v' || (i % 13) FROM generate_series(1, 4) i;
INSERT INTO b SELECT i * 2, i % 9, CASE WHEN i % 3 = 0 THEN NULL ELSE i % 5 END, i % 3 = 1 FROM generate_series(1, 2000) i;
INSERT INTO c SELECT i % 37, CASE WHEN i % 4 = 0 THEN NULL ELSE i % 8 END, CASE WHEN i % 6 = 0 THEN NULL ELSE i % 10 END, CASE WHEN i % 7 = 0 THEN NULL ELSE i % 2 = 0 END, CASE WHEN i % 9 = 0 THEN NULL ELSE i END FROM generate_series(1, 1500) i;
INSERT INTO a VALUES (900001, 1::integer, NULL, true, 'e');
INSERT INTO b VALUES (900001, 1::integer, 1::integer, false);
INSERT INTO c VALUES (900001, 1::integer, NULL, NULL, NULL);
INSERT INTO a VALUES (900002, 0::integer, NULL, true, 'e');
INSERT INTO c VALUES (900002, 0::integer, NULL, NULL, NULL);
INSERT INTO a VALUES (900003, (-2147483648)::integer, NULL, true, 'e');
INSERT INTO b VALUES (900003, (-2147483648)::integer, (-2147483648)::integer, false);
INSERT INTO c VALUES (900003, (-2147483648)::integer, NULL, NULL, NULL);
INSERT INTO c VALUES (NULL, NULL, NULL, NULL, NULL), (1, 1, 1, true, 1), (1, 1, 1, true, 1);
CREATE TABLE ih (id int, x int NOT NULL NO INHERIT);
CREATE TABLE ihc (z int) INHERITS (ih);
INSERT INTO ih SELECT i, i % 4 FROM generate_series(1, 20) i;
INSERT INTO ihc SELECT i, CASE WHEN i % 3 = 0 THEN NULL ELSE i END, i FROM generate_series(15, 40) i;
CREATE TABLE p (id int NOT NULL, x int NOT NULL, y int) PARTITION BY RANGE (id);
CREATE TABLE p1 PARTITION OF p FOR VALUES FROM (MINVALUE) TO (30);
CREATE TABLE p2 PARTITION OF p FOR VALUES FROM (30) TO (MAXVALUE);
INSERT INTO p SELECT i, i % 5, NULLIF(i % 4, 0) FROM generate_series(1, 60) i;
CREATE TABLE pv (id int NOT NULL, x int NOT NULL, v int GENERATED ALWAYS AS (nullif(x, 1)) VIRTUAL NOT NULL) PARTITION BY RANGE (id);
CREATE TABLE pv1 PARTITION OF pv (v WITH OPTIONS GENERATED ALWAYS AS (x + 0) VIRTUAL) FOR VALUES FROM (MINVALUE) TO (100);
CREATE TABLE pv2 PARTITION OF pv FOR VALUES FROM (100) TO (MAXVALUE);
INSERT INTO pv SELECT i, i % 3 FROM generate_series(1, 30) i;
INSERT INTO pv SELECT i, 2 + i % 3 FROM generate_series(100, 130) i;
ANALYZE pv;
ANALYZE a;
ANALYZE b;
ANALYZE c;
ANALYZE ih;
ANALYZE p;
SELECT COUNT(*) FROM a LEFT JOIN ih ON ih.id = a.id WHERE (ih.x, a.b) IS NOT NULL;
SELECT SUM(CASE WHEN NOT (ih.x, a.b) IS NULL THEN 1 ELSE 0 END) FROM a LEFT JOIN ih ON ih.id = a.id;
```
Before reporting: search the pgsql-bugs archive and `git log --grep` on master; reduce by hand; confirm on REL_19_STABLE/master.

## candidate_new - clauses - hunt_pg3_clauses_r3

* kind: norec_diff in config `norec`; signature: `norec_diff@norec: select sum ( case when not row ( i , N ) is null then N else N end ) from i join i on i = i`
* detail: norec p=ROW(b.bn, 1) IS NOT NULL: count 158 vs sum(case) 188
```sql
CREATE TABLE a (aid int PRIMARY KEY, k int NOT NULL, ann int NOT NULL, an int, ab boolean, anb boolean NOT NULL, anum numeric, atx text NOT NULL, avc varchar(5));
INSERT INTO a SELECT g, g % 37, g % 11 - 5, CASE WHEN g % 7 = 0 THEN NULL ELSE g % 13 END, CASE g % 3 WHEN 0 THEN true WHEN 1 THEN false END, g % 2 = 0, CASE WHEN g % 5 = 0 THEN NULL ELSE (g % 9)::numeric / 4 END, 't' || (g % 17), CASE WHEN g % 4 = 0 THEN NULL ELSE 'v' || (g % 6) END FROM generate_series(1, 50) g;
INSERT INTO a VALUES (51, 0, 2147483647, 22, NULL, true, 1.00, '', NULL), (52, 36, -2147483648, NULL, true, false, -0.0, 'zz', 'v0');
CREATE TABLE b (bid int, k int NOT NULL, bnn int NOT NULL, bn int, bb boolean, bnb boolean NOT NULL, bnum numeric NOT NULL, btx text, bbig bigint NOT NULL);
INSERT INTO b SELECT g % 90, g % 37, g % 23 - 4, CASE WHEN g % 6 = 0 THEN NULL ELSE g % 19 - 9 END, CASE WHEN g % 10 = 0 THEN NULL ELSE g % 4 = 1 END, g % 3 = 0, CASE WHEN g % 2 = 0 THEN (g % 7)::numeric ELSE (g % 7)::numeric(10,2) END, CASE WHEN g % 5 = 0 THEN NULL ELSE 't' || (g % 17) END, g % 23 FROM generate_series(1, 300) g;
INSERT INTO b VALUES (NULL, 1, 0, NULL, NULL, true, 0, NULL, 0), (1, 1, 2147483647, 2147483647, true, false, 1.000, '', 9223372036854775807), (2, 2, -2147483648, NULL, NULL, false, -0.0, 't1', -9223372036854775808);
CREATE INDEX b_bid ON b (bid);
CREATE INDEX b_bnn ON b (bnn);
CREATE TABLE c (cid int PRIMARY KEY, k int, cnn int NOT NULL, cn int);
INSERT INTO c SELECT g * 3, g % 37, g % 7, CASE WHEN g % 2 = 0 THEN NULL ELSE g END FROM generate_series(1, 40) g;
INSERT INTO c VALUES (0, NULL, -1, NULL);
CREATE INDEX c_k ON c (k);
CREATE FUNCTION srf_b(int) RETURNS TABLE (x int, y int, z boolean) LANGUAGE sql STABLE AS $$ SELECT b.bnn, b.bn, b.bn IS NULL FROM b WHERE b.bid = $1 $$;
CREATE FUNCTION srf_c(int) RETURNS SETOF int LANGUAGE sql STABLE BEGIN ATOMIC SELECT c.cnn FROM c WHERE c.cid >= $1; END;
CREATE FUNCTION srf_k(int, int DEFAULT 0) RETURNS TABLE (x int, y int) LANGUAGE sql STABLE AS $$ SELECT c.cnn + $2, c.cn FROM c WHERE c.k = $1 $$;
CREATE FUNCTION nz(int) RETURNS int LANGUAGE sql IMMUTABLE AS $$ SELECT coalesce($1, 0) $$;
CREATE FUNCTION isn(int) RETURNS boolean LANGUAGE sql IMMUTABLE AS $$ SELECT $1 IS NULL $$;
CREATE TABLE ip (k int, x int NOT NULL NO INHERIT, y int);
CREATE TABLE ic (z int) INHERITS (ip);
INSERT INTO ip SELECT g % 37, g % 5, g FROM generate_series(1, 50) g;
INSERT INTO ic SELECT g % 37, CASE WHEN g % 3 = 0 THEN NULL ELSE g % 5 END, g, g FROM generate_series(1, 60) g;
ANALYZE a;
ANALYZE b;
ANALYZE c;
ANALYZE ip;
ANALYZE ic;
SELECT COUNT(*) FROM a JOIN b ON a.aid = b.bid WHERE ROW(b.bn, 1) IS NOT NULL;
SELECT SUM(CASE WHEN NOT ROW(b.bn, 1) IS NULL THEN 1 ELSE 0 END) FROM a JOIN b ON a.aid = b.bid;
```
Before reporting: search the pgsql-bugs archive and `git log --grep` on master; reduce by hand; confirm on REL_19_STABLE/master.

## candidate_new - clauses - hunt_pg3_clauses_r3

* kind: norec_diff in config `norec`; signature: `norec_diff@norec: select sum ( case when not row ( i , cast ( N as int ) is null then N else N end ) from i left join i on i = i`
* detail: norec p=ROW(b.bn, CAST(CAST(2147483647 AS INT) AS INT)) IS NOT NULL: count 2026 vs sum(case) 2432
```sql
CREATE TABLE a (aid int PRIMARY KEY, k int NOT NULL, ann int NOT NULL, an int, ab boolean, anb boolean NOT NULL, anum numeric, atx text NOT NULL, avc varchar(5));
INSERT INTO a SELECT g, g % 37, g % 11 - 5, CASE WHEN g % 7 = 0 THEN NULL ELSE g % 13 END, CASE g % 3 WHEN 0 THEN true WHEN 1 THEN false END, g % 2 = 0, CASE WHEN g % 5 = 0 THEN NULL ELSE (g % 9)::numeric / 4 END, 't' || (g % 17), CASE WHEN g % 4 = 0 THEN NULL ELSE 'v' || (g % 6) END FROM generate_series(1, 150) g;
INSERT INTO a VALUES (151, 0, 2147483647, CAST((-1)::integer AS integer), NULL, true, 1.00, '', NULL), (152, 36, -2147483648, NULL, true, false, -0.0, 'zz', 'v0');
CREATE TABLE b (bid int, k int NOT NULL, bnn int NOT NULL, bn int, bb boolean, bnb boolean NOT NULL, bnum numeric NOT NULL, btx text, bbig bigint NOT NULL);
INSERT INTO b SELECT g % 190, g % 37, g % 23 - 4, CASE WHEN g % 6 = 0 THEN NULL ELSE g % 19 - 9 END, CASE WHEN g % 10 = 0 THEN NULL ELSE g % 4 = 1 END, g % 3 = 0, CASE WHEN g % 2 = 0 THEN (g % 7)::numeric ELSE (g % 7)::numeric(10,2) END, CASE WHEN g % 5 = 0 THEN NULL ELSE 't' || (g % 17) END, g % 23 FROM generate_series(1, 3000) g;
INSERT INTO b VALUES (NULL, 1, 0, NULL, NULL, true, 0, NULL, 0), (1, 1, 2147483647, 2147483647, true, false, 1.000, '', 9223372036854775807), (2, 2, -2147483648, NULL, NULL, false, -0.0, 't1', -9223372036854775808);
CREATE INDEX b_bid ON b (bid);
CREATE INDEX b_bnn ON b (bnn);
CREATE TABLE c (cid int PRIMARY KEY, k int, cnn int NOT NULL, cn int);
INSERT INTO c SELECT g * 3, g % 37, g % 7, CASE WHEN g % 2 = 0 THEN NULL ELSE g END FROM generate_series(1, 40) g;
INSERT INTO c VALUES (0, NULL, -1, NULL);
CREATE INDEX c_k ON c (k);
CREATE FUNCTION srf_b(int) RETURNS TABLE (x int, y int, z boolean) LANGUAGE sql STABLE AS $$ SELECT b.bnn, b.bn, b.bn IS NULL FROM b WHERE b.bid = $1 $$;
CREATE FUNCTION srf_c(int) RETURNS SETOF int LANGUAGE sql STABLE BEGIN ATOMIC SELECT c.cnn FROM c WHERE c.cid >= $1; END;
CREATE FUNCTION srf_k(int, int DEFAULT 0) RETURNS TABLE (x int, y int) LANGUAGE sql STABLE AS $$ SELECT c.cnn + $2, c.cn FROM c WHERE c.k = $1 $$;
CREATE FUNCTION nz(int) RETURNS int LANGUAGE sql IMMUTABLE AS $$ SELECT coalesce($1, 0) $$;
CREATE FUNCTION isn(int) RETURNS boolean LANGUAGE sql IMMUTABLE AS $$ SELECT $1 IS NULL $$;
CREATE TABLE nv (k int, x int);
INSERT INTO nv SELECT g % 37, CASE WHEN g % 4 = 0 THEN NULL ELSE g % 6 END FROM generate_series(1, 80) g;
ALTER TABLE nv ADD CONSTRAINT nv_x_nn NOT NULL x NOT VALID;
ANALYZE a;
ANALYZE b;
ANALYZE c;
ANALYZE nv;
SELECT COUNT(*) FROM a LEFT JOIN b ON a.aid = b.bid WHERE ROW(b.bn, CAST(CAST(2147483647 AS INT) AS INT)) IS NOT NULL;
SELECT SUM(CASE WHEN NOT ROW(b.bn, CAST(CAST(2147483647 AS INT) AS INT)) IS NULL THEN 1 ELSE 0 END) FROM a LEFT JOIN b ON a.aid = b.bid;
```
Before reporting: search the pgsql-bugs archive and `git log --grep` on master; reduce by hand; confirm on REL_19_STABLE/master.

## candidate_new - clauses - hunt_pg3_clauses_r3

* kind: norec_diff in config `norec`; signature: `norec_diff@norec: select sum ( case when ( not row ( i ) is null and not least ( i , N ) is null ) and ( not ( i > - N ) is true or not i in ( N , N ) then N else N end ) from i `
* detail: norec p=((ROW(a.an, a.ann) IS NOT NULL AND LEAST(f.v, 2) IS NOT NULL) AND (NOT (f.v > -4) IS TRUE OR NOT f.v IN (3, 2))): count 971 vs sum(case) 1124
```sql
CREATE TABLE a (aid int PRIMARY KEY, k int NOT NULL, ann int NOT NULL, an int, ab boolean, anb boolean NOT NULL, anum numeric, atx text NOT NULL, avc varchar(5));
INSERT INTO a SELECT g, g % 37, g % 11 - 5, CASE WHEN g % 7 = 0 THEN NULL ELSE g % 13 END, CASE g % 3 WHEN 0 THEN true WHEN 1 THEN false END, g % 2 = 0, CASE WHEN g % 5 = 0 THEN NULL ELSE (g % 9)::numeric / 4 END, 't' || (g % 17), CASE WHEN g % 4 = 0 THEN NULL ELSE 'v' || (g % 6) END FROM generate_series(1, 150) g;
INSERT INTO a VALUES (151, 0, 2147483647, 7, NULL, true, 1.00, '', NULL), (152, 36, -2147483648, NULL, true, false, -0.0, 'zz', 'v0');
CREATE TABLE b (bid int, k int NOT NULL, bnn int NOT NULL, bn int, bb boolean, bnb boolean NOT NULL, bnum numeric NOT NULL, btx text, bbig bigint NOT NULL);
INSERT INTO b SELECT g % 190, g % 37, g % 23 - 4, CASE WHEN g % 6 = 0 THEN NULL ELSE g % 19 - 9 END, CASE WHEN g % 10 = 0 THEN NULL ELSE g % 4 = 1 END, g % 3 = 0, CASE WHEN g % 2 = 0 THEN (g % 7)::numeric ELSE (g % 7)::numeric(10,2) END, CASE WHEN g % 5 = 0 THEN NULL ELSE 't' || (g % 17) END, g % 23 FROM generate_series(1, 1500) g;
INSERT INTO b VALUES (NULL, 1, 0, NULL, NULL, true, 0, NULL, 0), (1, 1, 2147483647, 2147483647, true, false, 1.000, '', 9223372036854775807), (2, 2, -2147483648, NULL, NULL, false, -0.0, 't1', -9223372036854775808);
CREATE INDEX b_bid ON b (bid);
CREATE INDEX b_bnn ON b (bnn);
CREATE TABLE c (cid int PRIMARY KEY, k int, cnn int NOT NULL, cn int);
INSERT INTO c SELECT g * 3, g % 37, g % 7, CASE WHEN g % 2 = 0 THEN NULL ELSE g END FROM generate_series(1, 40) g;
INSERT INTO c VALUES (0, NULL, -1, NULL);
CREATE INDEX c_k ON c (k);
CREATE FUNCTION srf_b(int) RETURNS TABLE (x int, y int, z boolean) LANGUAGE sql STABLE AS $$ SELECT b.bnn, b.bn, b.bn IS NULL FROM b WHERE b.bid = $1 $$;
CREATE FUNCTION srf_c(int) RETURNS SETOF int LANGUAGE sql STABLE BEGIN ATOMIC SELECT c.cnn FROM c WHERE c.cid >= $1; END;
CREATE FUNCTION srf_k(int, int DEFAULT 0) RETURNS TABLE (x int, y int) LANGUAGE sql STABLE AS $$ SELECT c.cnn + $2, c.cn FROM c WHERE c.k = $1 $$;
CREATE FUNCTION nz(int) RETURNS int LANGUAGE sql IMMUTABLE AS $$ SELECT coalesce($1, 0) $$;
CREATE FUNCTION isn(int) RETURNS boolean LANGUAGE sql IMMUTABLE AS $$ SELECT $1 IS NULL $$;
ANALYZE a;
ANALYZE b;
ANALYZE c;
SELECT COUNT(*) FROM a LEFT JOIN LATERAL SRF_C(a.aid) AS f(v) ON f.v > 2 WHERE ((ROW(a.an, a.ann) IS NOT NULL AND LEAST(f.v, 2) IS NOT NULL) AND (NOT (f.v > -4) IS TRUE OR NOT f.v IN (3, 2)));
SELECT SUM(CASE WHEN ((NOT ROW(a.an, a.ann) IS NULL AND NOT LEAST(f.v, 2) IS NULL) AND (NOT (f.v > -4) IS TRUE OR NOT f.v IN (3, 2))) THEN 1 ELSE 0 END) FROM a LEFT JOIN LATERAL SRF_C(a.aid) AS f(v) ON f.v > 2;
```
Before reporting: search the pgsql-bugs archive and `git log --grep` on master; reduce by hand; confirm on REL_19_STABLE/master.

## candidate_new - clauses - hunt_pg3_clauses_r3

* kind: norec_diff in config `norec`; signature: `norec_diff@norec: select sum ( case when ( not array [ i ] is null and not row ( i ) is null ) or not i in ( select i from i as i where i is distinct from N ) then N else N end )`
* detail: norec p=((ARRAY[a.an] IS NOT NULL AND ROW(a.an, b.bnn) IS NOT NULL) OR NOT a.ann IN (SELECT b8.bn FROM b AS b8 WHERE b8.bn IS DI: count 2248 vs sum(case) 2622
```sql
CREATE TABLE a (aid int PRIMARY KEY, k int NOT NULL, ann int NOT NULL, an int, ab boolean, anb boolean NOT NULL, anum numeric, atx text NOT NULL, avc varchar(5));
INSERT INTO a SELECT g, g % 37, g % 11 - 5, CASE WHEN g % 7 = 0 THEN NULL ELSE g % 13 END, CASE g % 3 WHEN 0 THEN true WHEN 1 THEN false END, g % 2 = 0, CASE WHEN g % 5 = 0 THEN NULL ELSE (g % 9)::numeric / 4 END, 't' || (g % 17), CASE WHEN g % 4 = 0 THEN NULL ELSE 'v' || (g % 6) END FROM generate_series(1, 250) g;
INSERT INTO a VALUES (251, 0, 2147483647, 12, NULL, true, 1.00, '', NULL), (252, 36, -2147483648, NULL, true, false, -0.0, 'zz', 'v0');
CREATE TABLE b (bid int, k int NOT NULL, bnn int NOT NULL, bn int, bb boolean, bnb boolean NOT NULL, bnum numeric NOT NULL, btx text, bbig bigint NOT NULL);
INSERT INTO b SELECT g % 290, g % 37, g % 23 - 4, CASE WHEN g % 6 = 0 THEN NULL ELSE g % 19 - 9 END, CASE WHEN g % 10 = 0 THEN NULL ELSE g % 4 = 1 END, g % 3 = 0, CASE WHEN g % 2 = 0 THEN (g % 7)::numeric ELSE (g % 7)::numeric(10,2) END, CASE WHEN g % 5 = 0 THEN NULL ELSE 't' || (g % 17) END, g % 23 FROM generate_series(1, 3000) g;
INSERT INTO b VALUES (NULL, 1, 0, NULL, NULL, true, 0, NULL, 0), (1, 1, 2147483647, 2147483647, true, false, 1.000, '', 9223372036854775807), (2, 2, -2147483648, NULL, NULL, false, -0.0, 't1', -9223372036854775808);
CREATE INDEX b_bid ON b (bid);
CREATE INDEX b_bnn ON b (bnn);
CREATE TABLE c (cid int PRIMARY KEY, k int, cnn int NOT NULL, cn int);
INSERT INTO c SELECT g * 3, g % 37, g % 7, CASE WHEN g % 2 = 0 THEN NULL ELSE g END FROM generate_series(1, 40) g;
INSERT INTO c VALUES (0, NULL, -1, NULL);
CREATE INDEX c_k ON c (k);
CREATE FUNCTION srf_b(int) RETURNS TABLE (x int, y int, z boolean) LANGUAGE sql STABLE AS $$ SELECT b.bnn, b.bn, b.bn IS NULL FROM b WHERE b.bid = $1 $$;
CREATE FUNCTION srf_c(int) RETURNS SETOF int LANGUAGE sql STABLE BEGIN ATOMIC SELECT c.cnn FROM c WHERE c.cid >= $1; END;
CREATE FUNCTION srf_k(int, int DEFAULT 0) RETURNS TABLE (x int, y int) LANGUAGE sql STABLE AS $$ SELECT c.cnn + $2, c.cn FROM c WHERE c.k = $1 $$;
CREATE FUNCTION nz(int) RETURNS int LANGUAGE sql IMMUTABLE AS $$ SELECT coalesce($1, 0) $$;
CREATE FUNCTION isn(int) RETURNS boolean LANGUAGE sql IMMUTABLE AS $$ SELECT $1 IS NULL $$;
ANALYZE a;
ANALYZE b;
ANALYZE c;
SELECT COUNT(*) FROM a LEFT JOIN b ON a.aid = b.bid WHERE ((ARRAY[a.an] IS NOT NULL AND ROW(a.an, b.bnn) IS NOT NULL) OR NOT a.ann IN (SELECT b8.bn FROM b AS b8 WHERE b8.bn IS DISTINCT FROM 3));
SELECT SUM(CASE WHEN ((NOT ARRAY[a.an] IS NULL AND NOT ROW(a.an, b.bnn) IS NULL) OR NOT a.ann IN (SELECT b8.bn FROM b AS b8 WHERE b8.bn IS DISTINCT FROM 3)) THEN 1 ELSE 0 END) FROM a LEFT JOIN b ON a.aid = b.bid;
```
Before reporting: search the pgsql-bugs archive and `git log --grep` on master; reduce by hand; confirm on REL_19_STABLE/master.

## candidate_new - clauses - hunt_pg3_clauses_r3

* kind: norec_diff in config `norec`; signature: `norec_diff@norec: select sum ( case when ( s . i is not distinct from null and not row ( i , cast ( - N ) as int ) is null ) or ( not s . i is null or coalesce ( i ) is null ) th`
* detail: norec p=((s.y IS NOT DISTINCT FROM NULL AND ROW(a.an, CAST(CAST((-2147483647) AS INT) AS INT)) IS NOT NULL) OR (s.w IS NOT NULL : count 243 vs sum(case) 254
```sql
CREATE TABLE a (aid int PRIMARY KEY, k int NOT NULL, ann int NOT NULL, an int, ab boolean, anb boolean NOT NULL, anum numeric, atx text NOT NULL, avc varchar(5));
INSERT INTO a SELECT g, g % 37, g % 11 - 5, CASE WHEN g % 7 = 0 THEN NULL ELSE g % 13 END, CASE g % 3 WHEN 0 THEN true WHEN 1 THEN false END, g % 2 = 0, CASE WHEN g % 5 = 0 THEN NULL ELSE (g % 9)::numeric / 4 END, 't' || (g % 17), CASE WHEN g % 4 = 0 THEN NULL ELSE 'v' || (g % 6) END FROM generate_series(1, 250) g;
INSERT INTO a VALUES (251, 0, 2147483647, 7, NULL, true, 1.00, '', NULL), (252, 36, -2147483648, NULL, true, false, -0.0, 'zz', 'v0');
CREATE TABLE b (bid int, k int NOT NULL, bnn int NOT NULL, bn int, bb boolean, bnb boolean NOT NULL, bnum numeric NOT NULL, btx text, bbig bigint NOT NULL);
INSERT INTO b SELECT g % 290, g % 37, g % 23 - 4, CASE WHEN g % 6 = 0 THEN NULL ELSE g % 19 - 9 END, CASE WHEN g % 10 = 0 THEN NULL ELSE g % 4 = 1 END, g % 3 = 0, CASE WHEN g % 2 = 0 THEN (g % 7)::numeric ELSE (g % 7)::numeric(10,2) END, CASE WHEN g % 5 = 0 THEN NULL ELSE 't' || (g % 17) END, g % 23 FROM generate_series(1, 300) g;
INSERT INTO b VALUES (NULL, 1, 0, NULL, NULL, true, 0, NULL, 0), (1, 1, 2147483647, 2147483647, true, false, 1.000, '', 9223372036854775807), (2, 2, -2147483648, NULL, NULL, false, -0.0, 't1', -9223372036854775808);
CREATE INDEX b_bid ON b (bid);
CREATE INDEX b_bnn ON b (bnn);
CREATE TABLE c (cid int PRIMARY KEY, k int, cnn int NOT NULL, cn int);
INSERT INTO c SELECT g * 3, g % 37, g % 7, CASE WHEN g % 2 = 0 THEN NULL ELSE g END FROM generate_series(1, 40) g;
INSERT INTO c VALUES (0, NULL, -1, NULL);
CREATE INDEX c_k ON c (k);
CREATE FUNCTION srf_b(int) RETURNS TABLE (x int, y int, z boolean) LANGUAGE sql STABLE AS $$ SELECT b.bnn, b.bn, b.bn IS NULL FROM b WHERE b.bid = $1 $$;
CREATE FUNCTION srf_c(int) RETURNS SETOF int LANGUAGE sql STABLE BEGIN ATOMIC SELECT c.cnn FROM c WHERE c.cid >= $1; END;
CREATE FUNCTION srf_k(int, int DEFAULT 0) RETURNS TABLE (x int, y int) LANGUAGE sql STABLE AS $$ SELECT c.cnn + $2, c.cn FROM c WHERE c.k = $1 $$;
CREATE FUNCTION nz(int) RETURNS int LANGUAGE sql IMMUTABLE AS $$ SELECT coalesce($1, 0) $$;
CREATE FUNCTION isn(int) RETURNS boolean LANGUAGE sql IMMUTABLE AS $$ SELECT $1 IS NULL $$;
ANALYZE a;
ANALYZE b;
ANALYZE c;
SELECT COUNT(*) FROM a LEFT JOIN (SELECT b.bid, b.bnn AS x, COALESCE(b.bn, 0) AS y, b.bn IS NULL AS w FROM b WHERE b.bnn > 3) AS s ON s.bid = a.aid WHERE ((s.y IS NOT DISTINCT FROM NULL AND ROW(a.an, CAST(CAST((-2147483647) AS INT) AS INT)) IS NOT NULL) OR (s.w IS NOT NULL OR COALESCE(a.an, a.ann) IS NULL));
SELECT SUM(CASE WHEN ((s.y IS NOT DISTINCT FROM NULL AND NOT ROW(a.an, CAST(CAST((-2147483647) AS INT) AS INT)) IS NULL) OR (NOT s.w IS NULL OR COALESCE(a.an, a.ann) IS NULL)) THEN 1 ELSE 0 END) FROM a LEFT JOIN (SELECT b.bid, b.bnn AS x, COALESCE(b.bn, 0) AS y, b.bn IS NULL AS w FROM b WHERE b.bnn > 3) AS s ON s.bid = a.aid;
```
Before reporting: search the pgsql-bugs archive and `git log --grep` on master; reduce by hand; confirm on REL_19_STABLE/master.

## candidate_new - clauses - hunt_pg3_clauses_r3

* kind: norec_diff in config `norec`; signature: `norec_diff@norec: select sum ( case when ( not row ( i , cast ( - N ) as int ) is null and not least ( i , N ) is null ) and i is null ) then N else N end ) from i left join i on`
* detail: norec p=((ROW(b.bn, CAST(CAST((-1) AS INT) AS INT)) IS NOT NULL AND LEAST(a.an, 2) IS NOT NULL) AND a.an IS NULL): count 312 vs sum(case) 374
```sql
CREATE TABLE a (aid int PRIMARY KEY, k int NOT NULL, ann int NOT NULL, an int, ab boolean, anb boolean NOT NULL, anum numeric, atx text NOT NULL, avc varchar(5));
INSERT INTO a SELECT g, g % 37, g % 11 - 5, CASE WHEN g % 7 = 0 THEN NULL ELSE g % 13 END, CASE g % 3 WHEN 0 THEN true WHEN 1 THEN false END, g % 2 = 0, CASE WHEN g % 5 = 0 THEN NULL ELSE (g % 9)::numeric / 4 END, 't' || (g % 17), CASE WHEN g % 4 = 0 THEN NULL ELSE 'v' || (g % 6) END FROM generate_series(1, 250) g;
INSERT INTO a VALUES (251, 0, 2147483647, CAST((-2147483648)::integer AS integer), NULL, true, 1.00, '', NULL), (252, 36, -2147483648, NULL, true, false, -0.0, 'zz', 'v0');
CREATE TABLE b (bid int, k int NOT NULL, bnn int NOT NULL, bn int, bb boolean, bnb boolean NOT NULL, bnum numeric NOT NULL, btx text, bbig bigint NOT NULL);
INSERT INTO b SELECT g % 290, g % 37, g % 23 - 4, CASE WHEN g % 6 = 0 THEN NULL ELSE g % 19 - 9 END, CASE WHEN g % 10 = 0 THEN NULL ELSE g % 4 = 1 END, g % 3 = 0, CASE WHEN g % 2 = 0 THEN (g % 7)::numeric ELSE (g % 7)::numeric(10,2) END, CASE WHEN g % 5 = 0 THEN NULL ELSE 't' || (g % 17) END, g % 23 FROM generate_series(1, 3000) g;
INSERT INTO b VALUES (NULL, 1, 0, NULL, NULL, true, 0, NULL, 0), (1, 1, 2147483647, 2147483647, true, false, 1.000, '', 9223372036854775807), (2, 2, -2147483648, NULL, NULL, false, -0.0, 't1', -9223372036854775808);
CREATE INDEX b_bid ON b (bid);
CREATE INDEX b_bnn ON b (bnn);
CREATE TABLE c (cid int PRIMARY KEY, k int, cnn int NOT NULL, cn int);
CREATE INDEX c_k ON c (k);
CREATE FUNCTION srf_b(int) RETURNS TABLE (x int, y int, z boolean) LANGUAGE sql STABLE AS $$ SELECT b.bnn, b.bn, b.bn IS NULL FROM b WHERE b.bid = $1 $$;
CREATE FUNCTION srf_c(int) RETURNS SETOF int LANGUAGE sql STABLE BEGIN ATOMIC SELECT c.cnn FROM c WHERE c.cid >= $1; END;
CREATE FUNCTION srf_k(int, int DEFAULT 0) RETURNS TABLE (x int, y int) LANGUAGE sql STABLE AS $$ SELECT c.cnn + $2, c.cn FROM c WHERE c.k = $1 $$;
CREATE FUNCTION nz(int) RETURNS int LANGUAGE sql IMMUTABLE AS $$ SELECT coalesce($1, 0) $$;
CREATE FUNCTION isn(int) RETURNS boolean LANGUAGE sql IMMUTABLE AS $$ SELECT $1 IS NULL $$;
CREATE TABLE p (k int NOT NULL, v int NOT NULL, w int) PARTITION BY RANGE (k);
CREATE TABLE p1 PARTITION OF p FOR VALUES FROM (MINVALUE) TO (20);
CREATE TABLE p2 PARTITION OF p (w NOT NULL) FOR VALUES FROM (20) TO (MAXVALUE);
INSERT INTO p SELECT g % 40, g % 9, CASE WHEN g % 40 < 20 AND g % 3 = 0 THEN NULL ELSE g % 5 END FROM generate_series(1, 600) g;
ANALYZE a;
ANALYZE b;
ANALYZE c;
ANALYZE p;
SELECT COUNT(*) FROM a LEFT JOIN b ON a.aid = b.bid WHERE ((ROW(b.bn, CAST(CAST((-1) AS INT) AS INT)) IS NOT NULL AND LEAST(a.an, 2) IS NOT NULL) AND a.an IS NULL);
SELECT SUM(CASE WHEN ((NOT ROW(b.bn, CAST(CAST((-1) AS INT) AS INT)) IS NULL AND NOT LEAST(a.an, 2) IS NULL) AND a.an IS NULL) THEN 1 ELSE 0 END) FROM a LEFT JOIN b ON a.aid = b.bid;
```
Before reporting: search the pgsql-bugs archive and `git log --grep` on master; reduce by hand; confirm on REL_19_STABLE/master.

## candidate_new - clauses - hunt_pg3_clauses_r3

* kind: norec_diff in config `norec`; signature: `norec_diff@norec: select sum ( case when not row ( i ) is null then N else N end ) from i left join lateral i ( i ) as i on true`
* detail: norec p=ROW(a.ann, f.y) IS NOT NULL: count 1014 vs sum(case) 1218
```sql
CREATE TABLE a (aid int PRIMARY KEY, k int NOT NULL, ann int NOT NULL, an int, ab boolean, anb boolean NOT NULL, anum numeric, atx text NOT NULL, avc varchar(5));
INSERT INTO a SELECT g, g % 37, g % 11 - 5, CASE WHEN g % 7 = 0 THEN NULL ELSE g % 13 END, CASE g % 3 WHEN 0 THEN true WHEN 1 THEN false END, g % 2 = 0, CASE WHEN g % 5 = 0 THEN NULL ELSE (g % 9)::numeric / 4 END, 't' || (g % 17), CASE WHEN g % 4 = 0 THEN NULL ELSE 'v' || (g % 6) END FROM generate_series(1, 150) g;
INSERT INTO a VALUES (151, 0, 2147483647, 22, NULL, true, 1.00, '', NULL), (152, 36, -2147483648, NULL, true, false, -0.0, 'zz', 'v0');
CREATE TABLE b (bid int, k int NOT NULL, bnn int NOT NULL, bn int, bb boolean, bnb boolean NOT NULL, bnum numeric NOT NULL, btx text, bbig bigint NOT NULL);
INSERT INTO b SELECT g % 190, g % 37, g % 23 - 4, CASE WHEN g % 6 = 0 THEN NULL ELSE g % 19 - 9 END, CASE WHEN g % 10 = 0 THEN NULL ELSE g % 4 = 1 END, g % 3 = 0, CASE WHEN g % 2 = 0 THEN (g % 7)::numeric ELSE (g % 7)::numeric(10,2) END, CASE WHEN g % 5 = 0 THEN NULL ELSE 't' || (g % 17) END, g % 23 FROM generate_series(1, 1500) g;
INSERT INTO b VALUES (NULL, 1, 0, NULL, NULL, true, 0, NULL, 0), (1, 1, 2147483647, 2147483647, true, false, 1.000, '', 9223372036854775807), (2, 2, -2147483648, NULL, NULL, false, -0.0, 't1', -9223372036854775808);
CREATE INDEX b_bid ON b (bid);
CREATE INDEX b_bnn ON b (bnn);
CREATE TABLE c (cid int PRIMARY KEY, k int, cnn int NOT NULL, cn int);
CREATE INDEX c_k ON c (k);
CREATE FUNCTION srf_b(int) RETURNS TABLE (x int, y int, z boolean) LANGUAGE sql STABLE AS $$ SELECT b.bnn, b.bn, b.bn IS NULL FROM b WHERE b.bid = $1 $$;
CREATE FUNCTION srf_c(int) RETURNS SETOF int LANGUAGE sql STABLE BEGIN ATOMIC SELECT c.cnn FROM c WHERE c.cid >= $1; END;
CREATE FUNCTION srf_k(int, int DEFAULT 0) RETURNS TABLE (x int, y int) LANGUAGE sql STABLE AS $$ SELECT c.cnn + $2, c.cn FROM c WHERE c.k = $1 $$;
CREATE FUNCTION nz(int) RETURNS int LANGUAGE sql IMMUTABLE AS $$ SELECT coalesce($1, 0) $$;
CREATE FUNCTION isn(int) RETURNS boolean LANGUAGE sql IMMUTABLE AS $$ SELECT $1 IS NULL $$;
ANALYZE a;
ANALYZE b;
ANALYZE c;
SELECT COUNT(*) FROM a LEFT JOIN LATERAL SRF_B(a.aid) AS f ON TRUE WHERE ROW(a.ann, f.y) IS NOT NULL;
SELECT SUM(CASE WHEN NOT ROW(a.ann, f.y) IS NULL THEN 1 ELSE 0 END) FROM a LEFT JOIN LATERAL SRF_B(a.aid) AS f ON TRUE;
```
Before reporting: search the pgsql-bugs archive and `git log --grep` on master; reduce by hand; confirm on REL_19_STABLE/master.

## candidate_new - clauses - hunt_pg3_clauses_r3

* kind: norec_diff in config `norec`; signature: `norec_diff@norec: select sum ( case when not row ( i , N ) is null then N else N end ) from i left join ( select i as i , coalesce ( i , N ) as i is null as i from i where i > - `
* detail: norec p=ROW(a.an, 0) IS NOT NULL: count 715 vs sum(case) 845
```sql
CREATE TABLE a (aid int PRIMARY KEY, k int NOT NULL, ann int NOT NULL, an int, ab boolean, anb boolean NOT NULL, anum numeric, atx text NOT NULL, avc varchar(5));
INSERT INTO a SELECT g, g % 37, g % 11 - 5, CASE WHEN g % 7 = 0 THEN NULL ELSE g % 13 END, CASE g % 3 WHEN 0 THEN true WHEN 1 THEN false END, g % 2 = 0, CASE WHEN g % 5 = 0 THEN NULL ELSE (g % 9)::numeric / 4 END, 't' || (g % 17), CASE WHEN g % 4 = 0 THEN NULL ELSE 'v' || (g % 6) END FROM generate_series(1, 50) g;
INSERT INTO a VALUES (51, 0, 2147483647, 0, NULL, true, 1.00, '', NULL), (52, 36, -2147483648, NULL, true, false, -0.0, 'zz', 'v0');
CREATE TABLE b (bid int, k int NOT NULL, bnn int NOT NULL, bn int, bb boolean, bnb boolean NOT NULL, bnum numeric NOT NULL, btx text, bbig bigint NOT NULL);
INSERT INTO b SELECT g % 90, g % 37, g % 23 - 4, CASE WHEN g % 6 = 0 THEN NULL ELSE g % 19 - 9 END, CASE WHEN g % 10 = 0 THEN NULL ELSE g % 4 = 1 END, g % 3 = 0, CASE WHEN g % 2 = 0 THEN (g % 7)::numeric ELSE (g % 7)::numeric(10,2) END, CASE WHEN g % 5 = 0 THEN NULL ELSE 't' || (g % 17) END, g % 23 FROM generate_series(1, 1500) g;
INSERT INTO b VALUES (NULL, 1, 0, NULL, NULL, true, 0, NULL, 0), (1, 1, 2147483647, 2147483647, true, false, 1.000, '', 9223372036854775807), (2, 2, -2147483648, NULL, NULL, false, -0.0, 't1', -9223372036854775808);
CREATE INDEX b_bid ON b (bid);
CREATE INDEX b_bnn ON b (bnn);
CREATE TABLE c (cid int PRIMARY KEY, k int, cnn int NOT NULL, cn int);
CREATE INDEX c_k ON c (k);
CREATE FUNCTION srf_b(int) RETURNS TABLE (x int, y int, z boolean) LANGUAGE sql STABLE AS $$ SELECT b.bnn, b.bn, b.bn IS NULL FROM b WHERE b.bid = $1 $$;
CREATE FUNCTION srf_c(int) RETURNS SETOF int LANGUAGE sql STABLE BEGIN ATOMIC SELECT c.cnn FROM c WHERE c.cid >= $1; END;
CREATE FUNCTION srf_k(int, int DEFAULT 0) RETURNS TABLE (x int, y int) LANGUAGE sql STABLE AS $$ SELECT c.cnn + $2, c.cn FROM c WHERE c.k = $1 $$;
CREATE FUNCTION nz(int) RETURNS int LANGUAGE sql IMMUTABLE AS $$ SELECT coalesce($1, 0) $$;
CREATE FUNCTION isn(int) RETURNS boolean LANGUAGE sql IMMUTABLE AS $$ SELECT $1 IS NULL $$;
CREATE TABLE vg (k int, a int, g int GENERATED ALWAYS AS (a * 2) VIRTUAL NOT NULL);
INSERT INTO vg (k, a) SELECT g % 37, g % 8 - 3 FROM generate_series(1, 70) g;
ANALYZE a;
ANALYZE b;
ANALYZE c;
ANALYZE vg;
SELECT COUNT(*) FROM a LEFT JOIN (SELECT b.bid, b.bnn AS x, COALESCE(b.bn, 0) AS y, b.bn IS NULL AS w FROM b WHERE b.bnn > -4) AS s ON s.bid = a.aid WHERE ROW(a.an, 0) IS NOT NULL;
SELECT SUM(CASE WHEN NOT ROW(a.an, 0) IS NULL THEN 1 ELSE 0 END) FROM a LEFT JOIN (SELECT b.bid, b.bnn AS x, COALESCE(b.bn, 0) AS y, b.bn IS NULL AS w FROM b WHERE b.bnn > -4) AS s ON s.bid = a.aid;
```
Before reporting: search the pgsql-bugs archive and `git log --grep` on master; reduce by hand; confirm on REL_19_STABLE/master.

## candidate_new - clauses - hunt_pg3_clauses_r3

* kind: norec_diff in config `norec`; signature: `norec_diff@norec: select sum ( case when ( not ( i ) in ( select i from i as i ) or ( not row ( i ) is null or greatest ( i ) is null ) then N else N end ) from i left join i on `
* detail: norec p=(NOT (b.bnn, a.ann) IN (SELECT b8.bnn, b8.k FROM b AS b8) OR (ROW(c.cnn, c.cn) IS NOT NULL OR GREATEST(b.bnn, a.ann) IS : count 571 vs sum(case) 612
```sql
CREATE TABLE a (aid int PRIMARY KEY, k int NOT NULL, ann int NOT NULL, an int, ab boolean, anb boolean NOT NULL, anum numeric, atx text NOT NULL, avc varchar(5));
INSERT INTO a SELECT g, g % 37, g % 11 - 5, CASE WHEN g % 7 = 0 THEN NULL ELSE g % 13 END, CASE g % 3 WHEN 0 THEN true WHEN 1 THEN false END, g % 2 = 0, CASE WHEN g % 5 = 0 THEN NULL ELSE (g % 9)::numeric / 4 END, 't' || (g % 17), CASE WHEN g % 4 = 0 THEN NULL ELSE 'v' || (g % 6) END FROM generate_series(1, 150) g;
INSERT INTO a VALUES (151, 0, 2147483647, -4, NULL, true, 1.00, '', NULL), (152, 36, -2147483648, NULL, true, false, -0.0, 'zz', 'v0');
CREATE TABLE b (bid int, k int NOT NULL, bnn int NOT NULL, bn int, bb boolean, bnb boolean NOT NULL, bnum numeric NOT NULL, btx text, bbig bigint NOT NULL);
INSERT INTO b SELECT g % 190, g % 37, g % 23 - 4, CASE WHEN g % 6 = 0 THEN NULL ELSE g % 19 - 9 END, CASE WHEN g % 10 = 0 THEN NULL ELSE g % 4 = 1 END, g % 3 = 0, CASE WHEN g % 2 = 0 THEN (g % 7)::numeric ELSE (g % 7)::numeric(10,2) END, CASE WHEN g % 5 = 0 THEN NULL ELSE 't' || (g % 17) END, g % 23 FROM generate_series(1, 300) g;
INSERT INTO b VALUES (NULL, 1, 0, NULL, NULL, true, 0, NULL, 0), (1, 1, 2147483647, 2147483647, true, false, 1.000, '', 9223372036854775807), (2, 2, -2147483648, NULL, NULL, false, -0.0, 't1', -9223372036854775808);
CREATE INDEX b_bid ON b (bid);
CREATE INDEX b_bnn ON b (bnn);
CREATE TABLE c (cid int PRIMARY KEY, k int, cnn int NOT NULL, cn int);
INSERT INTO c SELECT g * 3, g % 37, g % 7, CASE WHEN g % 2 = 0 THEN NULL ELSE g END FROM generate_series(1, 40) g;
INSERT INTO c VALUES (0, NULL, -1, NULL);
CREATE INDEX c_k ON c (k);
CREATE FUNCTION srf_b(int) RETURNS TABLE (x int, y int, z boolean) LANGUAGE sql STABLE AS $$ SELECT b.bnn, b.bn, b.bn IS NULL FROM b WHERE b.bid = $1 $$;
CREATE FUNCTION srf_c(int) RETURNS SETOF int LANGUAGE sql STABLE BEGIN ATOMIC SELECT c.cnn FROM c WHERE c.cid >= $1; END;
CREATE FUNCTION srf_k(int, int DEFAULT 0) RETURNS TABLE (x int, y int) LANGUAGE sql STABLE AS $$ SELECT c.cnn + $2, c.cn FROM c WHERE c.k = $1 $$;
CREATE FUNCTION nz(int) RETURNS int LANGUAGE sql IMMUTABLE AS $$ SELECT coalesce($1, 0) $$;
CREATE FUNCTION isn(int) RETURNS boolean LANGUAGE sql IMMUTABLE AS $$ SELECT $1 IS NULL $$;
CREATE TABLE p (k int NOT NULL, v int NOT NULL, w int) PARTITION BY RANGE (k);
CREATE TABLE p1 PARTITION OF p FOR VALUES FROM (MINVALUE) TO (20);
CREATE TABLE p2 PARTITION OF p (w NOT NULL) FOR VALUES FROM (20) TO (MAXVALUE);
INSERT INTO p SELECT g % 40, g % 9, CASE WHEN g % 40 < 20 AND g % 3 = 0 THEN NULL ELSE g % 5 END FROM generate_series(1, 600) g;
CREATE TABLE ip (k int, x int NOT NULL NO INHERIT, y int);
CREATE TABLE ic (z int) INHERITS (ip);
INSERT INTO ip SELECT g % 37, g % 5, g FROM generate_series(1, 50) g;
INSERT INTO ic SELECT g % 37, CASE WHEN g % 3 = 0 THEN NULL ELSE g % 5 END, g, g FROM generate_series(1, 60) g;
ANALYZE a;
ANALYZE b;
ANALYZE c;
ANALYZE p;
ANALYZE ip;
ANALYZE ic;
SELECT COUNT(*) FROM a LEFT JOIN b ON a.aid = b.bid LEFT JOIN c ON b.bnn = c.cnn WHERE (NOT (b.bnn, a.ann) IN (SELECT b8.bnn, b8.k FROM b AS b8) OR (ROW(c.cnn, c.cn) IS NOT NULL OR GREATEST(b.bnn, a.ann) IS NULL));
SELECT SUM(CASE WHEN (NOT (b.bnn, a.ann) IN (SELECT b8.bnn, b8.k FROM b AS b8) OR (NOT ROW(c.cnn, c.cn) IS NULL OR GREATEST(b.bnn, a.ann) IS NULL)) THEN 1 ELSE 0 END) FROM a LEFT JOIN b ON a.aid = b.bid LEFT JOIN c ON b.bnn = c.cnn;
```
Before reporting: search the pgsql-bugs archive and `git log --grep` on master; reduce by hand; confirm on REL_19_STABLE/master.

## candidate_new - clauses - hunt_pg3_clauses_r3

* kind: norec_diff in config `norec`; signature: `norec_diff@norec: select sum ( case when not row ( i , N ) is null then N else N end ) from i left join lateral i ( i ) as i on true`
* detail: norec p=ROW(f.y, 7) IS NOT NULL: count 2026 vs sum(case) 2432
```sql
CREATE TABLE a (aid int PRIMARY KEY, k int NOT NULL, ann int NOT NULL, an int, ab boolean, anb boolean NOT NULL, anum numeric, atx text NOT NULL, avc varchar(5));
INSERT INTO a SELECT g, g % 37, g % 11 - 5, CASE WHEN g % 7 = 0 THEN NULL ELSE g % 13 END, CASE g % 3 WHEN 0 THEN true WHEN 1 THEN false END, g % 2 = 0, CASE WHEN g % 5 = 0 THEN NULL ELSE (g % 9)::numeric / 4 END, 't' || (g % 17), CASE WHEN g % 4 = 0 THEN NULL ELSE 'v' || (g % 6) END FROM generate_series(1, 150) g;
INSERT INTO a VALUES (151, 0, 2147483647, 2, NULL, true, 1.00, '', NULL), (152, 36, -2147483648, NULL, true, false, -0.0, 'zz', 'v0');
CREATE TABLE b (bid int, k int NOT NULL, bnn int NOT NULL, bn int, bb boolean, bnb boolean NOT NULL, bnum numeric NOT NULL, btx text, bbig bigint NOT NULL);
INSERT INTO b SELECT g % 190, g % 37, g % 23 - 4, CASE WHEN g % 6 = 0 THEN NULL ELSE g % 19 - 9 END, CASE WHEN g % 10 = 0 THEN NULL ELSE g % 4 = 1 END, g % 3 = 0, CASE WHEN g % 2 = 0 THEN (g % 7)::numeric ELSE (g % 7)::numeric(10,2) END, CASE WHEN g % 5 = 0 THEN NULL ELSE 't' || (g % 17) END, g % 23 FROM generate_series(1, 3000) g;
INSERT INTO b VALUES (NULL, 1, 0, NULL, NULL, true, 0, NULL, 0), (1, 1, 2147483647, 2147483647, true, false, 1.000, '', 9223372036854775807), (2, 2, -2147483648, NULL, NULL, false, -0.0, 't1', -9223372036854775808);
CREATE INDEX b_bid ON b (bid);
CREATE INDEX b_bnn ON b (bnn);
CREATE TABLE c (cid int PRIMARY KEY, k int, cnn int NOT NULL, cn int);
CREATE INDEX c_k ON c (k);
CREATE FUNCTION srf_b(int) RETURNS TABLE (x int, y int, z boolean) LANGUAGE sql STABLE AS $$ SELECT b.bnn, b.bn, b.bn IS NULL FROM b WHERE b.bid = $1 $$;
CREATE FUNCTION srf_c(int) RETURNS SETOF int LANGUAGE sql STABLE BEGIN ATOMIC SELECT c.cnn FROM c WHERE c.cid >= $1; END;
CREATE FUNCTION srf_k(int, int DEFAULT 0) RETURNS TABLE (x int, y int) LANGUAGE sql STABLE AS $$ SELECT c.cnn + $2, c.cn FROM c WHERE c.k = $1 $$;
CREATE FUNCTION nz(int) RETURNS int LANGUAGE sql IMMUTABLE AS $$ SELECT coalesce($1, 0) $$;
CREATE FUNCTION isn(int) RETURNS boolean LANGUAGE sql IMMUTABLE AS $$ SELECT $1 IS NULL $$;
CREATE TABLE ip (k int, x int NOT NULL NO INHERIT, y int);
CREATE TABLE ic (z int) INHERITS (ip);
INSERT INTO ip SELECT g % 37, g % 5, g FROM generate_series(1, 50) g;
INSERT INTO ic SELECT g % 37, CASE WHEN g % 3 = 0 THEN NULL ELSE g % 5 END, g, g FROM generate_series(1, 60) g;
CREATE TABLE vg (k int, a int, g int GENERATED ALWAYS AS (a * 2) VIRTUAL NOT NULL);
INSERT INTO vg (k, a) SELECT g % 37, g % 8 - 3 FROM generate_series(1, 70) g;
ANALYZE a;
ANALYZE b;
ANALYZE c;
ANALYZE ip;
ANALYZE vg;
ANALYZE ic;
SELECT COUNT(*) FROM a LEFT JOIN LATERAL SRF_B(a.aid) AS f ON TRUE WHERE ROW(f.y, 7) IS NOT NULL;
SELECT SUM(CASE WHEN NOT ROW(f.y, 7) IS NULL THEN 1 ELSE 0 END) FROM a LEFT JOIN LATERAL SRF_B(a.aid) AS f ON TRUE;
```
Before reporting: search the pgsql-bugs archive and `git log --grep` on master; reduce by hand; confirm on REL_19_STABLE/master.

## candidate_new - clauses - hunt_pg3_clauses_r3_scale

* kind: norec_diff in config `norec`; signature: `norec_diff@norec: select sum ( case when not ( exists ( select N from i as i where i = i and i is null ) and not row ( i ) is null ) then N else N end ) from i left join lateral `
* detail: norec p=NOT ((EXISTS(SELECT 1 FROM b AS b8 WHERE b8.bid = a.an AND b8.bn IS NULL) AND ROW(a.ann, f.v) IS NOT NULL)): count 152 vs sum(case) 83
```sql
CREATE TABLE a (aid int PRIMARY KEY, k int NOT NULL, ann int NOT NULL, an int, ab boolean, anb boolean NOT NULL, anum numeric, atx text NOT NULL, avc varchar(5));
INSERT INTO a SELECT g, g % 37, g % 11 - 5, CASE WHEN g % 7 = 0 THEN NULL ELSE g % 13 END, CASE g % 3 WHEN 0 THEN true WHEN 1 THEN false END, g % 2 = 0, CASE WHEN g % 5 = 0 THEN NULL ELSE (g % 9)::numeric / 4 END, 't' || (g % 17), CASE WHEN g % 4 = 0 THEN NULL ELSE 'v' || (g % 6) END FROM generate_series(1, 150) g;
INSERT INTO a VALUES (151, 0, 2147483647, 3, NULL, true, 1.00, '', NULL), (152, 36, -2147483648, NULL, true, false, -0.0, 'zz', 'v0');
CREATE TABLE b (bid int, k int NOT NULL, bnn int NOT NULL, bn int, bb boolean, bnb boolean NOT NULL, bnum numeric NOT NULL, btx text, bbig bigint NOT NULL);
INSERT INTO b SELECT g % 190, g % 37, g % 23 - 4, CASE WHEN g % 6 = 0 THEN NULL ELSE g % 19 - 9 END, CASE WHEN g % 10 = 0 THEN NULL ELSE g % 4 = 1 END, g % 3 = 0, CASE WHEN g % 2 = 0 THEN (g % 7)::numeric ELSE (g % 7)::numeric(10,2) END, CASE WHEN g % 5 = 0 THEN NULL ELSE 't' || (g % 17) END, g % 23 FROM generate_series(1, 3000) g;
INSERT INTO b VALUES (NULL, 1, 0, NULL, NULL, true, 0, NULL, 0), (1, 1, 2147483647, 2147483647, true, false, 1.000, '', 9223372036854775807), (2, 2, -2147483648, NULL, NULL, false, -0.0, 't1', -9223372036854775808);
CREATE INDEX b_bid ON b (bid);
CREATE INDEX b_bnn ON b (bnn);
CREATE TABLE c (cid int PRIMARY KEY, k int, cnn int NOT NULL, cn int);
CREATE INDEX c_k ON c (k);
CREATE FUNCTION srf_b(int) RETURNS TABLE (x int, y int, z boolean) LANGUAGE sql STABLE AS $$ SELECT b.bnn, b.bn, b.bn IS NULL FROM b WHERE b.bid = $1 $$;
CREATE FUNCTION srf_c(int) RETURNS SETOF int LANGUAGE sql STABLE BEGIN ATOMIC SELECT c.cnn FROM c WHERE c.cid >= $1; END;
CREATE FUNCTION srf_k(int, int DEFAULT 0) RETURNS TABLE (x int, y int) LANGUAGE sql STABLE AS $$ SELECT c.cnn + $2, c.cn FROM c WHERE c.k = $1 $$;
CREATE FUNCTION nz(int) RETURNS int LANGUAGE sql IMMUTABLE AS $$ SELECT coalesce($1, 0) $$;
CREATE FUNCTION isn(int) RETURNS boolean LANGUAGE sql IMMUTABLE AS $$ SELECT $1 IS NULL $$;
CREATE TABLE p (k int NOT NULL, v int NOT NULL, w int) PARTITION BY RANGE (k);
CREATE TABLE p1 PARTITION OF p FOR VALUES FROM (MINVALUE) TO (20);
CREATE TABLE p2 PARTITION OF p (w NOT NULL) FOR VALUES FROM (20) TO (MAXVALUE);
INSERT INTO p SELECT g % 40, g % 9, CASE WHEN g % 40 < 20 AND g % 3 = 0 THEN NULL ELSE g % 5 END FROM generate_series(1, 600) g;
CREATE TABLE ip (k int, x int NOT NULL NO INHERIT, y int);
CREATE TABLE ic (z int) INHERITS (ip);
INSERT INTO ip SELECT g % 37, g % 5, g FROM generate_series(1, 50) g;
INSERT INTO ic SELECT g % 37, CASE WHEN g % 3 = 0 THEN NULL ELSE g % 5 END, g, g FROM generate_series(1, 60) g;
CREATE TABLE nv (k int, x int);
INSERT INTO nv SELECT g % 37, CASE WHEN g % 4 = 0 THEN NULL ELSE g % 6 END FROM generate_series(1, 80) g;
ALTER TABLE nv ADD CONSTRAINT nv_x_nn NOT NULL x NOT VALID;
ANALYZE a;
ANALYZE b;
ANALYZE c;
ANALYZE p;
ANALYZE ip;
ANALYZE nv;
ANALYZE ic;
SELECT COUNT(*) FROM a LEFT JOIN LATERAL SRF_C(a.aid) AS f(v) ON f.v > 2 WHERE NOT ((EXISTS(SELECT 1 FROM b AS b8 WHERE b8.bid = a.an AND b8.bn IS NULL) AND ROW(a.ann, f.v) IS NOT NULL));
SELECT SUM(CASE WHEN NOT ((EXISTS(SELECT 1 FROM b AS b8 WHERE b8.bid = a.an AND b8.bn IS NULL) AND NOT ROW(a.ann, f.v) IS NULL)) THEN 1 ELSE 0 END) FROM a LEFT JOIN LATERAL SRF_C(a.aid) AS f(v) ON f.v > 2;
```
Before reporting: search the pgsql-bugs archive and `git log --grep` on master; reduce by hand; confirm on REL_19_STABLE/master.

## candidate_new - clauses - hunt_pg3_clauses_r3_scale

* kind: norec_diff in config `norec`; signature: `norec_diff@norec: select sum ( case when ( not exists ( select N from i as i where i = i ) and not row ( i , N ) is null ) then N else N end ) from i left join ( select i as i , `
* detail: norec p=(NOT EXISTS(SELECT 1 FROM c AS c8 WHERE c8.cnn = a.ann) AND ROW(a.an, 12) IS NOT NULL): count 49 vs sum(case) 57
```sql
CREATE TABLE a (aid int PRIMARY KEY, k int NOT NULL, ann int NOT NULL, an int, ab boolean, anb boolean NOT NULL, anum numeric, atx text NOT NULL, avc varchar(5));
INSERT INTO a SELECT g, g % 37, g % 11 - 5, CASE WHEN g % 7 = 0 THEN NULL ELSE g % 13 END, CASE g % 3 WHEN 0 THEN true WHEN 1 THEN false END, g % 2 = 0, CASE WHEN g % 5 = 0 THEN NULL ELSE (g % 9)::numeric / 4 END, 't' || (g % 17), CASE WHEN g % 4 = 0 THEN NULL ELSE 'v' || (g % 6) END FROM generate_series(1, 150) g;
INSERT INTO a VALUES (151, 0, 2147483647, -4, NULL, true, 1.00, '', NULL), (152, 36, -2147483648, NULL, true, false, -0.0, 'zz', 'v0');
CREATE TABLE b (bid int, k int NOT NULL, bnn int NOT NULL, bn int, bb boolean, bnb boolean NOT NULL, bnum numeric NOT NULL, btx text, bbig bigint NOT NULL);
INSERT INTO b SELECT g % 190, g % 37, g % 23 - 4, CASE WHEN g % 6 = 0 THEN NULL ELSE g % 19 - 9 END, CASE WHEN g % 10 = 0 THEN NULL ELSE g % 4 = 1 END, g % 3 = 0, CASE WHEN g % 2 = 0 THEN (g % 7)::numeric ELSE (g % 7)::numeric(10,2) END, CASE WHEN g % 5 = 0 THEN NULL ELSE 't' || (g % 17) END, g % 23 FROM generate_series(1, 1500) g;
INSERT INTO b VALUES (NULL, 1, 0, NULL, NULL, true, 0, NULL, 0), (1, 1, 2147483647, 2147483647, true, false, 1.000, '', 9223372036854775807), (2, 2, -2147483648, NULL, NULL, false, -0.0, 't1', -9223372036854775808);
CREATE INDEX b_bid ON b (bid);
CREATE INDEX b_bnn ON b (bnn);
CREATE TABLE c (cid int PRIMARY KEY, k int, cnn int NOT NULL, cn int);
INSERT INTO c SELECT g * 3, g % 37, g % 7, CASE WHEN g % 2 = 0 THEN NULL ELSE g END FROM generate_series(1, 40) g;
INSERT INTO c VALUES (0, NULL, -1, NULL);
CREATE INDEX c_k ON c (k);
CREATE FUNCTION srf_b(int) RETURNS TABLE (x int, y int, z boolean) LANGUAGE sql STABLE AS $$ SELECT b.bnn, b.bn, b.bn IS NULL FROM b WHERE b.bid = $1 $$;
CREATE FUNCTION srf_c(int) RETURNS SETOF int LANGUAGE sql STABLE BEGIN ATOMIC SELECT c.cnn FROM c WHERE c.cid >= $1; END;
CREATE FUNCTION srf_k(int, int DEFAULT 0) RETURNS TABLE (x int, y int) LANGUAGE sql STABLE AS $$ SELECT c.cnn + $2, c.cn FROM c WHERE c.k = $1 $$;
CREATE FUNCTION nz(int) RETURNS int LANGUAGE sql IMMUTABLE AS $$ SELECT coalesce($1, 0) $$;
CREATE FUNCTION isn(int) RETURNS boolean LANGUAGE sql IMMUTABLE AS $$ SELECT $1 IS NULL $$;
CREATE TABLE nv (k int, x int);
INSERT INTO nv SELECT g % 37, CASE WHEN g % 4 = 0 THEN NULL ELSE g % 6 END FROM generate_series(1, 80) g;
ALTER TABLE nv ADD CONSTRAINT nv_x_nn NOT NULL x NOT VALID;
ANALYZE a;
ANALYZE b;
ANALYZE c;
ANALYZE nv;
SELECT COUNT(*) FROM a LEFT JOIN (SELECT b.bid, b.bnn AS x, COALESCE(b.bn, 0) AS y, b.bn IS NULL AS w FROM b WHERE b.bnn > CAST(CAST(2147483646 AS INT) AS INT)) AS s ON s.bid = a.aid WHERE (NOT EXISTS(SELECT 1 FROM c AS c8 WHERE c8.cnn = a.ann) AND ROW(a.an, 12) IS NOT NULL);
SELECT SUM(CASE WHEN (NOT EXISTS(SELECT 1 FROM c AS c8 WHERE c8.cnn = a.ann) AND NOT ROW(a.an, 12) IS NULL) THEN 1 ELSE 0 END) FROM a LEFT JOIN (SELECT b.bid, b.bnn AS x, COALESCE(b.bn, 0) AS y, b.bn IS NULL AS w FROM b WHERE b.bnn > CAST(CAST(2147483646 AS INT) AS INT)) AS s ON s.bid = a.aid;
```
Before reporting: search the pgsql-bugs archive and `git log --grep` on master; reduce by hand; confirm on REL_19_STABLE/master.

## candidate_new - clauses - hunt_pg3_clauses_r3_scale

* kind: norec_diff in config `norec`; signature: `norec_diff@norec: select sum ( case when not ( not row ( s . i , N ) is null ) then N else N end ) from i left join ( select i as i , coalesce ( i , N ) as i is null as i from i `
* detail: norec p=NOT (ROW(s.x, 3) IS NOT NULL): count 7 vs sum(case) 0
```sql
CREATE TABLE a (aid int PRIMARY KEY, k int NOT NULL, ann int NOT NULL, an int, ab boolean, anb boolean NOT NULL, anum numeric, atx text NOT NULL, avc varchar(5));
INSERT INTO a SELECT g, g % 37, g % 11 - 5, CASE WHEN g % 7 = 0 THEN NULL ELSE g % 13 END, CASE g % 3 WHEN 0 THEN true WHEN 1 THEN false END, g % 2 = 0, CASE WHEN g % 5 = 0 THEN NULL ELSE (g % 9)::numeric / 4 END, 't' || (g % 17), CASE WHEN g % 4 = 0 THEN NULL ELSE 'v' || (g % 6) END FROM generate_series(1, 50) g;
INSERT INTO a VALUES (51, 0, 2147483647, -1, NULL, true, 1.00, '', NULL), (52, 36, -2147483648, NULL, true, false, -0.0, 'zz', 'v0');
CREATE TABLE b (bid int, k int NOT NULL, bnn int NOT NULL, bn int, bb boolean, bnb boolean NOT NULL, bnum numeric NOT NULL, btx text, bbig bigint NOT NULL);
INSERT INTO b SELECT g % 90, g % 37, g % 23 - 4, CASE WHEN g % 6 = 0 THEN NULL ELSE g % 19 - 9 END, CASE WHEN g % 10 = 0 THEN NULL ELSE g % 4 = 1 END, g % 3 = 0, CASE WHEN g % 2 = 0 THEN (g % 7)::numeric ELSE (g % 7)::numeric(10,2) END, CASE WHEN g % 5 = 0 THEN NULL ELSE 't' || (g % 17) END, g % 23 FROM generate_series(1, 300) g;
INSERT INTO b VALUES (NULL, 1, 0, NULL, NULL, true, 0, NULL, 0), (1, 1, 2147483647, 2147483647, true, false, 1.000, '', 9223372036854775807), (2, 2, -2147483648, NULL, NULL, false, -0.0, 't1', -9223372036854775808);
CREATE INDEX b_bid ON b (bid);
CREATE INDEX b_bnn ON b (bnn);
CREATE TABLE c (cid int PRIMARY KEY, k int, cnn int NOT NULL, cn int);
INSERT INTO c SELECT g * 3, g % 37, g % 7, CASE WHEN g % 2 = 0 THEN NULL ELSE g END FROM generate_series(1, 40) g;
INSERT INTO c VALUES (0, NULL, -1, NULL);
CREATE INDEX c_k ON c (k);
CREATE FUNCTION srf_b(int) RETURNS TABLE (x int, y int, z boolean) LANGUAGE sql STABLE AS $$ SELECT b.bnn, b.bn, b.bn IS NULL FROM b WHERE b.bid = $1 $$;
CREATE FUNCTION srf_c(int) RETURNS SETOF int LANGUAGE sql STABLE BEGIN ATOMIC SELECT c.cnn FROM c WHERE c.cid >= $1; END;
CREATE FUNCTION srf_k(int, int DEFAULT 0) RETURNS TABLE (x int, y int) LANGUAGE sql STABLE AS $$ SELECT c.cnn + $2, c.cn FROM c WHERE c.k = $1 $$;
CREATE FUNCTION nz(int) RETURNS int LANGUAGE sql IMMUTABLE AS $$ SELECT coalesce($1, 0) $$;
CREATE FUNCTION isn(int) RETURNS boolean LANGUAGE sql IMMUTABLE AS $$ SELECT $1 IS NULL $$;
CREATE TABLE vg (k int, a int, g int GENERATED ALWAYS AS (a * 2) VIRTUAL NOT NULL);
INSERT INTO vg (k, a) SELECT g % 37, g % 8 - 3 FROM generate_series(1, 70) g;
ANALYZE a;
ANALYZE b;
ANALYZE c;
ANALYZE vg;
SELECT COUNT(*) FROM a LEFT JOIN (SELECT b.bid, b.bnn AS x, COALESCE(b.bn, 0) AS y, b.bn IS NULL AS w FROM b WHERE b.bnn > 3) AS s ON s.bid = a.aid WHERE NOT (ROW(s.x, 3) IS NOT NULL);
SELECT SUM(CASE WHEN NOT (NOT ROW(s.x, 3) IS NULL) THEN 1 ELSE 0 END) FROM a LEFT JOIN (SELECT b.bid, b.bnn AS x, COALESCE(b.bn, 0) AS y, b.bn IS NULL AS w FROM b WHERE b.bnn > 3) AS s ON s.bid = a.aid;
```
Before reporting: search the pgsql-bugs archive and `git log --grep` on master; reduce by hand; confirm on REL_19_STABLE/master.

## candidate_new - clauses - hunt_pg3_clauses_r3_scale

* kind: norec_diff in config `norec`; signature: `norec_diff@norec: select sum ( case when not row ( i , N ) is null then N else N end ) from i`
* detail: norec p=ROW(b.bn, 1) IS NOT NULL: count 2501 vs sum(case) 3003
```sql
CREATE TABLE a (aid int PRIMARY KEY, k int NOT NULL, ann int NOT NULL, an int, ab boolean, anb boolean NOT NULL, anum numeric, atx text NOT NULL, avc varchar(5));
INSERT INTO a SELECT g, g % 37, g % 11 - 5, CASE WHEN g % 7 = 0 THEN NULL ELSE g % 13 END, CASE g % 3 WHEN 0 THEN true WHEN 1 THEN false END, g % 2 = 0, CASE WHEN g % 5 = 0 THEN NULL ELSE (g % 9)::numeric / 4 END, 't' || (g % 17), CASE WHEN g % 4 = 0 THEN NULL ELSE 'v' || (g % 6) END FROM generate_series(1, 50) g;
INSERT INTO a VALUES (51, 0, 2147483647, 22, NULL, true, 1.00, '', NULL), (52, 36, -2147483648, NULL, true, false, -0.0, 'zz', 'v0');
CREATE TABLE b (bid int, k int NOT NULL, bnn int NOT NULL, bn int, bb boolean, bnb boolean NOT NULL, bnum numeric NOT NULL, btx text, bbig bigint NOT NULL);
INSERT INTO b SELECT g % 90, g % 37, g % 23 - 4, CASE WHEN g % 6 = 0 THEN NULL ELSE g % 19 - 9 END, CASE WHEN g % 10 = 0 THEN NULL ELSE g % 4 = 1 END, g % 3 = 0, CASE WHEN g % 2 = 0 THEN (g % 7)::numeric ELSE (g % 7)::numeric(10,2) END, CASE WHEN g % 5 = 0 THEN NULL ELSE 't' || (g % 17) END, g % 23 FROM generate_series(1, 3000) g;
INSERT INTO b VALUES (NULL, 1, 0, NULL, NULL, true, 0, NULL, 0), (1, 1, 2147483647, 2147483647, true, false, 1.000, '', 9223372036854775807), (2, 2, -2147483648, NULL, NULL, false, -0.0, 't1', -9223372036854775808);
CREATE INDEX b_bid ON b (bid);
CREATE INDEX b_bnn ON b (bnn);
CREATE TABLE c (cid int PRIMARY KEY, k int, cnn int NOT NULL, cn int);
INSERT INTO c SELECT g * 3, g % 37, g % 7, CASE WHEN g % 2 = 0 THEN NULL ELSE g END FROM generate_series(1, 40) g;
INSERT INTO c VALUES (0, NULL, -1, NULL);
CREATE INDEX c_k ON c (k);
CREATE FUNCTION srf_b(int) RETURNS TABLE (x int, y int, z boolean) LANGUAGE sql STABLE AS $$ SELECT b.bnn, b.bn, b.bn IS NULL FROM b WHERE b.bid = $1 $$;
CREATE FUNCTION srf_c(int) RETURNS SETOF int LANGUAGE sql STABLE BEGIN ATOMIC SELECT c.cnn FROM c WHERE c.cid >= $1; END;
CREATE FUNCTION srf_k(int, int DEFAULT 0) RETURNS TABLE (x int, y int) LANGUAGE sql STABLE AS $$ SELECT c.cnn + $2, c.cn FROM c WHERE c.k = $1 $$;
CREATE FUNCTION nz(int) RETURNS int LANGUAGE sql IMMUTABLE AS $$ SELECT coalesce($1, 0) $$;
CREATE FUNCTION isn(int) RETURNS boolean LANGUAGE sql IMMUTABLE AS $$ SELECT $1 IS NULL $$;
ANALYZE a;
ANALYZE b;
ANALYZE c;
SELECT COUNT(*) FROM b WHERE ROW(b.bn, 1) IS NOT NULL;
SELECT SUM(CASE WHEN NOT ROW(b.bn, 1) IS NULL THEN 1 ELSE 0 END) FROM b;
```
Before reporting: search the pgsql-bugs archive and `git log --grep` on master; reduce by hand; confirm on REL_19_STABLE/master.

## candidate_new - clauses - hunt_pg3_clauses_r3_scale

* kind: norec_diff in config `norec`; signature: `norec_diff@norec: select sum ( case when ( not row ( i ) is null and not ( i is null ) then N else N end ) from i`
* detail: norec p=(ROW(b.bn, b.bnn) IS NOT NULL AND NOT (b.btx IS NULL)): count 2001 vs sum(case) 2402
```sql
CREATE TABLE a (aid int PRIMARY KEY, k int NOT NULL, ann int NOT NULL, an int, ab boolean, anb boolean NOT NULL, anum numeric, atx text NOT NULL, avc varchar(5));
INSERT INTO a SELECT g, g % 37, g % 11 - 5, CASE WHEN g % 7 = 0 THEN NULL ELSE g % 13 END, CASE g % 3 WHEN 0 THEN true WHEN 1 THEN false END, g % 2 = 0, CASE WHEN g % 5 = 0 THEN NULL ELSE (g % 9)::numeric / 4 END, 't' || (g % 17), CASE WHEN g % 4 = 0 THEN NULL ELSE 'v' || (g % 6) END FROM generate_series(1, 150) g;
INSERT INTO a VALUES (151, 0, 2147483647, -1, NULL, true, 1.00, '', NULL), (152, 36, -2147483648, NULL, true, false, -0.0, 'zz', 'v0');
CREATE TABLE b (bid int, k int NOT NULL, bnn int NOT NULL, bn int, bb boolean, bnb boolean NOT NULL, bnum numeric NOT NULL, btx text, bbig bigint NOT NULL);
INSERT INTO b SELECT g % 190, g % 37, g % 23 - 4, CASE WHEN g % 6 = 0 THEN NULL ELSE g % 19 - 9 END, CASE WHEN g % 10 = 0 THEN NULL ELSE g % 4 = 1 END, g % 3 = 0, CASE WHEN g % 2 = 0 THEN (g % 7)::numeric ELSE (g % 7)::numeric(10,2) END, CASE WHEN g % 5 = 0 THEN NULL ELSE 't' || (g % 17) END, g % 23 FROM generate_series(1, 3000) g;
INSERT INTO b VALUES (NULL, 1, 0, NULL, NULL, true, 0, NULL, 0), (1, 1, 2147483647, 2147483647, true, false, 1.000, '', 9223372036854775807), (2, 2, -2147483648, NULL, NULL, false, -0.0, 't1', -9223372036854775808);
CREATE INDEX b_bid ON b (bid);
CREATE INDEX b_bnn ON b (bnn);
CREATE TABLE c (cid int PRIMARY KEY, k int, cnn int NOT NULL, cn int);
INSERT INTO c SELECT g * 3, g % 37, g % 7, CASE WHEN g % 2 = 0 THEN NULL ELSE g END FROM generate_series(1, 40) g;
INSERT INTO c VALUES (0, NULL, -1, NULL);
CREATE INDEX c_k ON c (k);
CREATE FUNCTION srf_b(int) RETURNS TABLE (x int, y int, z boolean) LANGUAGE sql STABLE AS $$ SELECT b.bnn, b.bn, b.bn IS NULL FROM b WHERE b.bid = $1 $$;
CREATE FUNCTION srf_c(int) RETURNS SETOF int LANGUAGE sql STABLE BEGIN ATOMIC SELECT c.cnn FROM c WHERE c.cid >= $1; END;
CREATE FUNCTION srf_k(int, int DEFAULT 0) RETURNS TABLE (x int, y int) LANGUAGE sql STABLE AS $$ SELECT c.cnn + $2, c.cn FROM c WHERE c.k = $1 $$;
CREATE FUNCTION nz(int) RETURNS int LANGUAGE sql IMMUTABLE AS $$ SELECT coalesce($1, 0) $$;
CREATE FUNCTION isn(int) RETURNS boolean LANGUAGE sql IMMUTABLE AS $$ SELECT $1 IS NULL $$;
CREATE TABLE ip (k int, x int NOT NULL NO INHERIT, y int);
CREATE TABLE ic (z int) INHERITS (ip);
INSERT INTO ip SELECT g % 37, g % 5, g FROM generate_series(1, 50) g;
INSERT INTO ic SELECT g % 37, CASE WHEN g % 3 = 0 THEN NULL ELSE g % 5 END, g, g FROM generate_series(1, 60) g;
CREATE TABLE nv (k int, x int);
INSERT INTO nv SELECT g % 37, CASE WHEN g % 4 = 0 THEN NULL ELSE g % 6 END FROM generate_series(1, 80) g;
ALTER TABLE nv ADD CONSTRAINT nv_x_nn NOT NULL x NOT VALID;
CREATE TABLE vg (k int, a int, g int GENERATED ALWAYS AS (a * 2) VIRTUAL NOT NULL);
INSERT INTO vg (k, a) SELECT g % 37, g % 8 - 3 FROM generate_series(1, 70) g;
ANALYZE a;
ANALYZE b;
ANALYZE c;
ANALYZE ip;
ANALYZE nv;
ANALYZE vg;
ANALYZE ic;
SELECT COUNT(*) FROM b WHERE (ROW(b.bn, b.bnn) IS NOT NULL AND NOT (b.btx IS NULL));
SELECT SUM(CASE WHEN (NOT ROW(b.bn, b.bnn) IS NULL AND NOT (b.btx IS NULL)) THEN 1 ELSE 0 END) FROM b;
```
Before reporting: search the pgsql-bugs archive and `git log --grep` on master; reduce by hand; confirm on REL_19_STABLE/master.

## candidate_new - clauses - hunt_pg3_clauses_r3_scale

* kind: norec_diff in config `norec`; signature: `norec_diff@norec: select sum ( case when ( not i in ( select i from i as i where i > N group by i ) and not row ( i ) is null ) then N else N end ) from i full join i on i = i an`
* detail: norec p=(NOT b.bnn IN (SELECT b8.bn FROM b AS b8 WHERE b8.bn > 0 GROUP BY b8.bn) AND ROW(b.bn, a.ann) IS NOT NULL): count 580 vs sum(case) 1624
```sql
CREATE TABLE a (aid int PRIMARY KEY, k int NOT NULL, ann int NOT NULL, an int, ab boolean, anb boolean NOT NULL, anum numeric, atx text NOT NULL, avc varchar(5));
INSERT INTO a SELECT g, g % 37, g % 11 - 5, CASE WHEN g % 7 = 0 THEN NULL ELSE g % 13 END, CASE g % 3 WHEN 0 THEN true WHEN 1 THEN false END, g % 2 = 0, CASE WHEN g % 5 = 0 THEN NULL ELSE (g % 9)::numeric / 4 END, 't' || (g % 17), CASE WHEN g % 4 = 0 THEN NULL ELSE 'v' || (g % 6) END FROM generate_series(1, 50) g;
INSERT INTO a VALUES (51, 0, 2147483647, 3, NULL, true, 1.00, '', NULL), (52, 36, -2147483648, NULL, true, false, -0.0, 'zz', 'v0');
CREATE TABLE b (bid int, k int NOT NULL, bnn int NOT NULL, bn int, bb boolean, bnb boolean NOT NULL, bnum numeric NOT NULL, btx text, bbig bigint NOT NULL);
INSERT INTO b SELECT g % 90, g % 37, g % 23 - 4, CASE WHEN g % 6 = 0 THEN NULL ELSE g % 19 - 9 END, CASE WHEN g % 10 = 0 THEN NULL ELSE g % 4 = 1 END, g % 3 = 0, CASE WHEN g % 2 = 0 THEN (g % 7)::numeric ELSE (g % 7)::numeric(10,2) END, CASE WHEN g % 5 = 0 THEN NULL ELSE 't' || (g % 17) END, g % 23 FROM generate_series(1, 3000) g;
INSERT INTO b VALUES (NULL, 1, 0, NULL, NULL, true, 0, NULL, 0), (1, 1, 2147483647, 2147483647, true, false, 1.000, '', 9223372036854775807), (2, 2, -2147483648, NULL, NULL, false, -0.0, 't1', -9223372036854775808);
CREATE INDEX b_bid ON b (bid);
CREATE INDEX b_bnn ON b (bnn);
CREATE TABLE c (cid int PRIMARY KEY, k int, cnn int NOT NULL, cn int);
INSERT INTO c SELECT g * 3, g % 37, g % 7, CASE WHEN g % 2 = 0 THEN NULL ELSE g END FROM generate_series(1, 40) g;
INSERT INTO c VALUES (0, NULL, -1, NULL);
CREATE INDEX c_k ON c (k);
CREATE FUNCTION srf_b(int) RETURNS TABLE (x int, y int, z boolean) LANGUAGE sql STABLE AS $$ SELECT b.bnn, b.bn, b.bn IS NULL FROM b WHERE b.bid = $1 $$;
CREATE FUNCTION srf_c(int) RETURNS SETOF int LANGUAGE sql STABLE BEGIN ATOMIC SELECT c.cnn FROM c WHERE c.cid >= $1; END;
CREATE FUNCTION srf_k(int, int DEFAULT 0) RETURNS TABLE (x int, y int) LANGUAGE sql STABLE AS $$ SELECT c.cnn + $2, c.cn FROM c WHERE c.k = $1 $$;
CREATE FUNCTION nz(int) RETURNS int LANGUAGE sql IMMUTABLE AS $$ SELECT coalesce($1, 0) $$;
CREATE FUNCTION isn(int) RETURNS boolean LANGUAGE sql IMMUTABLE AS $$ SELECT $1 IS NULL $$;
CREATE TABLE p (k int NOT NULL, v int NOT NULL, w int) PARTITION BY RANGE (k);
CREATE TABLE p1 PARTITION OF p FOR VALUES FROM (MINVALUE) TO (20);
CREATE TABLE p2 PARTITION OF p (w NOT NULL) FOR VALUES FROM (20) TO (MAXVALUE);
INSERT INTO p SELECT g % 40, g % 9, CASE WHEN g % 40 < 20 AND g % 3 = 0 THEN NULL ELSE g % 5 END FROM generate_series(1, 600) g;
CREATE TABLE nv (k int, x int);
INSERT INTO nv SELECT g % 37, CASE WHEN g % 4 = 0 THEN NULL ELSE g % 6 END FROM generate_series(1, 80) g;
ALTER TABLE nv ADD CONSTRAINT nv_x_nn NOT NULL x NOT VALID;
ANALYZE a;
ANALYZE b;
ANALYZE c;
ANALYZE p;
ANALYZE nv;
SELECT COUNT(*) FROM a FULL JOIN b ON a.aid = b.bid AND b.bnn > 1 WHERE (NOT b.bnn IN (SELECT b8.bn FROM b AS b8 WHERE b8.bn > 0 GROUP BY b8.bn) AND ROW(b.bn, a.ann) IS NOT NULL);
SELECT SUM(CASE WHEN (NOT b.bnn IN (SELECT b8.bn FROM b AS b8 WHERE b8.bn > 0 GROUP BY b8.bn) AND NOT ROW(b.bn, a.ann) IS NULL) THEN 1 ELSE 0 END) FROM a FULL JOIN b ON a.aid = b.bid AND b.bnn > 1;
```
Before reporting: search the pgsql-bugs archive and `git log --grep` on master; reduce by hand; confirm on REL_19_STABLE/master.

## candidate_new - clauses - hunt_pg3_clauses_r3_scale

* kind: norec_diff in config `norec`; signature: `norec_diff@norec: select sum ( case when ( i > N or not i in ( select greatest ( i ) from i as i ) and not row ( i , N ) is null ) then N else N end ) from i left join i on i = i`
* detail: norec p=((b.bnn > 0 OR NOT a.ann IN (SELECT GREATEST(b8.bn, b8.bnn) FROM b AS b8)) AND ROW(b.bn, 5) IS NOT NULL): count 595 vs sum(case) 701
```sql
CREATE TABLE a (aid int PRIMARY KEY, k int NOT NULL, ann int NOT NULL, an int, ab boolean, anb boolean NOT NULL, anum numeric, atx text NOT NULL, avc varchar(5));
INSERT INTO a SELECT g, g % 37, g % 11 - 5, CASE WHEN g % 7 = 0 THEN NULL ELSE g % 13 END, CASE g % 3 WHEN 0 THEN true WHEN 1 THEN false END, g % 2 = 0, CASE WHEN g % 5 = 0 THEN NULL ELSE (g % 9)::numeric / 4 END, 't' || (g % 17), CASE WHEN g % 4 = 0 THEN NULL ELSE 'v' || (g % 6) END FROM generate_series(1, 50) g;
INSERT INTO a VALUES (51, 0, 2147483647, 7, NULL, true, 1.00, '', NULL), (52, 36, -2147483648, NULL, true, false, -0.0, 'zz', 'v0');
CREATE TABLE b (bid int, k int NOT NULL, bnn int NOT NULL, bn int, bb boolean, bnb boolean NOT NULL, bnum numeric NOT NULL, btx text, bbig bigint NOT NULL);
INSERT INTO b SELECT g % 90, g % 37, g % 23 - 4, CASE WHEN g % 6 = 0 THEN NULL ELSE g % 19 - 9 END, CASE WHEN g % 10 = 0 THEN NULL ELSE g % 4 = 1 END, g % 3 = 0, CASE WHEN g % 2 = 0 THEN (g % 7)::numeric ELSE (g % 7)::numeric(10,2) END, CASE WHEN g % 5 = 0 THEN NULL ELSE 't' || (g % 17) END, g % 23 FROM generate_series(1, 1500) g;
INSERT INTO b VALUES (NULL, 1, 0, NULL, NULL, true, 0, NULL, 0), (1, 1, 2147483647, 2147483647, true, false, 1.000, '', 9223372036854775807), (2, 2, -2147483648, NULL, NULL, false, -0.0, 't1', -9223372036854775808);
CREATE INDEX b_bid ON b (bid);
CREATE INDEX b_bnn ON b (bnn);
CREATE TABLE c (cid int PRIMARY KEY, k int, cnn int NOT NULL, cn int);
CREATE INDEX c_k ON c (k);
CREATE FUNCTION srf_b(int) RETURNS TABLE (x int, y int, z boolean) LANGUAGE sql STABLE AS $$ SELECT b.bnn, b.bn, b.bn IS NULL FROM b WHERE b.bid = $1 $$;
CREATE FUNCTION srf_c(int) RETURNS SETOF int LANGUAGE sql STABLE BEGIN ATOMIC SELECT c.cnn FROM c WHERE c.cid >= $1; END;
CREATE FUNCTION srf_k(int, int DEFAULT 0) RETURNS TABLE (x int, y int) LANGUAGE sql STABLE AS $$ SELECT c.cnn + $2, c.cn FROM c WHERE c.k = $1 $$;
CREATE FUNCTION nz(int) RETURNS int LANGUAGE sql IMMUTABLE AS $$ SELECT coalesce($1, 0) $$;
CREATE FUNCTION isn(int) RETURNS boolean LANGUAGE sql IMMUTABLE AS $$ SELECT $1 IS NULL $$;
CREATE TABLE ip (k int, x int NOT NULL NO INHERIT, y int);
CREATE TABLE ic (z int) INHERITS (ip);
INSERT INTO ip SELECT g % 37, g % 5, g FROM generate_series(1, 50) g;
INSERT INTO ic SELECT g % 37, CASE WHEN g % 3 = 0 THEN NULL ELSE g % 5 END, g, g FROM generate_series(1, 60) g;
CREATE TABLE nv (k int, x int);
INSERT INTO nv SELECT g % 37, CASE WHEN g % 4 = 0 THEN NULL ELSE g % 6 END FROM generate_series(1, 80) g;
ALTER TABLE nv ADD CONSTRAINT nv_x_nn NOT NULL x NOT VALID;
CREATE TABLE vg (k int, a int, g int GENERATED ALWAYS AS (a * 2) VIRTUAL NOT NULL);
INSERT INTO vg (k, a) SELECT g % 37, g % 8 - 3 FROM generate_series(1, 70) g;
ANALYZE a;
ANALYZE b;
ANALYZE c;
ANALYZE ip;
ANALYZE nv;
ANALYZE vg;
ANALYZE ic;
SELECT COUNT(*) FROM a LEFT JOIN b ON a.aid = b.bid WHERE ((b.bnn > 0 OR NOT a.ann IN (SELECT GREATEST(b8.bn, b8.bnn) FROM b AS b8)) AND ROW(b.bn, 5) IS NOT NULL);
SELECT SUM(CASE WHEN ((b.bnn > 0 OR NOT a.ann IN (SELECT GREATEST(b8.bn, b8.bnn) FROM b AS b8)) AND NOT ROW(b.bn, 5) IS NULL) THEN 1 ELSE 0 END) FROM a LEFT JOIN b ON a.aid = b.bid;
```
Before reporting: search the pgsql-bugs archive and `git log --grep` on master; reduce by hand; confirm on REL_19_STABLE/master.

## candidate_new - clauses - hunt_pg3_clauses_r3_scale

* kind: norec_diff in config `norec`; signature: `norec_diff@norec: select sum ( case when not row ( i ) is null then N else N end ) from i full join i on i = i and i > N`
* detail: norec p=ROW(a.an, a.ann) IS NOT NULL: count 185 vs sum(case) 217
```sql
CREATE TABLE a (aid int PRIMARY KEY, k int NOT NULL, ann int NOT NULL, an int, ab boolean, anb boolean NOT NULL, anum numeric, atx text NOT NULL, avc varchar(5));
INSERT INTO a SELECT g, g % 37, g % 11 - 5, CASE WHEN g % 7 = 0 THEN NULL ELSE g % 13 END, CASE g % 3 WHEN 0 THEN true WHEN 1 THEN false END, g % 2 = 0, CASE WHEN g % 5 = 0 THEN NULL ELSE (g % 9)::numeric / 4 END, 't' || (g % 17), CASE WHEN g % 4 = 0 THEN NULL ELSE 'v' || (g % 6) END FROM generate_series(1, 150) g;
INSERT INTO a VALUES (151, 0, 2147483647, 7, NULL, true, 1.00, '', NULL), (152, 36, -2147483648, NULL, true, false, -0.0, 'zz', 'v0');
CREATE TABLE b (bid int, k int NOT NULL, bnn int NOT NULL, bn int, bb boolean, bnb boolean NOT NULL, bnum numeric NOT NULL, btx text, bbig bigint NOT NULL);
INSERT INTO b SELECT g % 190, g % 37, g % 23 - 4, CASE WHEN g % 6 = 0 THEN NULL ELSE g % 19 - 9 END, CASE WHEN g % 10 = 0 THEN NULL ELSE g % 4 = 1 END, g % 3 = 0, CASE WHEN g % 2 = 0 THEN (g % 7)::numeric ELSE (g % 7)::numeric(10,2) END, CASE WHEN g % 5 = 0 THEN NULL ELSE 't' || (g % 17) END, g % 23 FROM generate_series(1, 300) g;
INSERT INTO b VALUES (NULL, 1, 0, NULL, NULL, true, 0, NULL, 0), (1, 1, 2147483647, 2147483647, true, false, 1.000, '', 9223372036854775807), (2, 2, -2147483648, NULL, NULL, false, -0.0, 't1', -9223372036854775808);
CREATE INDEX b_bid ON b (bid);
CREATE INDEX b_bnn ON b (bnn);
CREATE TABLE c (cid int PRIMARY KEY, k int, cnn int NOT NULL, cn int);
CREATE INDEX c_k ON c (k);
CREATE FUNCTION srf_b(int) RETURNS TABLE (x int, y int, z boolean) LANGUAGE sql STABLE AS $$ SELECT b.bnn, b.bn, b.bn IS NULL FROM b WHERE b.bid = $1 $$;
CREATE FUNCTION srf_c(int) RETURNS SETOF int LANGUAGE sql STABLE BEGIN ATOMIC SELECT c.cnn FROM c WHERE c.cid >= $1; END;
CREATE FUNCTION srf_k(int, int DEFAULT 0) RETURNS TABLE (x int, y int) LANGUAGE sql STABLE AS $$ SELECT c.cnn + $2, c.cn FROM c WHERE c.k = $1 $$;
CREATE FUNCTION nz(int) RETURNS int LANGUAGE sql IMMUTABLE AS $$ SELECT coalesce($1, 0) $$;
CREATE FUNCTION isn(int) RETURNS boolean LANGUAGE sql IMMUTABLE AS $$ SELECT $1 IS NULL $$;
CREATE TABLE ip (k int, x int NOT NULL NO INHERIT, y int);
CREATE TABLE ic (z int) INHERITS (ip);
INSERT INTO ip SELECT g % 37, g % 5, g FROM generate_series(1, 50) g;
INSERT INTO ic SELECT g % 37, CASE WHEN g % 3 = 0 THEN NULL ELSE g % 5 END, g, g FROM generate_series(1, 60) g;
ANALYZE a;
ANALYZE b;
ANALYZE c;
ANALYZE ip;
ANALYZE ic;
SELECT COUNT(*) FROM a FULL JOIN b ON a.aid = b.bid AND b.bnn > 0 WHERE ROW(a.an, a.ann) IS NOT NULL;
SELECT SUM(CASE WHEN NOT ROW(a.an, a.ann) IS NULL THEN 1 ELSE 0 END) FROM a FULL JOIN b ON a.aid = b.bid AND b.bnn > 0;
```
Before reporting: search the pgsql-bugs archive and `git log --grep` on master; reduce by hand; confirm on REL_19_STABLE/master.

## candidate_new - clauses - hunt_pg3_clauses_r3_scale

* kind: norec_diff in config `norec`; signature: `norec_diff@norec: select sum ( case when ( not row ( i ) is null and ( not ( i like S ) is true and i is distinct from cast ( N as decimal ) then N else N end ) from i left join `
* detail: norec p=(ROW(b.bn, a.an) IS NOT NULL AND (NOT (b.btx LIKE 't1%') IS TRUE AND a.anum IS DISTINCT FROM CAST(CAST(0.000000000000000: count 549 vs sum(case) 733
```sql
CREATE TABLE a (aid int PRIMARY KEY, k int NOT NULL, ann int NOT NULL, an int, ab boolean, anb boolean NOT NULL, anum numeric, atx text NOT NULL, avc varchar(5));
INSERT INTO a SELECT g, g % 37, g % 11 - 5, CASE WHEN g % 7 = 0 THEN NULL ELSE g % 13 END, CASE g % 3 WHEN 0 THEN true WHEN 1 THEN false END, g % 2 = 0, CASE WHEN g % 5 = 0 THEN NULL ELSE (g % 9)::numeric / 4 END, 't' || (g % 17), CASE WHEN g % 4 = 0 THEN NULL ELSE 'v' || (g % 6) END FROM generate_series(1, 150) g;
INSERT INTO a VALUES (151, 0, 2147483647, -1, NULL, true, 1.00, '', NULL), (152, 36, -2147483648, NULL, true, false, -0.0, 'zz', 'v0');
CREATE TABLE b (bid int, k int NOT NULL, bnn int NOT NULL, bn int, bb boolean, bnb boolean NOT NULL, bnum numeric NOT NULL, btx text, bbig bigint NOT NULL);
INSERT INTO b SELECT g % 190, g % 37, g % 23 - 4, CASE WHEN g % 6 = 0 THEN NULL ELSE g % 19 - 9 END, CASE WHEN g % 10 = 0 THEN NULL ELSE g % 4 = 1 END, g % 3 = 0, CASE WHEN g % 2 = 0 THEN (g % 7)::numeric ELSE (g % 7)::numeric(10,2) END, CASE WHEN g % 5 = 0 THEN NULL ELSE 't' || (g % 17) END, g % 23 FROM generate_series(1, 1500) g;
INSERT INTO b VALUES (NULL, 1, 0, NULL, NULL, true, 0, NULL, 0), (1, 1, 2147483647, 2147483647, true, false, 1.000, '', 9223372036854775807), (2, 2, -2147483648, NULL, NULL, false, -0.0, 't1', -9223372036854775808);
CREATE INDEX b_bid ON b (bid);
CREATE INDEX b_bnn ON b (bnn);
CREATE TABLE c (cid int PRIMARY KEY, k int, cnn int NOT NULL, cn int);
INSERT INTO c SELECT g * 3, g % 37, g % 7, CASE WHEN g % 2 = 0 THEN NULL ELSE g END FROM generate_series(1, 40) g;
INSERT INTO c VALUES (0, NULL, -1, NULL);
CREATE INDEX c_k ON c (k);
CREATE FUNCTION srf_b(int) RETURNS TABLE (x int, y int, z boolean) LANGUAGE sql STABLE AS $$ SELECT b.bnn, b.bn, b.bn IS NULL FROM b WHERE b.bid = $1 $$;
CREATE FUNCTION srf_c(int) RETURNS SETOF int LANGUAGE sql STABLE BEGIN ATOMIC SELECT c.cnn FROM c WHERE c.cid >= $1; END;
CREATE FUNCTION srf_k(int, int DEFAULT 0) RETURNS TABLE (x int, y int) LANGUAGE sql STABLE AS $$ SELECT c.cnn + $2, c.cn FROM c WHERE c.k = $1 $$;
CREATE FUNCTION nz(int) RETURNS int LANGUAGE sql IMMUTABLE AS $$ SELECT coalesce($1, 0) $$;
CREATE FUNCTION isn(int) RETURNS boolean LANGUAGE sql IMMUTABLE AS $$ SELECT $1 IS NULL $$;
CREATE TABLE p (k int NOT NULL, v int NOT NULL, w int) PARTITION BY RANGE (k);
CREATE TABLE p1 PARTITION OF p FOR VALUES FROM (MINVALUE) TO (20);
CREATE TABLE p2 PARTITION OF p (w NOT NULL) FOR VALUES FROM (20) TO (MAXVALUE);
INSERT INTO p SELECT g % 40, g % 9, CASE WHEN g % 40 < 20 AND g % 3 = 0 THEN NULL ELSE g % 5 END FROM generate_series(1, 600) g;
CREATE TABLE nv (k int, x int);
INSERT INTO nv SELECT g % 37, CASE WHEN g % 4 = 0 THEN NULL ELSE g % 6 END FROM generate_series(1, 80) g;
ALTER TABLE nv ADD CONSTRAINT nv_x_nn NOT NULL x NOT VALID;
ANALYZE a;
ANALYZE b;
ANALYZE c;
ANALYZE p;
ANALYZE nv;
SELECT COUNT(*) FROM a LEFT JOIN b ON a.aid = b.bid WHERE (ROW(b.bn, a.an) IS NOT NULL AND (NOT (b.btx LIKE 't1%') IS TRUE AND a.anum IS DISTINCT FROM CAST(CAST(0.000000000000000001 AS DECIMAL) AS DECIMAL)));
SELECT SUM(CASE WHEN (NOT ROW(b.bn, a.an) IS NULL AND (NOT (b.btx LIKE 't1%') IS TRUE AND a.anum IS DISTINCT FROM CAST(CAST(0.000000000000000001 AS DECIMAL) AS DECIMAL))) THEN 1 ELSE 0 END) FROM a LEFT JOIN b ON a.aid = b.bid;
```
Before reporting: search the pgsql-bugs archive and `git log --grep` on master; reduce by hand; confirm on REL_19_STABLE/master.

## candidate_new - clauses - hunt_pg3_clauses_r3_scale

* kind: norec_diff in config `norec`; signature: `norec_diff@norec: select sum ( case when ( coalesce ( i , - N ) = - N and ( not least ( i , cast ( N as int ) is null and not row ( i ) is null ) then N else N end ) from i left `
* detail: norec p=(COALESCE(a.an, -1) = -1 AND (LEAST(a.ann, CAST(CAST(2147483647 AS INT) AS INT)) IS NOT NULL AND ROW(a.an, a.ann) IS NOT: count 0 vs sum(case) 353
```sql
CREATE TABLE a (aid int PRIMARY KEY, k int NOT NULL, ann int NOT NULL, an int, ab boolean, anb boolean NOT NULL, anum numeric, atx text NOT NULL, avc varchar(5));
INSERT INTO a SELECT g, g % 37, g % 11 - 5, CASE WHEN g % 7 = 0 THEN NULL ELSE g % 13 END, CASE g % 3 WHEN 0 THEN true WHEN 1 THEN false END, g % 2 = 0, CASE WHEN g % 5 = 0 THEN NULL ELSE (g % 9)::numeric / 4 END, 't' || (g % 17), CASE WHEN g % 4 = 0 THEN NULL ELSE 'v' || (g % 6) END FROM generate_series(1, 250) g;
INSERT INTO a VALUES (251, 0, 2147483647, 3, NULL, true, 1.00, '', NULL), (252, 36, -2147483648, NULL, true, false, -0.0, 'zz', 'v0');
CREATE TABLE b (bid int, k int NOT NULL, bnn int NOT NULL, bn int, bb boolean, bnb boolean NOT NULL, bnum numeric NOT NULL, btx text, bbig bigint NOT NULL);
INSERT INTO b SELECT g % 290, g % 37, g % 23 - 4, CASE WHEN g % 6 = 0 THEN NULL ELSE g % 19 - 9 END, CASE WHEN g % 10 = 0 THEN NULL ELSE g % 4 = 1 END, g % 3 = 0, CASE WHEN g % 2 = 0 THEN (g % 7)::numeric ELSE (g % 7)::numeric(10,2) END, CASE WHEN g % 5 = 0 THEN NULL ELSE 't' || (g % 17) END, g % 23 FROM generate_series(1, 3000) g;
INSERT INTO b VALUES (NULL, 1, 0, NULL, NULL, true, 0, NULL, 0), (1, 1, 2147483647, 2147483647, true, false, 1.000, '', 9223372036854775807), (2, 2, -2147483648, NULL, NULL, false, -0.0, 't1', -9223372036854775808);
CREATE INDEX b_bid ON b (bid);
CREATE INDEX b_bnn ON b (bnn);
CREATE TABLE c (cid int PRIMARY KEY, k int, cnn int NOT NULL, cn int);
INSERT INTO c SELECT g * 3, g % 37, g % 7, CASE WHEN g % 2 = 0 THEN NULL ELSE g END FROM generate_series(1, 40) g;
INSERT INTO c VALUES (0, NULL, -1, NULL);
CREATE INDEX c_k ON c (k);
CREATE FUNCTION srf_b(int) RETURNS TABLE (x int, y int, z boolean) LANGUAGE sql STABLE AS $$ SELECT b.bnn, b.bn, b.bn IS NULL FROM b WHERE b.bid = $1 $$;
CREATE FUNCTION srf_c(int) RETURNS SETOF int LANGUAGE sql STABLE BEGIN ATOMIC SELECT c.cnn FROM c WHERE c.cid >= $1; END;
CREATE FUNCTION srf_k(int, int DEFAULT 0) RETURNS TABLE (x int, y int) LANGUAGE sql STABLE AS $$ SELECT c.cnn + $2, c.cn FROM c WHERE c.k = $1 $$;
CREATE FUNCTION nz(int) RETURNS int LANGUAGE sql IMMUTABLE AS $$ SELECT coalesce($1, 0) $$;
CREATE FUNCTION isn(int) RETURNS boolean LANGUAGE sql IMMUTABLE AS $$ SELECT $1 IS NULL $$;
ANALYZE a;
ANALYZE b;
ANALYZE c;
SELECT COUNT(*) FROM a LEFT JOIN LATERAL SRF_C(a.aid) AS f(v) ON f.v > CAST(CAST((-2147483648) AS INT) AS INT) WHERE (COALESCE(a.an, -1) = -1 AND (LEAST(a.ann, CAST(CAST(2147483647 AS INT) AS INT)) IS NOT NULL AND ROW(a.an, a.ann) IS NOT NULL));
SELECT SUM(CASE WHEN (COALESCE(a.an, -1) = -1 AND (NOT LEAST(a.ann, CAST(CAST(2147483647 AS INT) AS INT)) IS NULL AND NOT ROW(a.an, a.ann) IS NULL)) THEN 1 ELSE 0 END) FROM a LEFT JOIN LATERAL SRF_C(a.aid) AS f(v) ON f.v > CAST(CAST((-2147483648) AS INT) AS INT);
```
Before reporting: search the pgsql-bugs archive and `git log --grep` on master; reduce by hand; confirm on REL_19_STABLE/master.

## candidate_new - plancat - hunt_pg3_plancat_r1

* kind: self_check in config `default`; signature: `self_check@default: ( select i from i where i is null and i in ( N , N ) except all ( with i as materialized ( select i from i ) select i from i where i is null and i in ( N , N ) `
* detail: 1 rows, expected none: ["('1', '0', None)"]
```sql
CREATE TABLE top (k int NOT NULL, a int, c int, b int GENERATED ALWAYS AS (nullif(a, 0) * 1) VIRTUAL NOT NULL) PARTITION BY LIST (k);
CREATE TABLE p1 PARTITION OF top FOR VALUES IN (1, 2) PARTITION BY LIST (k);
CREATE TABLE p1_1 PARTITION OF p1 (b GENERATED ALWAYS AS (1000 + coalesce(c, 1)) VIRTUAL) FOR VALUES IN (1);
CREATE TABLE p1_2 PARTITION OF p1 FOR VALUES IN (2);
CREATE TABLE p2 PARTITION OF top FOR VALUES IN (3);
INSERT INTO top (k, a, c) VALUES (1, 0, 0), (1, 4, NULL), (1, 10, 0), (1, -1, 0), (1, 10, 0), (1, 1, NULL), (2, 36, NULL), (2, 17, 5), (2, 42, 1), (2, 17, 5), (2, 14, NULL), (3, 4, NULL), (3, 39, NULL), (3, 38, NULL), (3, 39, NULL), (3, 48, NULL);
INSERT INTO top (k, a, c) SELECT 2, g, g % 7 FROM generate_series(1, 3000) g;
CREATE TABLE o (k int, w int);
INSERT INTO o SELECT (g % 4), g FROM generate_series(1, 40) g;
INSERT INTO o VALUES (NULL, -1), (1, NULL);
CREATE TABLE e (k int NOT NULL, z int);
ANALYZE top;
ANALYZE o;
ANALYZE e;
((SELECT t.k, t.a, t.b FROM top t WHERE t.b IS NULL AND t.k IN (1, 2)) EXCEPT ALL (WITH m AS MATERIALIZED (SELECT k, a, b FROM top) SELECT t.k, t.a, t.b FROM m t WHERE t.b IS NULL AND t.k IN (1, 2))) UNION ALL ((WITH m AS MATERIALIZED (SELECT k, a, b FROM top) SELECT t.k, t.a, t.b FROM m t WHERE t.b IS NULL AND t.k IN (1, 2)) EXCEPT ALL (SELECT t.k, t.a, t.b FROM top t WHERE t.b IS NULL AND t.k IN (1, 2)));
```
Before reporting: search the pgsql-bugs archive and `git log --grep` on master; reduce by hand; confirm on REL_19_STABLE/master.

## candidate_new - plancat - hunt_pg3_plancat_r1

* kind: self_check in config `parallel`; signature: `self_check@parallel: ( select i from i where i is null and i in ( N , N ) except all ( with i as materialized ( select i from i ) select i from i where i is null and i in ( N , N ) `
* detail: 1 rows, expected none: ["('1', '0', None)"]
```sql
SET debug_parallel_query = on;
SET parallel_setup_cost = 0;
SET parallel_tuple_cost = 0;
SET min_parallel_table_scan_size = 0;
SET min_parallel_index_scan_size = 0;
SET max_parallel_workers_per_gather = 2;
CREATE TABLE top (k int NOT NULL, a int, c int, b int GENERATED ALWAYS AS (nullif(a, 0) * 1) VIRTUAL NOT NULL) PARTITION BY LIST (k);
CREATE TABLE p1 PARTITION OF top FOR VALUES IN (1, 2) PARTITION BY LIST (k);
CREATE TABLE p1_1 PARTITION OF p1 (b GENERATED ALWAYS AS (1000 + coalesce(c, 1)) VIRTUAL) FOR VALUES IN (1);
CREATE TABLE p1_2 PARTITION OF p1 FOR VALUES IN (2);
CREATE TABLE p2 PARTITION OF top FOR VALUES IN (3);
INSERT INTO top (k, a, c) VALUES (1, 0, 0), (1, 4, NULL), (1, 10, 0), (1, -1, 0), (1, 10, 0), (1, 1, NULL), (2, 36, NULL), (2, 17, 5), (2, 42, 1), (2, 17, 5), (2, 14, NULL), (3, 4, NULL), (3, 39, NULL), (3, 38, NULL), (3, 39, NULL), (3, 48, NULL);
INSERT INTO top (k, a, c) SELECT 2, g, g % 7 FROM generate_series(1, 3000) g;
CREATE TABLE o (k int, w int);
INSERT INTO o SELECT (g % 4), g FROM generate_series(1, 40) g;
INSERT INTO o VALUES (NULL, -1), (1, NULL);
CREATE TABLE e (k int NOT NULL, z int);
ANALYZE top;
ANALYZE o;
ANALYZE e;
((SELECT t.k, t.a, t.b FROM top t WHERE t.b IS NULL AND t.k IN (1, 2)) EXCEPT ALL (WITH m AS MATERIALIZED (SELECT k, a, b FROM top) SELECT t.k, t.a, t.b FROM m t WHERE t.b IS NULL AND t.k IN (1, 2))) UNION ALL ((WITH m AS MATERIALIZED (SELECT k, a, b FROM top) SELECT t.k, t.a, t.b FROM m t WHERE t.b IS NULL AND t.k IN (1, 2)) EXCEPT ALL (SELECT t.k, t.a, t.b FROM top t WHERE t.b IS NULL AND t.k IN (1, 2)));
```
Before reporting: search the pgsql-bugs archive and `git log --grep` on master; reduce by hand; confirm on REL_19_STABLE/master.

## candidate_new - plancat - hunt_pg3_plancat_r1

* kind: tlp_diff in config `tlp_where_own`; signature: `tlp_diff@tlp_where_own: select i from i as i where ( i is null and i in ( N , N ) is null`
* detail: tlp_where_own p=t.b IS NULL AND t.k IN (1, 2): whole 3017 rows, partitions 3011 rows; e.g. ["('1', '-1', '-2', None)", "('1', '-1', '0', None)"]
```sql
SET constraint_exclusion = on;
CREATE TABLE top (k int NOT NULL, a int, c int, b int GENERATED ALWAYS AS (CASE WHEN a > 0 THEN a END) VIRTUAL NOT NULL, CONSTRAINT top_b_chk CHECK (b >= 0)) PARTITION BY LIST (k);
CREATE TABLE p1 PARTITION OF top FOR VALUES IN (1, 2) PARTITION BY LIST (k);
CREATE TABLE p1_1 PARTITION OF p1 (b GENERATED ALWAYS AS (abs(coalesce(a, 7)) + 1) VIRTUAL) FOR VALUES IN (1);
CREATE TABLE p1_2 PARTITION OF p1 FOR VALUES IN (2);
CREATE TABLE p2 PARTITION OF top FOR VALUES IN (3);
INSERT INTO top (k, a, c) VALUES (1, -1, -2), (1, 0, 0), (1, 0, NULL), (1, 0, NULL), (1, -1, 0), (1, 10, 0), (1, -5, 3), (2, 46, 5), (2, 15, 1), (2, 12, 5), (2, 25, NULL), (2, 17, NULL), (2, 22, 5), (2, 13, NULL), (3, 11, NULL), (3, 17, NULL), (3, 24, NULL);
INSERT INTO top (k, a, c) SELECT 2, g, g % 7 FROM generate_series(1, 3000) g;
CREATE TABLE o (k int, w int);
INSERT INTO o SELECT (g % 4), g FROM generate_series(1, 40) g;
INSERT INTO o VALUES (NULL, -1), (1, NULL);
CREATE TABLE e (k int NOT NULL, z int);
ANALYZE top;
ANALYZE o;
ANALYZE e;
SELECT t.k, t.a, t.c, t.b FROM top AS t;
SELECT t.k, t.a, t.c, t.b FROM top AS t WHERE (t.b IS NULL AND t.k IN (1, 2));
SELECT t.k, t.a, t.c, t.b FROM top AS t WHERE NOT (t.b IS NULL AND t.k IN (1, 2));
SELECT t.k, t.a, t.c, t.b FROM top AS t WHERE ((t.b IS NULL AND t.k IN (1, 2))) IS NULL;
```
Before reporting: search the pgsql-bugs archive and `git log --grep` on master; reduce by hand; confirm on REL_19_STABLE/master.

## candidate_new - plancat - hunt_pg3_plancat_r1

* kind: norec_diff in config `norec`; signature: `norec_diff@norec: select sum ( case when i is null and i in ( N , N ) then N else N end ) from i as i`
* detail: norec p=t.b IS NULL AND t.k IN (1, 2): count 0 vs sum(case) 6
```sql
SET constraint_exclusion = on;
CREATE TABLE top (k int NOT NULL, a int, c int, b int GENERATED ALWAYS AS (CASE WHEN a > 0 THEN a END) VIRTUAL NOT NULL, CONSTRAINT top_b_chk CHECK (b >= 0)) PARTITION BY LIST (k);
CREATE TABLE p1 PARTITION OF top FOR VALUES IN (1, 2) PARTITION BY LIST (k);
CREATE TABLE p1_1 PARTITION OF p1 (b GENERATED ALWAYS AS (abs(coalesce(a, 7)) + 1) VIRTUAL) FOR VALUES IN (1);
CREATE TABLE p1_2 PARTITION OF p1 FOR VALUES IN (2);
CREATE TABLE p2 PARTITION OF top FOR VALUES IN (3);
INSERT INTO top (k, a, c) VALUES (1, -1, -2), (1, 0, 0), (1, 0, NULL), (1, 0, NULL), (1, -1, 0), (1, 10, 0), (1, -5, 3), (2, 46, 5), (2, 15, 1), (2, 12, 5), (2, 25, NULL), (2, 17, NULL), (2, 22, 5), (2, 13, NULL), (3, 11, NULL), (3, 17, NULL), (3, 24, NULL);
INSERT INTO top (k, a, c) SELECT 2, g, g % 7 FROM generate_series(1, 3000) g;
CREATE TABLE o (k int, w int);
INSERT INTO o SELECT (g % 4), g FROM generate_series(1, 40) g;
INSERT INTO o VALUES (NULL, -1), (1, NULL);
CREATE TABLE e (k int NOT NULL, z int);
ANALYZE top;
ANALYZE o;
ANALYZE e;
SELECT COUNT(*) FROM top AS t WHERE t.b IS NULL AND t.k IN (1, 2);
SELECT SUM(CASE WHEN t.b IS NULL AND t.k IN (1, 2) THEN 1 ELSE 0 END) FROM top AS t;
```
Before reporting: search the pgsql-bugs archive and `git log --grep` on master; reduce by hand; confirm on REL_19_STABLE/master.

## candidate_new - plancat - hunt_pg3_plancat_r1

* kind: self_check in config `default`; signature: `self_check@default: ( select i from i where i is null ) except all ( with i as materialized ( select i from i ) select i from i where i is null ) union all ( with i as materialized`
* detail: 6 rows, expected none: ["('1', '-1', None)", "('1', '-1', None)"]
```sql
SET constraint_exclusion = on;
CREATE TABLE top (k int NOT NULL, a int, c int, b int GENERATED ALWAYS AS (CASE WHEN a > 0 THEN a END) VIRTUAL NOT NULL, CONSTRAINT top_b_chk CHECK (b >= 0)) PARTITION BY LIST (k);
CREATE TABLE p1 PARTITION OF top FOR VALUES IN (1, 2) PARTITION BY LIST (k);
CREATE TABLE p1_1 PARTITION OF p1 (b GENERATED ALWAYS AS (abs(coalesce(a, 7)) + 1) VIRTUAL) FOR VALUES IN (1);
CREATE TABLE p1_2 PARTITION OF p1 FOR VALUES IN (2);
CREATE TABLE p2 PARTITION OF top FOR VALUES IN (3);
INSERT INTO top (k, a, c) VALUES (1, -1, -2), (1, 0, 0), (1, 0, NULL), (1, 0, NULL), (1, -1, 0), (1, 10, 0), (1, -5, 3), (2, 46, 5), (2, 15, 1), (2, 12, 5), (2, 25, NULL), (2, 17, NULL), (2, 22, 5), (2, 13, NULL), (3, 11, NULL), (3, 17, NULL), (3, 24, NULL);
INSERT INTO top (k, a, c) SELECT 2, g, g % 7 FROM generate_series(1, 3000) g;
CREATE TABLE o (k int, w int);
INSERT INTO o SELECT (g % 4), g FROM generate_series(1, 40) g;
INSERT INTO o VALUES (NULL, -1), (1, NULL);
CREATE TABLE e (k int NOT NULL, z int);
ANALYZE top;
ANALYZE o;
ANALYZE e;
((SELECT t.k, t.a, t.b FROM p1 t WHERE t.b IS NULL) EXCEPT ALL (WITH m AS MATERIALIZED (SELECT k, a, b FROM p1) SELECT t.k, t.a, t.b FROM m t WHERE t.b IS NULL)) UNION ALL ((WITH m AS MATERIALIZED (SELECT k, a, b FROM p1) SELECT t.k, t.a, t.b FROM m t WHERE t.b IS NULL) EXCEPT ALL (SELECT t.k, t.a, t.b FROM p1 t WHERE t.b IS NULL));
```
Before reporting: search the pgsql-bugs archive and `git log --grep` on master; reduce by hand; confirm on REL_19_STABLE/master.

## candidate_new - plancat - hunt_pg3_plancat_r1

* kind: self_check in config `parallel`; signature: `self_check@parallel: ( select i from i where i is null ) except all ( with i as materialized ( select i from i ) select i from i where i is null ) union all ( with i as materialized`
* detail: 6 rows, expected none: ["('1', '-1', None)", "('1', '-1', None)"]
```sql
SET debug_parallel_query = on;
SET parallel_setup_cost = 0;
SET parallel_tuple_cost = 0;
SET min_parallel_table_scan_size = 0;
SET min_parallel_index_scan_size = 0;
SET max_parallel_workers_per_gather = 2;
SET constraint_exclusion = on;
CREATE TABLE top (k int NOT NULL, a int, c int, b int GENERATED ALWAYS AS (CASE WHEN a > 0 THEN a END) VIRTUAL NOT NULL, CONSTRAINT top_b_chk CHECK (b >= 0)) PARTITION BY LIST (k);
CREATE TABLE p1 PARTITION OF top FOR VALUES IN (1, 2) PARTITION BY LIST (k);
CREATE TABLE p1_1 PARTITION OF p1 (b GENERATED ALWAYS AS (abs(coalesce(a, 7)) + 1) VIRTUAL) FOR VALUES IN (1);
CREATE TABLE p1_2 PARTITION OF p1 FOR VALUES IN (2);
CREATE TABLE p2 PARTITION OF top FOR VALUES IN (3);
INSERT INTO top (k, a, c) VALUES (1, -1, -2), (1, 0, 0), (1, 0, NULL), (1, 0, NULL), (1, -1, 0), (1, 10, 0), (1, -5, 3), (2, 46, 5), (2, 15, 1), (2, 12, 5), (2, 25, NULL), (2, 17, NULL), (2, 22, 5), (2, 13, NULL), (3, 11, NULL), (3, 17, NULL), (3, 24, NULL);
INSERT INTO top (k, a, c) SELECT 2, g, g % 7 FROM generate_series(1, 3000) g;
CREATE TABLE o (k int, w int);
INSERT INTO o SELECT (g % 4), g FROM generate_series(1, 40) g;
INSERT INTO o VALUES (NULL, -1), (1, NULL);
CREATE TABLE e (k int NOT NULL, z int);
ANALYZE top;
ANALYZE o;
ANALYZE e;
((SELECT t.k, t.a, t.b FROM p1 t WHERE t.b IS NULL) EXCEPT ALL (WITH m AS MATERIALIZED (SELECT k, a, b FROM p1) SELECT t.k, t.a, t.b FROM m t WHERE t.b IS NULL)) UNION ALL ((WITH m AS MATERIALIZED (SELECT k, a, b FROM p1) SELECT t.k, t.a, t.b FROM m t WHERE t.b IS NULL) EXCEPT ALL (SELECT t.k, t.a, t.b FROM p1 t WHERE t.b IS NULL));
```
Before reporting: search the pgsql-bugs archive and `git log --grep` on master; reduce by hand; confirm on REL_19_STABLE/master.

## candidate_new - prepunion - hunt_pg3_prepunion_r1

* kind: self_check in config `default`; signature: `self_check@default: ( select ( i ) : numeric as i , ( i ) : text ) collate " i " as i from ( select ( i % N ) as i , null : text as i from i where false ) except all ( select i as `
* detail: 1 rows, expected none: ["(None, 'ǅ')"]
```sql
CREATE TABLE t1 (id int PRIMARY KEY, a int, b bigint NOT NULL, s text, c text COLLATE "C");
CREATE TABLE t2 (id int PRIMARY KEY, a int, b bigint, s text, c text COLLATE "C");
CREATE TABLE t3 (id int PRIMARY KEY, a int, b bigint, s text, c text COLLATE "C");
INSERT INTO t1 SELECT i, CASE WHEN i % 13 = 0 THEN NULL ELSE i % 97 END, (i % 50)::bigint, CASE WHEN i % 17 = 0 THEN NULL ELSE (ARRAY['a', 'B', 'b', 'A', 'ab', 'aB', 'Ab', '_x', ' a', 'Z', '', 'k', 'a b', 'ba']::text[])[1 + i % 14] END, CASE WHEN i % 19 = 0 THEN NULL ELSE (ARRAY['a', 'B', 'b', 'A', 'ab', 'aB', 'Ab', '_x', ' a', 'Z', '', 'k', 'a b', 'ba']::text[])[1 + (i * 7) % 14] END FROM generate_series(1, 5000) i;
INSERT INTO t2 SELECT i, CASE WHEN i % 7 = 0 THEN NULL ELSE i % 31 END, CASE WHEN i % 11 = 0 THEN NULL ELSE (i % 17)::bigint END, (ARRAY['a', 'B', 'b', 'A', 'ab', 'aB', 'Ab', '_x', ' a', 'Z', '', 'k', 'a b', 'ba']::text[])[1 + (i * 3) % 14], CASE WHEN i % 5 = 0 THEN NULL ELSE (ARRAY['a', 'B', 'b', 'A', 'ab', 'aB', 'Ab', '_x', ' a', 'Z', '', 'k', 'a b', 'ba']::text[])[1 + (i * 3) % 14] END FROM generate_series(1, 300) i;
INSERT INTO t3 SELECT i, CASE WHEN i % 4 = 0 THEN NULL ELSE i % 9 END, (i % 5)::bigint, (ARRAY['a', 'B', 'b', 'A', 'ab', 'aB', 'Ab', '_x', ' a', 'Z', '', 'k', 'a b', 'ba']::text[])[1 + (i * 5) % 14], (ARRAY['a', 'B', 'b', 'A', 'ab', 'aB', 'Ab', '_x', ' a', 'Z', '', 'k', 'a b', 'ba']::text[])[1 + i % 14] FROM generate_series(1, 6) i;
INSERT INTO t1 VALUES (100001, ((-2147483648)::integer)::int, COALESCE(((-9223372036854775808)::bigint)::bigint, 0), ('')::text, ('')::text), (100002, ((-2147483647)::integer)::int, COALESCE(((-9223372036854775807)::bigint)::bigint, 0), ('a')::text, ('a')::text), (100003, (2147483646::integer)::int, COALESCE((9223372036854775806::bigint)::bigint, 0), ('A')::text, ('A')::text), (100004, (2147483647::integer)::int, COALESCE((9223372036854775807::bigint)::bigint, 0), (' ')::text, (' ')::text), (100005, (0::integer)::int, COALESCE((0::bigint)::bigint, 0), ('a ')::text, ('a ')::text), (100006, (1::integer)::int, COALESCE((1::bigint)::bigint, 0), ('%')::text, ('%')::text), (100007, ((-1)::integer)::int, COALESCE(((-1)::bigint)::bigint, 0), ('_')::text, ('_')::text), (100008, ((-2147483648)::integer)::int, COALESCE(((-9223372036854775808)::bigint)::bigint, 0), ('\')::text, ('\')::text), (100009, ((-2147483647)::integer)::int, COALESCE(((-9223372036854775807)::bigint)::bigint, 0), (E'\n')::text, (E'\n')::text), (100010, (2147483646::integer)::int, COALESCE((9223372036854775806::bigint)::bigint, 0), ('ß')::text, ('ß')::text), (100011, (2147483647::integer)::int, COALESCE((9223372036854775807::bigint)::bigint, 0), ('ǅ')::text, ('ǅ')::text), (100012, (0::integer)::int, COALESCE((0::bigint)::bigint, 0), (repeat('x', 3000))::text, (repeat('x', 3000))::text);
INSERT INTO t2 VALUES (100001, ((-2147483648)::integer)::int, ((-9223372036854775808)::bigint)::bigint, ('')::text, ('')::text), (100002, ((-2147483647)::integer)::int, ((-9223372036854775807)::bigint)::bigint, ('a')::text, ('a')::text), (100003, (2147483646::integer)::int, (9223372036854775806::bigint)::bigint, ('A')::text, ('A')::text), (100004, (2147483647::integer)::int, (9223372036854775807::bigint)::bigint, (' ')::text, (' ')::text), (100005, (0::integer)::int, (0::bigint)::bigint, ('a ')::text, ('a ')::text), (100006, (1::integer)::int, (1::bigint)::bigint, ('%')::text, ('%')::text), (100007, ((-1)::integer)::int, ((-1)::bigint)::bigint, ('_')::text, ('_')::text), (100008, ((-2147483648)::integer)::int, ((-9223372036854775808)::bigint)::bigint, ('\')::text, ('\')::text), (100009, ((-2147483647)::integer)::int, ((-9223372036854775807)::bigint)::bigint, (E'\n')::text, (E'\n')::text), (100010, (2147483646::integer)::int, (9223372036854775806::bigint)::bigint, ('ß')::text, ('ß')::text), (100011, (2147483647::integer)::int, (9223372036854775807::bigint)::bigint, ('ǅ')::text, ('ǅ')::text), (100012, (0::integer)::int, (0::bigint)::bigint, (repeat('x', 3000))::text, (repeat('x
```
Before reporting: search the pgsql-bugs archive and `git log --grep` on master; reduce by hand; confirm on REL_19_STABLE/master.

## candidate_new - prepunion - hunt_pg3_prepunion_r1

* kind: self_check in config `parallel`; signature: `self_check@parallel: ( select ( i ) : numeric as i , ( i ) : text ) collate " i " as i from ( select ( i % N ) as i , null : text as i from i where false ) except all ( select i as `
* detail: 1 rows, expected none: ["(None, 'ǅ')"]
```sql
SET debug_parallel_query = on;
SET parallel_setup_cost = 0;
SET parallel_tuple_cost = 0;
SET min_parallel_table_scan_size = 0;
SET min_parallel_index_scan_size = 0;
SET max_parallel_workers_per_gather = 2;
CREATE TABLE t1 (id int PRIMARY KEY, a int, b bigint NOT NULL, s text, c text COLLATE "C");
CREATE TABLE t2 (id int PRIMARY KEY, a int, b bigint, s text, c text COLLATE "C");
CREATE TABLE t3 (id int PRIMARY KEY, a int, b bigint, s text, c text COLLATE "C");
INSERT INTO t1 SELECT i, CASE WHEN i % 13 = 0 THEN NULL ELSE i % 97 END, (i % 50)::bigint, CASE WHEN i % 17 = 0 THEN NULL ELSE (ARRAY['a', 'B', 'b', 'A', 'ab', 'aB', 'Ab', '_x', ' a', 'Z', '', 'k', 'a b', 'ba']::text[])[1 + i % 14] END, CASE WHEN i % 19 = 0 THEN NULL ELSE (ARRAY['a', 'B', 'b', 'A', 'ab', 'aB', 'Ab', '_x', ' a', 'Z', '', 'k', 'a b', 'ba']::text[])[1 + (i * 7) % 14] END FROM generate_series(1, 5000) i;
INSERT INTO t2 SELECT i, CASE WHEN i % 7 = 0 THEN NULL ELSE i % 31 END, CASE WHEN i % 11 = 0 THEN NULL ELSE (i % 17)::bigint END, (ARRAY['a', 'B', 'b', 'A', 'ab', 'aB', 'Ab', '_x', ' a', 'Z', '', 'k', 'a b', 'ba']::text[])[1 + (i * 3) % 14], CASE WHEN i % 5 = 0 THEN NULL ELSE (ARRAY['a', 'B', 'b', 'A', 'ab', 'aB', 'Ab', '_x', ' a', 'Z', '', 'k', 'a b', 'ba']::text[])[1 + (i * 3) % 14] END FROM generate_series(1, 300) i;
INSERT INTO t3 SELECT i, CASE WHEN i % 4 = 0 THEN NULL ELSE i % 9 END, (i % 5)::bigint, (ARRAY['a', 'B', 'b', 'A', 'ab', 'aB', 'Ab', '_x', ' a', 'Z', '', 'k', 'a b', 'ba']::text[])[1 + (i * 5) % 14], (ARRAY['a', 'B', 'b', 'A', 'ab', 'aB', 'Ab', '_x', ' a', 'Z', '', 'k', 'a b', 'ba']::text[])[1 + i % 14] FROM generate_series(1, 6) i;
INSERT INTO t1 VALUES (100001, ((-2147483648)::integer)::int, COALESCE(((-9223372036854775808)::bigint)::bigint, 0), ('')::text, ('')::text), (100002, ((-2147483647)::integer)::int, COALESCE(((-9223372036854775807)::bigint)::bigint, 0), ('a')::text, ('a')::text), (100003, (2147483646::integer)::int, COALESCE((9223372036854775806::bigint)::bigint, 0), ('A')::text, ('A')::text), (100004, (2147483647::integer)::int, COALESCE((9223372036854775807::bigint)::bigint, 0), (' ')::text, (' ')::text), (100005, (0::integer)::int, COALESCE((0::bigint)::bigint, 0), ('a ')::text, ('a ')::text), (100006, (1::integer)::int, COALESCE((1::bigint)::bigint, 0), ('%')::text, ('%')::text), (100007, ((-1)::integer)::int, COALESCE(((-1)::bigint)::bigint, 0), ('_')::text, ('_')::text), (100008, ((-2147483648)::integer)::int, COALESCE(((-9223372036854775808)::bigint)::bigint, 0), ('\')::text, ('\')::text), (100009, ((-2147483647)::integer)::int, COALESCE(((-9223372036854775807)::bigint)::bigint, 0), (E'\n')::text, (E'\n')::text), (100010, (2147483646::integer)::int, COALESCE((9223372036854775806::bigint)::bigint, 0), ('ß')::text, ('ß')::text), (100011, (2147483647::integer)::int, COALESCE((9223372036854775807::bigint)::bigint, 0), ('ǅ')::text, ('ǅ')::text), (100012, (0::integer)::int, COALESCE((0::bigint)::bigint, 0), (repeat('x', 3000))::text, (repeat('x', 3000))::text);
INSERT INTO t2 VALUES (100001, ((-2147483648)::integer)::int, ((-9223372036854775808)::bigint)::bigint, ('')::text, ('')::text), (100002, ((-2147483647)::integer)::int, ((-9223372036854775807)::bigint)::bigint, ('a')::text, ('a')::text), (100003, (2147483646::integer)::int, (9223372036854775806::bigint)::bigint, ('A')::text, ('A')::text), (100004, (2147483647::integer)::int, (9223372036854775807::bigint)::bigint, (' ')::text, (' ')::text), (100005, (0::integer)::int, (0::bigint)::bigint, ('a ')::text, ('a ')::text), (100006, (1::integer)::int, (1::bigint)::bigint, ('%')::text, ('%')::text), (100007, ((-1)::integer)::int, ((-1)::bigint)::bigint, ('_')::text, ('_')::text), (100008, ((-2147483648)::integer)::int, ((-9223372036854775808)::bigint)::bigint, ('\')::text, ('\')::text), (100009, ((-2147483647)::integer)::int, ((-9223372036854775807)::bigint)::bigint, (E'\n')::text, (E'\n')::text), (100010, (2147483646::integer)::int, (9223372036854775806::bigint)::bigint, ('ß')::tex
```
Before reporting: search the pgsql-bugs archive and `git log --grep` on master; reduce by hand; confirm on REL_19_STABLE/master.

## candidate_new - prepunion - hunt_pg3_prepunion_r3_scale

* kind: config_diff in config `parallel`; signature: `config_diff@parallel: ( select i as i , ( coalesce ( i ) collate " i " as i from i inner join i on i = i where i is distinct from N ) union ( select ( i % N ) as i , ( lower ( i ) co`
* detail: default 34 rows ["('0', 'Z  ')", "('0', 'a')"] | parallel 34 rows ["('0', 'Z  ')", "('0', 'a')"]
* with the config: [['ok', ["('0', 'Z  ')", "('0', 'a')", "('0', 'ß')", "('0', None)", "('1', '')", "('1', 'b')", "('1', None)", "('11', 'é  ')", "('12', 'ab ')", "('13', 'Z')", "('14', 'Z  ')", "('16', 'a  ')", "('17', 'B  ')", "('18', 'é  ')", "('19', 'ab ')", "('1E+1', 'B  ')", "('2', 'a  ')", "('2', 'ab')", "('2',
* without:         [['ok', ["('0', 'Z  ')", "('0', 'a')", "('0', 'ß')", "('0', None)", "('1', '')", "('1', 'b  ')", "('1', None)", "('11', 'é  ')", "('12', 'ab ')", "('13', 'Z')", "('14', 'Z  ')", "('16', 'a  ')", "('17', 'B  ')", "('18', 'é  ')", "('19', 'ab ')", "('1E+1', 'B  ')", "('2', 'a  ')", "('2', 'ab')", "('2
```sql
SET debug_parallel_query = on;
SET parallel_setup_cost = 0;
SET parallel_tuple_cost = 0;
SET min_parallel_table_scan_size = 0;
SET min_parallel_index_scan_size = 0;
SET max_parallel_workers_per_gather = 2;
CREATE TABLE t1 (id int PRIMARY KEY, a int, b text, c int NOT NULL, n numeric);
INSERT INTO t1 SELECT g, CASE WHEN g % 11 = 0 THEN NULL ELSE g % 97 END, CASE WHEN g % 13 = 0 THEN NULL ELSE (ARRAY['a', 'B', 'é', 'Z', 'ǅ', 'ß', '', 'ab', 'b', 'A'])[1 + g % 10] || CASE WHEN g % 3 = 0 THEN '' ELSE (g % 4)::text END END, g % 7, (g % 50)::numeric FROM generate_series(1, 5000) g;
INSERT INTO t1 SELECT id + 50000, a, b, c, n FROM t1 WHERE id <= 40;
CREATE TABLE t2 (id int PRIMARY KEY, a bigint, b varchar(8), c int NOT NULL, n numeric(12,0));
INSERT INTO t2 SELECT g, CASE WHEN g % 19 = 0 THEN NULL ELSE (g % 120) - 10 END, CASE WHEN g % 17 = 0 THEN NULL ELSE (ARRAY['B', 'a', 'Ä', 'z', 'ǆ', 'é', 'ab', 'AB'])[1 + g % 8] || (g % 3)::text END, g % 5, (g % 40)::numeric FROM generate_series(1, 3000) g;
CREATE TABLE t3 (id int PRIMARY KEY, a smallint UNIQUE, b char(3), c int NOT NULL, n numeric);
INSERT INTO t3 SELECT g, CASE WHEN g % 10 = 0 THEN NULL ELSE g - 5 END, CASE WHEN g % 9 = 0 THEN NULL ELSE (ARRAY['a', 'B', 'é', 'ab', 'abc', 'Z', 'b'])[1 + g % 7] END, g % 6, g::numeric FROM generate_series(1, 30) g;
CREATE TABLE te (id int PRIMARY KEY, a int, b text, c int NOT NULL, n numeric);
CREATE TABLE pt (id int, a int NOT NULL, b text, c int NOT NULL, n numeric) PARTITION BY RANGE (a);
CREATE TABLE pt1 PARTITION OF pt FOR VALUES FROM (0) TO (1000);
CREATE TABLE pt2 PARTITION OF pt FOR VALUES FROM (1000) TO (2000);
INSERT INTO pt SELECT g, g % 2000, CASE WHEN g % 7 = 0 THEN NULL ELSE (ARRAY['a', 'B', 'é', 'Z', 'ǅ', 'ß', '', 'ab', 'b', 'A'])[1 + g % 10] END, g % 5, (g % 30)::numeric FROM generate_series(1, 3000) g;
INSERT INTO t1 VALUES (100000, 2147483646, 'é0', 0, NULL);
INSERT INTO t1 VALUES (100001, 2147483647, 'é1', 1, NULL);
INSERT INTO t1 VALUES (100002, 0, 'é2', 2, NULL);
INSERT INTO t1 VALUES (100003, 1, 'é3', 3, NULL);
INSERT INTO t2 VALUES (100000, 9223372036854775806, 'Z0', 0, NULL);
INSERT INTO t2 VALUES (100001, 9223372036854775807, 'Z1', 1, NULL);
INSERT INTO t2 VALUES (100002, 0, 'Z2', 2, NULL);
INSERT INTO t2 VALUES (100003, 1, 'Z3', 3, NULL);
INSERT INTO t3 VALUES (1000, 32766, 'ab', 0, NULL);
INSERT INTO t3 VALUES (1001, 32767, 'ab', 1, NULL);
INSERT INTO t1 VALUES (200000, 0, 'A', 1, 1);
INSERT INTO t1 VALUES (200001, 1, 'a ', 1, 1);
INSERT INTO t1 VALUES (200002, 2, '\', 1, 1);
CREATE INDEX t1_ab ON t1 (a, b);
CREATE INDEX t1_b ON t1 (b);
CREATE INDEX t2_a ON t2 (a);
CREATE INDEX t2_ba ON t2 (b, a);
CREATE INDEX pt_a ON pt (a);
ANALYZE t1;
ANALYZE t2;
ANALYZE t3;
ANALYZE te;
ANALYZE pt;
(((SELECT o.a AS a, (coalesce(i.b, o.b)) COLLATE "C" AS b FROM pt o INNER JOIN t3 i ON o.a = i.a WHERE i.c IS DISTINCT FROM 2) UNION (SELECT (x.a % 5) AS a, (lower(x.b)) COLLATE "C" AS b FROM pt x WHERE x.a IS NOT NULL)) UNION ALL (SELECT x.n AS a, (coalesce(x.b, '~')) COLLATE "C" AS b FROM t2 x WHERE false));
```
Before reporting: search the pgsql-bugs archive and `git log --grep` on master; reduce by hand; confirm on REL_19_STABLE/master.

## candidate_new - prepunion - hunt_pg3_prepunion_r3_scale

* kind: config_diff in config `parallel`; signature: `config_diff@parallel: ( select i . n as i , coalesce ( i ) as i from i left join i on i = i where true ) except ( select i as i from i left join i on i = i where i is null ) except a`
* detail: default 134 rows ["('0', 'B  ')", "('0', 'a  ')"] | parallel 134 rows ["('0', 'B  ')", "('0', 'a')"]
* with the config: [['ok', ["('0', 'B  ')", "('0', 'a')", "('1', 'B')", "('1', 'abc')", "('1', 'b  ')", "('1', 'é  ')", "('11', 'B')", "('11', 'Z  ')", "('11', 'a  ')", "('11', 'abc')", "('11', 'é  ')", "('11', None)", "('12', 'B  ')", "('12', 'Z  ')", "('12', 'ab ')", "('12', 'é')", "('12', None)", "('13', 'Z')", "('
* without:         [['ok', ["('0', 'B  ')", "('0', 'a  ')", "('1', 'B')", "('1', 'abc')", "('1', 'b  ')", "('1', 'é  ')", "('11', 'B')", "('11', 'Z  ')", "('11', 'a  ')", "('11', 'abc')", "('11', 'é  ')", "('11', None)", "('12', 'B  ')", "('12', 'Z  ')", "('12', 'ab ')", "('12', 'é')", "('12', None)", "('13', 'Z')", "
```sql
SET debug_parallel_query = on;
SET parallel_setup_cost = 0;
SET parallel_tuple_cost = 0;
SET min_parallel_table_scan_size = 0;
SET min_parallel_index_scan_size = 0;
SET max_parallel_workers_per_gather = 2;
CREATE TABLE t1 (id int PRIMARY KEY, a int, b text, c int NOT NULL, n numeric);
INSERT INTO t1 SELECT g, CASE WHEN g % 11 = 0 THEN NULL ELSE g % 97 END, CASE WHEN g % 13 = 0 THEN NULL ELSE (ARRAY['a', 'B', 'é', 'Z', 'ǅ', 'ß', '', 'ab', 'b', 'A'])[1 + g % 10] || CASE WHEN g % 3 = 0 THEN '' ELSE (g % 4)::text END END, g % 7, (g % 50)::numeric FROM generate_series(1, 2000) g;
INSERT INTO t1 SELECT id + 50000, a, b, c, n FROM t1 WHERE id <= 40;
CREATE TABLE t2 (id int PRIMARY KEY, a bigint, b varchar(8), c int NOT NULL, n numeric(12,0));
INSERT INTO t2 SELECT g, CASE WHEN g % 19 = 0 THEN NULL ELSE (g % 120) - 10 END, CASE WHEN g % 17 = 0 THEN NULL ELSE (ARRAY['B', 'a', 'Ä', 'z', 'ǆ', 'é', 'ab', 'AB'])[1 + g % 8] || (g % 3)::text END, g % 5, (g % 40)::numeric FROM generate_series(1, 3000) g;
CREATE TABLE t3 (id int PRIMARY KEY, a smallint UNIQUE, b char(3), c int NOT NULL, n numeric);
INSERT INTO t3 SELECT g, CASE WHEN g % 10 = 0 THEN NULL ELSE g - 5 END, CASE WHEN g % 9 = 0 THEN NULL ELSE (ARRAY['a', 'B', 'é', 'ab', 'abc', 'Z', 'b'])[1 + g % 7] END, g % 6, g::numeric FROM generate_series(1, 60) g;
CREATE TABLE te (id int PRIMARY KEY, a int, b text, c int NOT NULL, n numeric);
CREATE TABLE pt (id int, a int NOT NULL, b text, c int NOT NULL, n numeric) PARTITION BY RANGE (a);
CREATE TABLE pt1 PARTITION OF pt FOR VALUES FROM (0) TO (1000);
CREATE TABLE pt2 PARTITION OF pt FOR VALUES FROM (1000) TO (2000);
INSERT INTO pt SELECT g, g % 2000, CASE WHEN g % 7 = 0 THEN NULL ELSE (ARRAY['a', 'B', 'é', 'Z', 'ǅ', 'ß', '', 'ab', 'b', 'A'])[1 + g % 10] END, g % 5, (g % 30)::numeric FROM generate_series(1, 3000) g;
INSERT INTO t1 VALUES (100000, 2147483646, 'é0', 0, NULL);
INSERT INTO t1 VALUES (100001, 2147483647, 'é1', 1, NULL);
INSERT INTO t1 VALUES (100002, 0, 'é2', 2, NULL);
INSERT INTO t1 VALUES (100003, 1, 'é3', 3, NULL);
INSERT INTO t2 VALUES (100000, 9223372036854775806, 'Z0', 0, NULL);
INSERT INTO t2 VALUES (100001, 9223372036854775807, 'Z1', 1, NULL);
INSERT INTO t2 VALUES (100002, 0, 'Z2', 2, NULL);
INSERT INTO t2 VALUES (100003, 1, 'Z3', 3, NULL);
INSERT INTO t3 VALUES (1000, 32766, 'ab', 0, NULL);
INSERT INTO t3 VALUES (1001, 32767, 'ab', 1, NULL);
INSERT INTO t1 VALUES (200000, 0, 'ǅ', 1, 1);
INSERT INTO t1 VALUES (200001, 1, '%', 1, 1);
INSERT INTO t1 VALUES (200002, 2, 'a', 1, 1);
CREATE INDEX t1_ab ON t1 (a, b);
CREATE INDEX t1_b ON t1 (b);
CREATE INDEX t2_a ON t2 (a);
CREATE INDEX t2_ba ON t2 (b, a);
CREATE INDEX pt_a ON pt (a);
ANALYZE t1;
ANALYZE t2;
ANALYZE t3;
ANALYZE te;
ANALYZE pt;
(((SELECT o.n AS a, coalesce(i.b, o.b) AS b FROM pt o LEFT JOIN t3 i ON o.a = i.a WHERE true) EXCEPT (SELECT i.a AS a, i.b AS b FROM t2 o LEFT JOIN t3 i ON o.a = i.a WHERE i.c IS NULL)) EXCEPT ALL (SELECT (x.a % 5) AS a, (CASE WHEN x.a > 20 THEN x.b END) COLLATE "C" AS b FROM t2 x WHERE x.c <> 0 ORDER BY 2 DESC));
```
Before reporting: search the pgsql-bugs archive and `git log --grep` on master; reduce by hand; confirm on REL_19_STABLE/master.

## candidate_new - prepunion - hunt_pg3_prepunion_r3_scale

* kind: tlp_diff in config `tlp_wrap`; signature: `tlp_diff@tlp_wrap: select * from ( select distinct s . i from ( select coalesce ( i , - N ) as i , max ( i ) as i from i where case when i > N then i < N else i is not null end gr`
* detail: tlp_wrap p=(s.c0 >= CAST('Z  ' AS character)): whole 8 rows, partitions 8 rows; e.g. ["('a  ',)", "('a',)"]
```sql
CREATE TABLE t1 (id int PRIMARY KEY, a int, b text, c int NOT NULL, n numeric);
INSERT INTO t1 SELECT g, CASE WHEN g % 11 = 0 THEN NULL ELSE g % 97 END, CASE WHEN g % 13 = 0 THEN NULL ELSE (ARRAY['a', 'B', 'é', 'Z', 'ǅ', 'ß', '', 'ab', 'b', 'A'])[1 + g % 10] || CASE WHEN g % 3 = 0 THEN '' ELSE (g % 4)::text END END, g % 7, (g % 50)::numeric FROM generate_series(1, 5000) g;
INSERT INTO t1 SELECT id + 50000, a, b, c, n FROM t1 WHERE id <= 40;
CREATE TABLE t2 (id int PRIMARY KEY, a bigint, b varchar(8), c int NOT NULL, n numeric(12,0));
INSERT INTO t2 SELECT g, CASE WHEN g % 19 = 0 THEN NULL ELSE (g % 120) - 10 END, CASE WHEN g % 17 = 0 THEN NULL ELSE (ARRAY['B', 'a', 'Ä', 'z', 'ǆ', 'é', 'ab', 'AB'])[1 + g % 8] || (g % 3)::text END, g % 5, (g % 40)::numeric FROM generate_series(1, 3000) g;
CREATE TABLE t3 (id int PRIMARY KEY, a smallint UNIQUE, b char(3), c int NOT NULL, n numeric);
INSERT INTO t3 SELECT g, CASE WHEN g % 10 = 0 THEN NULL ELSE g - 5 END, CASE WHEN g % 9 = 0 THEN NULL ELSE (ARRAY['a', 'B', 'é', 'ab', 'abc', 'Z', 'b'])[1 + g % 7] END, g % 6, g::numeric FROM generate_series(1, 30) g;
CREATE TABLE te (id int PRIMARY KEY, a int, b text, c int NOT NULL, n numeric);
CREATE TABLE pt (id int, a int NOT NULL, b text, c int NOT NULL, n numeric) PARTITION BY RANGE (a);
CREATE TABLE pt1 PARTITION OF pt FOR VALUES FROM (0) TO (1000);
CREATE TABLE pt2 PARTITION OF pt FOR VALUES FROM (1000) TO (2000);
INSERT INTO pt SELECT g, g % 2000, CASE WHEN g % 7 = 0 THEN NULL ELSE (ARRAY['a', 'B', 'é', 'Z', 'ǅ', 'ß', '', 'ab', 'b', 'A'])[1 + g % 10] END, g % 5, (g % 30)::numeric FROM generate_series(1, 3000) g;
INSERT INTO t1 VALUES (100000, 2147483646, 'é0', 0, NULL);
INSERT INTO t1 VALUES (100001, 2147483647, 'é1', 1, NULL);
INSERT INTO t1 VALUES (100002, 0, 'é2', 2, NULL);
INSERT INTO t1 VALUES (100003, 1, 'é3', 3, NULL);
INSERT INTO t2 VALUES (100000, 9223372036854775806, 'Z0', 0, NULL);
INSERT INTO t2 VALUES (100001, 9223372036854775807, 'Z1', 1, NULL);
INSERT INTO t2 VALUES (100002, 0, 'Z2', 2, NULL);
INSERT INTO t2 VALUES (100003, 1, 'Z3', 3, NULL);
INSERT INTO t3 VALUES (1000, 32766, 'ab', 0, NULL);
INSERT INTO t3 VALUES (1001, 32767, 'ab', 1, NULL);
INSERT INTO t1 VALUES (200000, 0, E'\n', 1, 1);
INSERT INTO t1 VALUES (200001, 1, 'a', 1, 1);
INSERT INTO t1 VALUES (200002, 2, '\', 1, 1);
CREATE INDEX t1_ab ON t1 (a, b);
CREATE INDEX t1_b ON t1 (b);
CREATE INDEX t2_a ON t2 (a);
CREATE INDEX t2_ba ON t2 (b, a);
CREATE INDEX pt_a ON pt (a);
ANALYZE t1;
ANALYZE t2;
ANALYZE t3;
ANALYZE te;
ANALYZE pt;
SELECT * FROM (SELECT DISTINCT s.b FROM (((SELECT coalesce(x.a, -1) AS a, max(x.b) AS b FROM t3 x WHERE CASE WHEN x.c > 3 THEN x.a < 96 ELSE x.b IS NOT NULL END GROUP BY 1) UNION (SELECT v.a AS a, v.b AS b FROM (VALUES (1, 'a'), (NULL, 'B'), (5, NULL), (1, 'a'), (3, 'é'), (NULL, NULL)) v(a, b))) EXCEPT (SELECT x.n AS a, 'k' AS b FROM te x WHERE x.a NOT IN (SELECT y.a FROM t3 y WHERE y.a IS NOT NULL AND y.c = 1))) s WHERE s.a IS NOT NULL AND s.a < 40) AS s(c0);
SELECT * FROM (SELECT DISTINCT s.b FROM (((SELECT coalesce(x.a, -1) AS a, max(x.b) AS b FROM t3 x WHERE CASE WHEN x.c > 3 THEN x.a < 96 ELSE x.b IS NOT NULL END GROUP BY 1) UNION (SELECT v.a AS a, v.b AS b FROM (VALUES (1, 'a'), (NULL, 'B'), (5, NULL), (1, 'a'), (3, 'é'), (NULL, NULL)) v(a, b))) EXCEPT (SELECT x.n AS a, 'k' AS b FROM te x WHERE x.a NOT IN (SELECT y.a FROM t3 y WHERE y.a IS NOT NULL AND y.c = 1))) s WHERE s.a IS NOT NULL AND s.a < 40) AS s(c0) WHERE (s.c0 >= CAST('Z  ' AS character));
SELECT * FROM (SELECT DISTINCT s.b FROM (((SELECT coalesce(x.a, -1) AS a, max(x.b) AS b FROM t3 x WHERE CASE WHEN x.c > 3 THEN x.a < 96 ELSE x.b IS NOT NULL END GROUP BY 1) UNION (SELECT v.a AS a, v.b AS b FROM (VALUES (1, 'a'), (NULL, 'B'), (5, NULL), (1, 'a'), (3, 'é'), (NULL, NULL)) v(a, b))) EXCEPT (SELECT x.n AS a, 'k' AS b FROM te x WHERE x.a NOT IN (SELECT y.a FROM t3 y WHERE y.a IS NOT NULL AND y.c = 1))) s WHERE s.a IS NOT NULL AND s.a < 40) AS s(c0) WHERE NOT (s.c0 >= CAST('Z  '
```
Before reporting: search the pgsql-bugs archive and `git log --grep` on master; reduce by hand; confirm on REL_19_STABLE/master.
