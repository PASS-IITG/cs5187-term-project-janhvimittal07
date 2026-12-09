
## candidate_new - f_improve_performance_internal_row - hunt_pg4_f_improve_performance_internal_row_r1

* kind: self_check in config `default`; signature: `self_check@default: select i from i join i on i = i where ( i ) is distinct from ( i ) or ( i . * ) : text is distinct from ( i . * ) : text`
* detail: 6003 rows, expected none: ["('1',)", "('10',)"]
```sql
CREATE TABLE t (id int PRIMARY KEY, c0 int[], c1 real, v bigint GENERATED ALWAYS AS (c6::bigint + 1) VIRTUAL, c2 uuid NOT NULL, c3 uuid NOT NULL, c4 date, c5 timetz, c6 bigint, c7 numeric, c8 jsonb, c9 real, c10 text, c11 text, c12 date, c13 bigint NOT NULL, c14 jsonb NOT NULL, c15 uuid);
INSERT INTO t (id, c0, c1, c2, c3, c4, c5, c6, c7, c8, c9, c10, c11, c12, c13, c14, c15) SELECT i, CASE WHEN i % 17 = 13 THEN NULL ELSE ARRAY[i, i % 5] END, CASE WHEN i % 2 = 1 THEN NULL ELSE (i % 97 / 3.0)::real END, ('00000000-0000-0000-0000-' || lpad(to_hex(i), 12, '0'))::uuid, ('00000000-0000-0000-0000-' || lpad(to_hex(i), 12, '0'))::uuid, (date '2000-01-01' + i), CASE WHEN i % 5 = 4 THEN NULL ELSE (time '00:00' + i * interval '1 second')::timetz END, CASE WHEN i % 9 = 5 THEN NULL ELSE (i::bigint * 100003) END, CASE WHEN i % 8 = 0 THEN NULL ELSE (i * 1.25)::numeric END, CASE WHEN i % 8 = 4 THEN NULL ELSE jsonb_build_object('k', i % 11) END, CASE WHEN i % 5 = 0 THEN NULL ELSE (i % 97 / 3.0)::real END, CASE WHEN i % 8 = 5 THEN NULL ELSE repeat(chr(97 + i % 26), 1 + i % 20) END, repeat(chr(97 + i % 26), 1 + i % 20), CASE WHEN i % 8 = 1 THEN NULL ELSE (date '2000-01-01' + i) END, (i::bigint * 100003), jsonb_build_object('k', i % 11), CASE WHEN i % 8 = 3 THEN NULL ELSE ('00000000-0000-0000-0000-' || lpad(to_hex(i), 12, '0'))::uuid END FROM generate_series(1, 3000) AS g(i);
INSERT INTO t (id, c0, c1, c2, c3, c4, c5, c6, c7, c8, c9, c10, c11, c12, c13, c14, c15) VALUES (1000000, ('{}'::integer[])::int[], ('-Infinity'::real)::real, ('ffffffff-ffff-ffff-ffff-ffffffffffff'::uuid)::uuid, ('ffffffff-ffff-ffff-ffff-ffffffffffff'::uuid)::uuid, ('4713-01-01 BC'::date)::date, ('00:00:00+1559'::timetz)::timetz, (0::bigint)::bigint, NULL, ('1e1000'::jsonb)::jsonb, ('-0'::real)::real, (repeat('x', 3000))::text, ('ß')::text, ('5874897-12-31'::date)::date, (9223372036854775807::bigint)::bigint, ('{"a": null}'::jsonb)::jsonb, ('ffffffff-ffff-ffff-ffff-ffffffffffff'::uuid)::uuid);
INSERT INTO t (id, c0, c1, c2, c3, c4, c5, c6, c7, c8, c9, c10, c11, c12, c13, c14, c15) VALUES (1000001, ('{{1,2},{3,4}}'::integer[])::int[], ('NaN'::real)::real, ('ffffffff-ffff-ffff-ffff-ffffffffffff'::uuid)::uuid, ('ffffffff-ffff-ffff-ffff-ffffffffffff'::uuid)::uuid, ('5874897-12-31'::date)::date, ('24:00:00-1559'::timetz)::timetz, NULL, (2.5::numeric)::numeric, ('1e1000'::jsonb)::jsonb, (3.4028235e38::real)::real, NULL, NULL, NULL, ((-1)::bigint)::bigint, ('{"a": null}'::jsonb)::jsonb, ('ffffffff-ffff-ffff-ffff-ffffffffffff'::uuid)::uuid);
INSERT INTO t (id, c0, c1, c2, c3, c4, c5, c6, c7, c8, c9, c10, c11, c12, c13, c14, c15) VALUES (1000002, ('[0:1]={1,2}'::integer[])::int[], ('-0'::real)::real, ('ffffffff-ffff-ffff-ffff-ffffffffffff'::uuid)::uuid, ('ffffffff-ffff-ffff-ffff-ffffffffffff'::uuid)::uuid, ('0001-01-01'::date)::date, NULL, (1::bigint)::bigint, ('Infinity'::numeric)::numeric, ('1e1000'::jsonb)::jsonb, NULL, NULL, ('_')::text, ('1970-01-01'::date)::date, (0::bigint)::bigint, ('[1, "1", 1.0]'::jsonb)::jsonb, ('ffffffff-ffff-ffff-ffff-ffffffffffff'::uuid)::uuid);
ALTER TABLE t ADD COLUMN a0 timestamptz DEFAULT ('2024-03-31 01:30:00+00'::timestamptz)::timestamptz;
ALTER TABLE t ADD COLUMN a1 smallint DEFAULT ((-32768)::smallint)::smallint;
ALTER TABLE t ADD COLUMN a2 double precision DEFAULT ('NaN'::double precision)::double precision;
ALTER TABLE t ADD COLUMN a3 numeric NOT NULL DEFAULT (1.5::numeric)::numeric;
ALTER TABLE t ADD COLUMN a4 text DEFAULT ('%')::text;
ALTER TABLE t ADD COLUMN a5 real NOT NULL DEFAULT (3.4028235e38::real)::real;
ALTER TABLE t ADD COLUMN a6 smallint;
ALTER TABLE t ADD COLUMN a7 real NOT NULL DEFAULT ('-Infinity'::real)::real;
INSERT INTO t (id, c0, c1, c2, c3, c4, c5, c6, c7, c8, c9, c10, c11, c12, c13, c14, c15, a0, a1, a2, a3, a4, a5, a6, a7) SELECT i, CASE WHEN i % 17 = 3 THEN NULL ELSE ARRAY[i, i % 5] END, CASE WHEN i % 2 = 1 THEN NULL ELSE (i % 97 / 3.0)::real END, ('00000000-0000-0000-0000-' || lpad(to_hex(i), 12, '0'))::uuid, ('0000000
```
Before reporting: search the pgsql-bugs archive and `git log --grep` on master; reduce by hand; confirm on REL_19_STABLE/master.

## candidate_new - f_improve_performance_internal_row - hunt_pg4_f_improve_performance_internal_row_r1

* kind: self_check in config `parallel`; signature: `self_check@parallel: select i from i join i on i = i where ( i ) is distinct from ( i ) or ( i . * ) : text is distinct from ( i . * ) : text`
* detail: 6003 rows, expected none: ["('1',)", "('10',)"]
```sql
SET debug_parallel_query = on;
SET parallel_setup_cost = 0;
SET parallel_tuple_cost = 0;
SET min_parallel_table_scan_size = 0;
SET min_parallel_index_scan_size = 0;
SET max_parallel_workers_per_gather = 2;
CREATE TABLE t (id int PRIMARY KEY, c0 int[], c1 real, v bigint GENERATED ALWAYS AS (c6::bigint + 1) VIRTUAL, c2 uuid NOT NULL, c3 uuid NOT NULL, c4 date, c5 timetz, c6 bigint, c7 numeric, c8 jsonb, c9 real, c10 text, c11 text, c12 date, c13 bigint NOT NULL, c14 jsonb NOT NULL, c15 uuid);
INSERT INTO t (id, c0, c1, c2, c3, c4, c5, c6, c7, c8, c9, c10, c11, c12, c13, c14, c15) SELECT i, CASE WHEN i % 17 = 13 THEN NULL ELSE ARRAY[i, i % 5] END, CASE WHEN i % 2 = 1 THEN NULL ELSE (i % 97 / 3.0)::real END, ('00000000-0000-0000-0000-' || lpad(to_hex(i), 12, '0'))::uuid, ('00000000-0000-0000-0000-' || lpad(to_hex(i), 12, '0'))::uuid, (date '2000-01-01' + i), CASE WHEN i % 5 = 4 THEN NULL ELSE (time '00:00' + i * interval '1 second')::timetz END, CASE WHEN i % 9 = 5 THEN NULL ELSE (i::bigint * 100003) END, CASE WHEN i % 8 = 0 THEN NULL ELSE (i * 1.25)::numeric END, CASE WHEN i % 8 = 4 THEN NULL ELSE jsonb_build_object('k', i % 11) END, CASE WHEN i % 5 = 0 THEN NULL ELSE (i % 97 / 3.0)::real END, CASE WHEN i % 8 = 5 THEN NULL ELSE repeat(chr(97 + i % 26), 1 + i % 20) END, repeat(chr(97 + i % 26), 1 + i % 20), CASE WHEN i % 8 = 1 THEN NULL ELSE (date '2000-01-01' + i) END, (i::bigint * 100003), jsonb_build_object('k', i % 11), CASE WHEN i % 8 = 3 THEN NULL ELSE ('00000000-0000-0000-0000-' || lpad(to_hex(i), 12, '0'))::uuid END FROM generate_series(1, 3000) AS g(i);
INSERT INTO t (id, c0, c1, c2, c3, c4, c5, c6, c7, c8, c9, c10, c11, c12, c13, c14, c15) VALUES (1000000, ('{}'::integer[])::int[], ('-Infinity'::real)::real, ('ffffffff-ffff-ffff-ffff-ffffffffffff'::uuid)::uuid, ('ffffffff-ffff-ffff-ffff-ffffffffffff'::uuid)::uuid, ('4713-01-01 BC'::date)::date, ('00:00:00+1559'::timetz)::timetz, (0::bigint)::bigint, NULL, ('1e1000'::jsonb)::jsonb, ('-0'::real)::real, (repeat('x', 3000))::text, ('ß')::text, ('5874897-12-31'::date)::date, (9223372036854775807::bigint)::bigint, ('{"a": null}'::jsonb)::jsonb, ('ffffffff-ffff-ffff-ffff-ffffffffffff'::uuid)::uuid);
INSERT INTO t (id, c0, c1, c2, c3, c4, c5, c6, c7, c8, c9, c10, c11, c12, c13, c14, c15) VALUES (1000001, ('{{1,2},{3,4}}'::integer[])::int[], ('NaN'::real)::real, ('ffffffff-ffff-ffff-ffff-ffffffffffff'::uuid)::uuid, ('ffffffff-ffff-ffff-ffff-ffffffffffff'::uuid)::uuid, ('5874897-12-31'::date)::date, ('24:00:00-1559'::timetz)::timetz, NULL, (2.5::numeric)::numeric, ('1e1000'::jsonb)::jsonb, (3.4028235e38::real)::real, NULL, NULL, NULL, ((-1)::bigint)::bigint, ('{"a": null}'::jsonb)::jsonb, ('ffffffff-ffff-ffff-ffff-ffffffffffff'::uuid)::uuid);
INSERT INTO t (id, c0, c1, c2, c3, c4, c5, c6, c7, c8, c9, c10, c11, c12, c13, c14, c15) VALUES (1000002, ('[0:1]={1,2}'::integer[])::int[], ('-0'::real)::real, ('ffffffff-ffff-ffff-ffff-ffffffffffff'::uuid)::uuid, ('ffffffff-ffff-ffff-ffff-ffffffffffff'::uuid)::uuid, ('0001-01-01'::date)::date, NULL, (1::bigint)::bigint, ('Infinity'::numeric)::numeric, ('1e1000'::jsonb)::jsonb, NULL, NULL, ('_')::text, ('1970-01-01'::date)::date, (0::bigint)::bigint, ('[1, "1", 1.0]'::jsonb)::jsonb, ('ffffffff-ffff-ffff-ffff-ffffffffffff'::uuid)::uuid);
ALTER TABLE t ADD COLUMN a0 timestamptz DEFAULT ('2024-03-31 01:30:00+00'::timestamptz)::timestamptz;
ALTER TABLE t ADD COLUMN a1 smallint DEFAULT ((-32768)::smallint)::smallint;
ALTER TABLE t ADD COLUMN a2 double precision DEFAULT ('NaN'::double precision)::double precision;
ALTER TABLE t ADD COLUMN a3 numeric NOT NULL DEFAULT (1.5::numeric)::numeric;
ALTER TABLE t ADD COLUMN a4 text DEFAULT ('%')::text;
ALTER TABLE t ADD COLUMN a5 real NOT NULL DEFAULT (3.4028235e38::real)::real;
ALTER TABLE t ADD COLUMN a6 smallint;
ALTER TABLE t ADD COLUMN a7 real NOT NULL DEFAULT ('-Infinity'::real)::real;
INSERT INTO t (id, c0, c1, c2, c3, c4, c5, c6, c7, c8, c9, c10, c11, c12, c13, c14, c15, a0, a1, a2, a3, a4, a5, a6,
```
Before reporting: search the pgsql-bugs archive and `git log --grep` on master; reduce by hand; confirm on REL_19_STABLE/master.

## candidate_new - f_improve_performance_internal_row - hunt_pg4_f_improve_performance_internal_row_r3_scale

* kind: self_check in config `default`; signature: `self_check@default: ( select i , grouping ( i ) as i , count ( * ) as n , count ( i ) as i , sum ( i ) as i from i where not ( case when i is null then false else i < > ( S : int4r`
* detail: 5 rows, expected none: ["('-3998999997', None, '0', '1', '1', '1')", "('-3998999997', None, '1', '1', '1', '1')"]
```sql
CREATE TABLE t (c0 int8 NOT NULL, c1 date NOT NULL, j0 oid, c2 real NOT NULL, c3 bool, c4 oid, c5 timestamptz, c6 char(3), c7 uuid, id int4 NOT NULL) PARTITION BY RANGE (id);
ALTER TABLE t DROP COLUMN j0;
CREATE TABLE t_p1 PARTITION OF t FOR VALUES FROM (MINVALUE) TO (1);
CREATE TABLE t_p2 (c4 oid, c5 timestamptz, pj text, c6 char(3), c7 uuid, c3 bool, id int4 NOT NULL, c1 date NOT NULL, c0 int8 NOT NULL, c2 real NOT NULL);
INSERT INTO t_p2 (pj, c0, c1, c2, c3, c4, c5, c6, c7, id) SELECT repeat('p', g % 50), ((((g)::int8*1000003) % 9000000000) - 4000000000), ('2000-01-01'::date + ((g) % 5000)), (((g) % 1000) / 8.0)::real, (CASE WHEN (g) > 2 OR ((g) BETWEEN 72 AND 295) THEN NULL ELSE (((g) % 3) = 0) END), (CASE WHEN (g) > 2 OR ((g) BETWEEN 381 AND 447) THEN NULL ELSE (((g) % 70000))::oid END), (CASE WHEN (g) > 2 OR ((((g)*5) + 1) % 5 = 0) THEN NULL ELSE ('2001-02-03 04:05:06+00'::timestamptz + ((g) % 10000) * interval '1 hour') END), (CASE WHEN (g) > 2 OR ((((g)*2) + 0) % 2 = 0) THEN NULL ELSE lpad(((g) % 1000)::text, 3, '0')::char(3) END), (CASE WHEN (g) > 2 OR ((g) BETWEEN 139 AND 185) THEN NULL ELSE md5((g)::text)::uuid END), (g) FROM generate_series(1, 1) g;
ALTER TABLE t_p2 DROP COLUMN pj;
ALTER TABLE t ATTACH PARTITION t_p2 FOR VALUES FROM (1) TO (MAXVALUE);
INSERT INTO t (c0, c1, c2, c3, c4, c5, c6, c7, id) SELECT ((((g)::int8*1000003) % 9000000000) - 4000000000), ('2000-01-01'::date + ((g) % 5000)), (((g) % 1000) / 8.0)::real, (CASE WHEN (g) > 2 OR ((g) BETWEEN 72 AND 295) THEN NULL ELSE (((g) % 3) = 0) END), (CASE WHEN (g) > 2 OR ((g) BETWEEN 381 AND 447) THEN NULL ELSE (((g) % 70000))::oid END), (CASE WHEN (g) > 2 OR ((((g)*5) + 1) % 5 = 0) THEN NULL ELSE ('2001-02-03 04:05:06+00'::timestamptz + ((g) % 10000) * interval '1 hour') END), (CASE WHEN (g) > 2 OR ((((g)*2) + 0) % 2 = 0) THEN NULL ELSE lpad(((g) % 1000)::text, 3, '0')::char(3) END), (CASE WHEN (g) > 2 OR ((g) BETWEEN 139 AND 185) THEN NULL ELSE md5((g)::text)::uuid END), (g) FROM generate_series(1, 0) g;
DELETE FROM t WHERE id <= 1;
ALTER TABLE t ADD COLUMN c8 "char";
ALTER TABLE t ADD COLUMN c9 int8 DEFAULT 0::int8 NOT NULL;
ALTER TABLE t ADD COLUMN c10 real;
ALTER TABLE t ADD COLUMN c11 interval DEFAULT interval '178000000 years';
ALTER TABLE t ADD COLUMN c12 oid;
ALTER TABLE t ADD COLUMN c13 name DEFAULT repeat('q', 63)::name NOT NULL;
ALTER TABLE t ADD COLUMN c14 char(3);
ALTER TABLE t ADD COLUMN c15 char(3);
ALTER TABLE t ADD COLUMN c16 uuid NOT NULL;
ALTER TABLE t ADD COLUMN c17 char(3);
ALTER TABLE t ADD COLUMN c18 date DEFAULT 'infinity'::date;
ALTER TABLE t ADD COLUMN c19 real DEFAULT 0::real;
ALTER TABLE t ADD COLUMN c20 float8 DEFAULT '-0'::float8;
ALTER TABLE t ADD COLUMN c21 int2 NOT NULL;
ALTER TABLE t ADD COLUMN c22 int8 DEFAULT (-9223372036854775808)::int8 NOT NULL;
ALTER TABLE t ADD COLUMN c23 oid DEFAULT 0::oid;
ALTER TABLE t ADD COLUMN c24 float8 NOT NULL;
ALTER TABLE t ADD COLUMN c25 interval DEFAULT interval '178000000 years';
ALTER TABLE t ADD COLUMN c26 numeric DEFAULT 1e100::numeric;
ALTER TABLE t ADD COLUMN c27 timetz DEFAULT '00:00:00+15:59'::timetz NOT NULL;
ALTER TABLE t ADD COLUMN c28 int8 DEFAULT 0::int8;
ALTER TABLE t ADD COLUMN c29 jsonb DEFAULT '{}'::jsonb;
ALTER TABLE t ADD COLUMN c30 int4[] NOT NULL;
ALTER TABLE t ADD COLUMN c31 numeric;
ALTER TABLE t ADD COLUMN c32 uuid DEFAULT 'ffffffff-ffff-ffff-ffff-ffffffffffff'::uuid;
ALTER TABLE t ADD COLUMN c33 timestamptz;
ALTER TABLE t ADD COLUMN c34 float8 DEFAULT 'NaN'::float8;
ALTER TABLE t ADD COLUMN c35 bool DEFAULT true;
ALTER TABLE t ADD COLUMN c36 int4range DEFAULT '[1,)'::int4range;
ALTER TABLE t ADD COLUMN c37 char(3);
ALTER TABLE t ADD COLUMN c38 char(3) DEFAULT '   '::char(3);
ALTER TABLE t ADD COLUMN c39 int4range DEFAULT 'empty'::int4range;
ALTER TABLE t ADD COLUMN c40 float8;
ALTER TABLE t ADD COLUMN c41 uuid;
ALTER TABLE t ADD COLUMN c42 int2;
ALTER TABLE t ADD COLUMN c43 float8 NOT NULL;
ALTER TABLE t ADD COLUMN c44 int4 DEFAULT 2147483647 NOT NULL;
ALTER TABLE t 
```
Before reporting: search the pgsql-bugs archive and `git log --grep` on master; reduce by hand; confirm on REL_19_STABLE/master.

## candidate_new - f_improve_performance_internal_row - hunt_pg4_f_improve_performance_internal_row_r3_scale

* kind: self_check in config `parallel`; signature: `self_check@parallel: ( select i , grouping ( i ) as i , count ( * ) as n , count ( i ) as i , sum ( i ) as i from i where not ( case when i is null then false else i < > ( S : int4r`
* detail: 5 rows, expected none: ["('-3998999997', None, '0', '1', '1', '1')", "('-3998999997', None, '1', '1', '1', '1')"]
```sql
SET debug_parallel_query = on;
SET parallel_setup_cost = 0;
SET parallel_tuple_cost = 0;
SET min_parallel_table_scan_size = 0;
SET min_parallel_index_scan_size = 0;
SET max_parallel_workers_per_gather = 2;
CREATE TABLE t (c0 int8 NOT NULL, c1 date NOT NULL, j0 oid, c2 real NOT NULL, c3 bool, c4 oid, c5 timestamptz, c6 char(3), c7 uuid, id int4 NOT NULL) PARTITION BY RANGE (id);
ALTER TABLE t DROP COLUMN j0;
CREATE TABLE t_p1 PARTITION OF t FOR VALUES FROM (MINVALUE) TO (1);
CREATE TABLE t_p2 (c4 oid, c5 timestamptz, pj text, c6 char(3), c7 uuid, c3 bool, id int4 NOT NULL, c1 date NOT NULL, c0 int8 NOT NULL, c2 real NOT NULL);
INSERT INTO t_p2 (pj, c0, c1, c2, c3, c4, c5, c6, c7, id) SELECT repeat('p', g % 50), ((((g)::int8*1000003) % 9000000000) - 4000000000), ('2000-01-01'::date + ((g) % 5000)), (((g) % 1000) / 8.0)::real, (CASE WHEN (g) > 2 OR ((g) BETWEEN 72 AND 295) THEN NULL ELSE (((g) % 3) = 0) END), (CASE WHEN (g) > 2 OR ((g) BETWEEN 381 AND 447) THEN NULL ELSE (((g) % 70000))::oid END), (CASE WHEN (g) > 2 OR ((((g)*5) + 1) % 5 = 0) THEN NULL ELSE ('2001-02-03 04:05:06+00'::timestamptz + ((g) % 10000) * interval '1 hour') END), (CASE WHEN (g) > 2 OR ((((g)*2) + 0) % 2 = 0) THEN NULL ELSE lpad(((g) % 1000)::text, 3, '0')::char(3) END), (CASE WHEN (g) > 2 OR ((g) BETWEEN 139 AND 185) THEN NULL ELSE md5((g)::text)::uuid END), (g) FROM generate_series(1, 1) g;
ALTER TABLE t_p2 DROP COLUMN pj;
ALTER TABLE t ATTACH PARTITION t_p2 FOR VALUES FROM (1) TO (MAXVALUE);
INSERT INTO t (c0, c1, c2, c3, c4, c5, c6, c7, id) SELECT ((((g)::int8*1000003) % 9000000000) - 4000000000), ('2000-01-01'::date + ((g) % 5000)), (((g) % 1000) / 8.0)::real, (CASE WHEN (g) > 2 OR ((g) BETWEEN 72 AND 295) THEN NULL ELSE (((g) % 3) = 0) END), (CASE WHEN (g) > 2 OR ((g) BETWEEN 381 AND 447) THEN NULL ELSE (((g) % 70000))::oid END), (CASE WHEN (g) > 2 OR ((((g)*5) + 1) % 5 = 0) THEN NULL ELSE ('2001-02-03 04:05:06+00'::timestamptz + ((g) % 10000) * interval '1 hour') END), (CASE WHEN (g) > 2 OR ((((g)*2) + 0) % 2 = 0) THEN NULL ELSE lpad(((g) % 1000)::text, 3, '0')::char(3) END), (CASE WHEN (g) > 2 OR ((g) BETWEEN 139 AND 185) THEN NULL ELSE md5((g)::text)::uuid END), (g) FROM generate_series(1, 0) g;
DELETE FROM t WHERE id <= 1;
ALTER TABLE t ADD COLUMN c8 "char";
ALTER TABLE t ADD COLUMN c9 int8 DEFAULT 0::int8 NOT NULL;
ALTER TABLE t ADD COLUMN c10 real;
ALTER TABLE t ADD COLUMN c11 interval DEFAULT interval '178000000 years';
ALTER TABLE t ADD COLUMN c12 oid;
ALTER TABLE t ADD COLUMN c13 name DEFAULT repeat('q', 63)::name NOT NULL;
ALTER TABLE t ADD COLUMN c14 char(3);
ALTER TABLE t ADD COLUMN c15 char(3);
ALTER TABLE t ADD COLUMN c16 uuid NOT NULL;
ALTER TABLE t ADD COLUMN c17 char(3);
ALTER TABLE t ADD COLUMN c18 date DEFAULT 'infinity'::date;
ALTER TABLE t ADD COLUMN c19 real DEFAULT 0::real;
ALTER TABLE t ADD COLUMN c20 float8 DEFAULT '-0'::float8;
ALTER TABLE t ADD COLUMN c21 int2 NOT NULL;
ALTER TABLE t ADD COLUMN c22 int8 DEFAULT (-9223372036854775808)::int8 NOT NULL;
ALTER TABLE t ADD COLUMN c23 oid DEFAULT 0::oid;
ALTER TABLE t ADD COLUMN c24 float8 NOT NULL;
ALTER TABLE t ADD COLUMN c25 interval DEFAULT interval '178000000 years';
ALTER TABLE t ADD COLUMN c26 numeric DEFAULT 1e100::numeric;
ALTER TABLE t ADD COLUMN c27 timetz DEFAULT '00:00:00+15:59'::timetz NOT NULL;
ALTER TABLE t ADD COLUMN c28 int8 DEFAULT 0::int8;
ALTER TABLE t ADD COLUMN c29 jsonb DEFAULT '{}'::jsonb;
ALTER TABLE t ADD COLUMN c30 int4[] NOT NULL;
ALTER TABLE t ADD COLUMN c31 numeric;
ALTER TABLE t ADD COLUMN c32 uuid DEFAULT 'ffffffff-ffff-ffff-ffff-ffffffffffff'::uuid;
ALTER TABLE t ADD COLUMN c33 timestamptz;
ALTER TABLE t ADD COLUMN c34 float8 DEFAULT 'NaN'::float8;
ALTER TABLE t ADD COLUMN c35 bool DEFAULT true;
ALTER TABLE t ADD COLUMN c36 int4range DEFAULT '[1,)'::int4range;
ALTER TABLE t ADD COLUMN c37 char(3);
ALTER TABLE t ADD COLUMN c38 char(3) DEFAULT '   '::char(3);
ALTER TABLE t ADD COLUMN c39 int4range DEFAULT 'empty'::int4range;
ALTER TABLE t ADD COLUMN
```
Before reporting: search the pgsql-bugs archive and `git log --grep` on master; reduce by hand; confirm on REL_19_STABLE/master.

## candidate_new - f_improve_performance_internal_row - hunt_pg4_f_improve_performance_internal_row_r3_scale

* kind: self_check in config `default`; signature: `self_check@default: ( select i from i where ( case when i is null then true else i < > chr ( N + ( N ) % N ) : " char " end ) and ( i < ( case when ( N ) % N = N then S : float8 wh`
* detail: 21 rows, expected none: ['(\'2001-02-03 05:05:06+00\', 0.125, \'B\', \'-49869\', \'{"k": 1, "v": "z"}\', \'2000-01-02\', \'001\', 0.125, \'0.14285714285714285714\', \'[1,11)\', None, \'nm1\', \'2000-01-02\', \'-3998999997\', 1.25, 0.125, \'1\', \'-49869\', None, \'ab1\', \'{1,1}\', \'[1,)\', \'B\', 
```sql
CREATE TABLE t (c0 timestamptz NOT NULL, c1 real NOT NULL, c2 "char", c3 int4, c4 jsonb, c5 date, c6 char(3), c7 real NOT NULL, c8 numeric NOT NULL, c9 int4range, c10 interval, c11 name, c12 date, c13 int8, c14 float8, j0 bool, c15 real, c16 oid, c17 int4 NOT NULL, c18 numeric, c19 text, c20 int4[], c21 int4range, c22 "char", c23 text NOT NULL, c24 interval, c25 float8, c26 name NOT NULL, c27 numeric, c28 timestamptz NOT NULL, id int4 NOT NULL, c29 interval, c30 timestamptz, vg0 bool GENERATED ALWAYS AS ((c2 IS NULL)) VIRTUAL, c31 bool NOT NULL, c32 date);
INSERT INTO t (c0, c1, c2, c3, c4, c5, c6, c7, c8, c9, c10, c11, c12, c13, c14, c15, c16, c17, c18, c19, c20, c21, c22, c23, c24, c25, c26, c27, c28, id, c29, c30, c31, c32, j0) SELECT ('2001-02-03 04:05:06+00'::timestamptz + ((g) % 10000) * interval '1 hour'), (((g) % 1000) / 8.0)::real, (CASE WHEN (g) > 700 OR ((((g)*4) % 4) <> 0) THEN NULL ELSE chr(65 + ((g) % 26))::"char" END), (CASE WHEN (g) > 700 OR ((((g)*5) + 2) % 3 = 0) THEN NULL ELSE ((((g)*131) % 100003) - 50000) END), (CASE WHEN (g) > 700 OR ((g) BETWEEN 160 AND 353) THEN NULL ELSE jsonb_build_object('k', (g), 'v', repeat('z', (g) % 20)) END), (CASE WHEN (g) > 700 OR ((g) BETWEEN 333 AND 527) THEN NULL ELSE ('2000-01-01'::date + ((g) % 5000)) END), (CASE WHEN (g) > 700 OR false THEN NULL ELSE lpad(((g) % 1000)::text, 3, '0')::char(3) END), (((g) % 1000) / 8.0)::real, (((g) % 9973) / 7.0)::numeric, (CASE WHEN (g) > 700 OR ((((g)*1) + 6) % 13 = 0) THEN NULL ELSE int4range((g) % 100, (g) % 100 + 10) END), (CASE WHEN (g) > 700 OR ((((g)*2) + 11) % 13 = 0) THEN NULL ELSE (((g) % 1000) * interval '1 minute 1 second') END), (CASE WHEN (g) > 700 OR false THEN NULL ELSE ('nm' || (g))::name END), (CASE WHEN (g) > 700 OR ((g) BETWEEN 224 AND 226) THEN NULL ELSE ('2000-01-01'::date + ((g) % 5000)) END), (CASE WHEN (g) > 700 OR ((g) BETWEEN 220 AND 253) THEN NULL ELSE ((((g)::int8*1000003) % 9000000000) - 4000000000) END), (CASE WHEN (g) > 700 OR false THEN NULL ELSE (CASE WHEN (g) % 41 = 0 THEN 'NaN'::float8 WHEN (g) % 43 = 0 THEN '-0'::float8 WHEN (g) % 47 = 0 THEN 'Infinity'::float8 ELSE ((g) * 1.25)::float8 END) END), (CASE WHEN (g) > 700 OR false THEN NULL ELSE (((g) % 1000) / 8.0)::real END), (CASE WHEN (g) > 700 OR ((((g)*1) + 2) % 5 = 0) THEN NULL ELSE (((g) % 70000))::oid END), ((((g)*131) % 100003) - 50000), (CASE WHEN (g) > 700 OR ((((g)*5) % 9) <> 0) THEN NULL ELSE (((g) % 9973) / 7.0)::numeric END), (CASE WHEN (g) > 700 OR ((((g)*9) + 10) % 11 = 0) THEN NULL ELSE (CASE WHEN (g) % 53 = 0 THEN repeat(md5((g)::text), 80) ELSE repeat('ab', (g) % 70) || (g)::text END) END), (CASE WHEN (g) > 700 OR ((((g)*3) + 3) % 13 = 0) THEN NULL ELSE ARRAY[(g), (g) % 7] END), (CASE WHEN (g) > 700 OR ((((g)*1) + 1) % 2 = 0) THEN NULL ELSE int4range((g) % 100, (g) % 100 + 10) END), (CASE WHEN (g) > 700 OR ((g) BETWEEN 373 AND 494) THEN NULL ELSE chr(65 + ((g) % 26))::"char" END), (CASE WHEN (g) % 53 = 0 THEN repeat(md5((g)::text), 80) ELSE repeat('ab', (g) % 70) || (g)::text END), (CASE WHEN (g) > 700 OR ((g) BETWEEN 261 AND 486) THEN NULL ELSE (((g) % 1000) * interval '1 minute 1 second') END), (CASE WHEN (g) > 700 OR ((((g)*6) + 12) % 13 = 0) THEN NULL ELSE (CASE WHEN (g) % 41 = 0 THEN 'NaN'::float8 WHEN (g) % 43 = 0 THEN '-0'::float8 WHEN (g) % 47 = 0 THEN 'Infinity'::float8 ELSE ((g) * 1.25)::float8 END) END), ('nm' || (g))::name, (CASE WHEN (g) > 700 OR ((((g)*7) + 3) % 5 = 0) THEN NULL ELSE (((g) % 9973) / 7.0)::numeric END), ('2001-02-03 04:05:06+00'::timestamptz + ((g) % 10000) * interval '1 hour'), (g), (CASE WHEN (g) > 700 OR ((((g)*4) + 1) % 3 = 0) THEN NULL ELSE (((g) % 1000) * interval '1 minute 1 second') END), (CASE WHEN (g) > 700 OR ((((g)*6) + 9) % 13 = 0) THEN NULL ELSE ('2001-02-03 04:05:06+00'::timestamptz + ((g) % 10000) * interval '1 hour') END), (((g) % 3) = 0), (CASE WHEN (g) > 700 OR ((((g)*1) % 9) <> 0) THEN NULL ELSE ('2000-01-01'::date + ((g) % 5000)) END), (((g) % 3) = 0) FROM generate_series(1, 300) g;
A
```
Before reporting: search the pgsql-bugs archive and `git log --grep` on master; reduce by hand; confirm on REL_19_STABLE/master.

## candidate_new - f_improve_performance_internal_row - hunt_pg4_f_improve_performance_internal_row_r3_scale

* kind: self_check in config `parallel`; signature: `self_check@parallel: ( select i from i where ( case when i is null then true else i < > chr ( N + ( N ) % N ) : " char " end ) and ( i < ( case when ( N ) % N = N then S : float8 wh`
* detail: 21 rows, expected none: ['(\'2001-02-03 05:05:06+00\', 0.125, \'B\', \'-49869\', \'{"k": 1, "v": "z"}\', \'2000-01-02\', \'001\', 0.125, \'0.14285714285714285714\', \'[1,11)\', None, \'nm1\', \'2000-01-02\', \'-3998999997\', 1.25, 0.125, \'1\', \'-49869\', None, \'ab1\', \'{1,1}\', \'[1,)\', \'B\', 
```sql
SET debug_parallel_query = on;
SET parallel_setup_cost = 0;
SET parallel_tuple_cost = 0;
SET min_parallel_table_scan_size = 0;
SET min_parallel_index_scan_size = 0;
SET max_parallel_workers_per_gather = 2;
CREATE TABLE t (c0 timestamptz NOT NULL, c1 real NOT NULL, c2 "char", c3 int4, c4 jsonb, c5 date, c6 char(3), c7 real NOT NULL, c8 numeric NOT NULL, c9 int4range, c10 interval, c11 name, c12 date, c13 int8, c14 float8, j0 bool, c15 real, c16 oid, c17 int4 NOT NULL, c18 numeric, c19 text, c20 int4[], c21 int4range, c22 "char", c23 text NOT NULL, c24 interval, c25 float8, c26 name NOT NULL, c27 numeric, c28 timestamptz NOT NULL, id int4 NOT NULL, c29 interval, c30 timestamptz, vg0 bool GENERATED ALWAYS AS ((c2 IS NULL)) VIRTUAL, c31 bool NOT NULL, c32 date);
INSERT INTO t (c0, c1, c2, c3, c4, c5, c6, c7, c8, c9, c10, c11, c12, c13, c14, c15, c16, c17, c18, c19, c20, c21, c22, c23, c24, c25, c26, c27, c28, id, c29, c30, c31, c32, j0) SELECT ('2001-02-03 04:05:06+00'::timestamptz + ((g) % 10000) * interval '1 hour'), (((g) % 1000) / 8.0)::real, (CASE WHEN (g) > 700 OR ((((g)*4) % 4) <> 0) THEN NULL ELSE chr(65 + ((g) % 26))::"char" END), (CASE WHEN (g) > 700 OR ((((g)*5) + 2) % 3 = 0) THEN NULL ELSE ((((g)*131) % 100003) - 50000) END), (CASE WHEN (g) > 700 OR ((g) BETWEEN 160 AND 353) THEN NULL ELSE jsonb_build_object('k', (g), 'v', repeat('z', (g) % 20)) END), (CASE WHEN (g) > 700 OR ((g) BETWEEN 333 AND 527) THEN NULL ELSE ('2000-01-01'::date + ((g) % 5000)) END), (CASE WHEN (g) > 700 OR false THEN NULL ELSE lpad(((g) % 1000)::text, 3, '0')::char(3) END), (((g) % 1000) / 8.0)::real, (((g) % 9973) / 7.0)::numeric, (CASE WHEN (g) > 700 OR ((((g)*1) + 6) % 13 = 0) THEN NULL ELSE int4range((g) % 100, (g) % 100 + 10) END), (CASE WHEN (g) > 700 OR ((((g)*2) + 11) % 13 = 0) THEN NULL ELSE (((g) % 1000) * interval '1 minute 1 second') END), (CASE WHEN (g) > 700 OR false THEN NULL ELSE ('nm' || (g))::name END), (CASE WHEN (g) > 700 OR ((g) BETWEEN 224 AND 226) THEN NULL ELSE ('2000-01-01'::date + ((g) % 5000)) END), (CASE WHEN (g) > 700 OR ((g) BETWEEN 220 AND 253) THEN NULL ELSE ((((g)::int8*1000003) % 9000000000) - 4000000000) END), (CASE WHEN (g) > 700 OR false THEN NULL ELSE (CASE WHEN (g) % 41 = 0 THEN 'NaN'::float8 WHEN (g) % 43 = 0 THEN '-0'::float8 WHEN (g) % 47 = 0 THEN 'Infinity'::float8 ELSE ((g) * 1.25)::float8 END) END), (CASE WHEN (g) > 700 OR false THEN NULL ELSE (((g) % 1000) / 8.0)::real END), (CASE WHEN (g) > 700 OR ((((g)*1) + 2) % 5 = 0) THEN NULL ELSE (((g) % 70000))::oid END), ((((g)*131) % 100003) - 50000), (CASE WHEN (g) > 700 OR ((((g)*5) % 9) <> 0) THEN NULL ELSE (((g) % 9973) / 7.0)::numeric END), (CASE WHEN (g) > 700 OR ((((g)*9) + 10) % 11 = 0) THEN NULL ELSE (CASE WHEN (g) % 53 = 0 THEN repeat(md5((g)::text), 80) ELSE repeat('ab', (g) % 70) || (g)::text END) END), (CASE WHEN (g) > 700 OR ((((g)*3) + 3) % 13 = 0) THEN NULL ELSE ARRAY[(g), (g) % 7] END), (CASE WHEN (g) > 700 OR ((((g)*1) + 1) % 2 = 0) THEN NULL ELSE int4range((g) % 100, (g) % 100 + 10) END), (CASE WHEN (g) > 700 OR ((g) BETWEEN 373 AND 494) THEN NULL ELSE chr(65 + ((g) % 26))::"char" END), (CASE WHEN (g) % 53 = 0 THEN repeat(md5((g)::text), 80) ELSE repeat('ab', (g) % 70) || (g)::text END), (CASE WHEN (g) > 700 OR ((g) BETWEEN 261 AND 486) THEN NULL ELSE (((g) % 1000) * interval '1 minute 1 second') END), (CASE WHEN (g) > 700 OR ((((g)*6) + 12) % 13 = 0) THEN NULL ELSE (CASE WHEN (g) % 41 = 0 THEN 'NaN'::float8 WHEN (g) % 43 = 0 THEN '-0'::float8 WHEN (g) % 47 = 0 THEN 'Infinity'::float8 ELSE ((g) * 1.25)::float8 END) END), ('nm' || (g))::name, (CASE WHEN (g) > 700 OR ((((g)*7) + 3) % 5 = 0) THEN NULL ELSE (((g) % 9973) / 7.0)::numeric END), ('2001-02-03 04:05:06+00'::timestamptz + ((g) % 10000) * interval '1 hour'), (g), (CASE WHEN (g) > 700 OR ((((g)*4) + 1) % 3 = 0) THEN NULL ELSE (((g) % 1000) * interval '1 minute 1 second') END), (CASE WHEN (g) > 700 OR ((((g)*6) + 9) % 13 = 0) THEN NULL ELSE ('2001-02-03 04:05:06+00'::timestamptz + ((g
```
Before reporting: search the pgsql-bugs archive and `git log --grep` on master; reduce by hand; confirm on REL_19_STABLE/master.

## candidate_new - f_improve_performance_internal_row - hunt_pg4_f_improve_performance_internal_row_r3_scale

* kind: self_check in config `default`; signature: `self_check@default: ( select i , grouping ( i ) as i , count ( * ) as n , count ( i ) as i , sum ( i ) as i from i where not ( i > ( S : date + ( N ) % N ) and ( i = lpad ( N ) % N`
* detail: 1732 rows, expected none: ['(\'1\', \'{"k": 1, "v": "z"}\', \'0\', \'1\', \'0\', \'1\')', "('1', None, '1', '1', '0', '1')"]
```sql
CREATE TABLE t (c0 timestamptz NOT NULL, c1 real NOT NULL, c2 "char", c3 int4, c4 jsonb, c5 date, c6 char(3), c7 real NOT NULL, c8 numeric NOT NULL, c9 int4range, c10 interval, c11 name, c12 date, c13 int8, c14 float8, j0 bool, c15 real, c16 oid, c17 int4 NOT NULL, c18 numeric, c19 text, c20 int4[], c21 int4range, c22 "char", c23 text NOT NULL, c24 interval, c25 float8, c26 name NOT NULL, c27 numeric, c28 timestamptz NOT NULL, id int4 NOT NULL, c29 interval, c30 timestamptz, vg0 bool GENERATED ALWAYS AS ((c2 IS NULL)) VIRTUAL, c31 bool NOT NULL, c32 date);
INSERT INTO t (c0, c1, c2, c3, c4, c5, c6, c7, c8, c9, c10, c11, c12, c13, c14, c15, c16, c17, c18, c19, c20, c21, c22, c23, c24, c25, c26, c27, c28, id, c29, c30, c31, c32, j0) SELECT ('2001-02-03 04:05:06+00'::timestamptz + ((g) % 10000) * interval '1 hour'), (((g) % 1000) / 8.0)::real, (CASE WHEN (g) > 700 OR ((((g)*4) % 4) <> 0) THEN NULL ELSE chr(65 + ((g) % 26))::"char" END), (CASE WHEN (g) > 700 OR ((((g)*5) + 2) % 3 = 0) THEN NULL ELSE ((((g)*131) % 100003) - 50000) END), (CASE WHEN (g) > 700 OR ((g) BETWEEN 160 AND 353) THEN NULL ELSE jsonb_build_object('k', (g), 'v', repeat('z', (g) % 20)) END), (CASE WHEN (g) > 700 OR ((g) BETWEEN 333 AND 527) THEN NULL ELSE ('2000-01-01'::date + ((g) % 5000)) END), (CASE WHEN (g) > 700 OR false THEN NULL ELSE lpad(((g) % 1000)::text, 3, '0')::char(3) END), (((g) % 1000) / 8.0)::real, (((g) % 9973) / 7.0)::numeric, (CASE WHEN (g) > 700 OR ((((g)*1) + 6) % 13 = 0) THEN NULL ELSE int4range((g) % 100, (g) % 100 + 10) END), (CASE WHEN (g) > 700 OR ((((g)*2) + 11) % 13 = 0) THEN NULL ELSE (((g) % 1000) * interval '1 minute 1 second') END), (CASE WHEN (g) > 700 OR false THEN NULL ELSE ('nm' || (g))::name END), (CASE WHEN (g) > 700 OR ((g) BETWEEN 224 AND 226) THEN NULL ELSE ('2000-01-01'::date + ((g) % 5000)) END), (CASE WHEN (g) > 700 OR ((g) BETWEEN 220 AND 253) THEN NULL ELSE ((((g)::int8*1000003) % 9000000000) - 4000000000) END), (CASE WHEN (g) > 700 OR false THEN NULL ELSE (CASE WHEN (g) % 41 = 0 THEN 'NaN'::float8 WHEN (g) % 43 = 0 THEN '-0'::float8 WHEN (g) % 47 = 0 THEN 'Infinity'::float8 ELSE ((g) * 1.25)::float8 END) END), (CASE WHEN (g) > 700 OR false THEN NULL ELSE (((g) % 1000) / 8.0)::real END), (CASE WHEN (g) > 700 OR ((((g)*1) + 2) % 5 = 0) THEN NULL ELSE (((g) % 70000))::oid END), ((((g)*131) % 100003) - 50000), (CASE WHEN (g) > 700 OR ((((g)*5) % 9) <> 0) THEN NULL ELSE (((g) % 9973) / 7.0)::numeric END), (CASE WHEN (g) > 700 OR ((((g)*9) + 10) % 11 = 0) THEN NULL ELSE (CASE WHEN (g) % 53 = 0 THEN repeat(md5((g)::text), 80) ELSE repeat('ab', (g) % 70) || (g)::text END) END), (CASE WHEN (g) > 700 OR ((((g)*3) + 3) % 13 = 0) THEN NULL ELSE ARRAY[(g), (g) % 7] END), (CASE WHEN (g) > 700 OR ((((g)*1) + 1) % 2 = 0) THEN NULL ELSE int4range((g) % 100, (g) % 100 + 10) END), (CASE WHEN (g) > 700 OR ((g) BETWEEN 373 AND 494) THEN NULL ELSE chr(65 + ((g) % 26))::"char" END), (CASE WHEN (g) % 53 = 0 THEN repeat(md5((g)::text), 80) ELSE repeat('ab', (g) % 70) || (g)::text END), (CASE WHEN (g) > 700 OR ((g) BETWEEN 261 AND 486) THEN NULL ELSE (((g) % 1000) * interval '1 minute 1 second') END), (CASE WHEN (g) > 700 OR ((((g)*6) + 12) % 13 = 0) THEN NULL ELSE (CASE WHEN (g) % 41 = 0 THEN 'NaN'::float8 WHEN (g) % 43 = 0 THEN '-0'::float8 WHEN (g) % 47 = 0 THEN 'Infinity'::float8 ELSE ((g) * 1.25)::float8 END) END), ('nm' || (g))::name, (CASE WHEN (g) > 700 OR ((((g)*7) + 3) % 5 = 0) THEN NULL ELSE (((g) % 9973) / 7.0)::numeric END), ('2001-02-03 04:05:06+00'::timestamptz + ((g) % 10000) * interval '1 hour'), (g), (CASE WHEN (g) > 700 OR ((((g)*4) + 1) % 3 = 0) THEN NULL ELSE (((g) % 1000) * interval '1 minute 1 second') END), (CASE WHEN (g) > 700 OR ((((g)*6) + 9) % 13 = 0) THEN NULL ELSE ('2001-02-03 04:05:06+00'::timestamptz + ((g) % 10000) * interval '1 hour') END), (((g) % 3) = 0), (CASE WHEN (g) > 700 OR ((((g)*1) % 9) <> 0) THEN NULL ELSE ('2000-01-01'::date + ((g) % 5000)) END), (((g) % 3) = 0) FROM generate_series(1, 300) g;
A
```
Before reporting: search the pgsql-bugs archive and `git log --grep` on master; reduce by hand; confirm on REL_19_STABLE/master.

## candidate_new - f_improve_performance_internal_row - hunt_pg4_f_improve_performance_internal_row_r3_scale

* kind: self_check in config `parallel`; signature: `self_check@parallel: ( select i , grouping ( i ) as i , count ( * ) as n , count ( i ) as i , sum ( i ) as i from i where not ( i > ( S : date + ( N ) % N ) and ( i = lpad ( N ) % N`
* detail: 1732 rows, expected none: ['(\'1\', \'{"k": 1, "v": "z"}\', \'0\', \'1\', \'0\', \'1\')', "('1', None, '1', '1', '0', '1')"]
```sql
SET debug_parallel_query = on;
SET parallel_setup_cost = 0;
SET parallel_tuple_cost = 0;
SET min_parallel_table_scan_size = 0;
SET min_parallel_index_scan_size = 0;
SET max_parallel_workers_per_gather = 2;
CREATE TABLE t (c0 timestamptz NOT NULL, c1 real NOT NULL, c2 "char", c3 int4, c4 jsonb, c5 date, c6 char(3), c7 real NOT NULL, c8 numeric NOT NULL, c9 int4range, c10 interval, c11 name, c12 date, c13 int8, c14 float8, j0 bool, c15 real, c16 oid, c17 int4 NOT NULL, c18 numeric, c19 text, c20 int4[], c21 int4range, c22 "char", c23 text NOT NULL, c24 interval, c25 float8, c26 name NOT NULL, c27 numeric, c28 timestamptz NOT NULL, id int4 NOT NULL, c29 interval, c30 timestamptz, vg0 bool GENERATED ALWAYS AS ((c2 IS NULL)) VIRTUAL, c31 bool NOT NULL, c32 date);
INSERT INTO t (c0, c1, c2, c3, c4, c5, c6, c7, c8, c9, c10, c11, c12, c13, c14, c15, c16, c17, c18, c19, c20, c21, c22, c23, c24, c25, c26, c27, c28, id, c29, c30, c31, c32, j0) SELECT ('2001-02-03 04:05:06+00'::timestamptz + ((g) % 10000) * interval '1 hour'), (((g) % 1000) / 8.0)::real, (CASE WHEN (g) > 700 OR ((((g)*4) % 4) <> 0) THEN NULL ELSE chr(65 + ((g) % 26))::"char" END), (CASE WHEN (g) > 700 OR ((((g)*5) + 2) % 3 = 0) THEN NULL ELSE ((((g)*131) % 100003) - 50000) END), (CASE WHEN (g) > 700 OR ((g) BETWEEN 160 AND 353) THEN NULL ELSE jsonb_build_object('k', (g), 'v', repeat('z', (g) % 20)) END), (CASE WHEN (g) > 700 OR ((g) BETWEEN 333 AND 527) THEN NULL ELSE ('2000-01-01'::date + ((g) % 5000)) END), (CASE WHEN (g) > 700 OR false THEN NULL ELSE lpad(((g) % 1000)::text, 3, '0')::char(3) END), (((g) % 1000) / 8.0)::real, (((g) % 9973) / 7.0)::numeric, (CASE WHEN (g) > 700 OR ((((g)*1) + 6) % 13 = 0) THEN NULL ELSE int4range((g) % 100, (g) % 100 + 10) END), (CASE WHEN (g) > 700 OR ((((g)*2) + 11) % 13 = 0) THEN NULL ELSE (((g) % 1000) * interval '1 minute 1 second') END), (CASE WHEN (g) > 700 OR false THEN NULL ELSE ('nm' || (g))::name END), (CASE WHEN (g) > 700 OR ((g) BETWEEN 224 AND 226) THEN NULL ELSE ('2000-01-01'::date + ((g) % 5000)) END), (CASE WHEN (g) > 700 OR ((g) BETWEEN 220 AND 253) THEN NULL ELSE ((((g)::int8*1000003) % 9000000000) - 4000000000) END), (CASE WHEN (g) > 700 OR false THEN NULL ELSE (CASE WHEN (g) % 41 = 0 THEN 'NaN'::float8 WHEN (g) % 43 = 0 THEN '-0'::float8 WHEN (g) % 47 = 0 THEN 'Infinity'::float8 ELSE ((g) * 1.25)::float8 END) END), (CASE WHEN (g) > 700 OR false THEN NULL ELSE (((g) % 1000) / 8.0)::real END), (CASE WHEN (g) > 700 OR ((((g)*1) + 2) % 5 = 0) THEN NULL ELSE (((g) % 70000))::oid END), ((((g)*131) % 100003) - 50000), (CASE WHEN (g) > 700 OR ((((g)*5) % 9) <> 0) THEN NULL ELSE (((g) % 9973) / 7.0)::numeric END), (CASE WHEN (g) > 700 OR ((((g)*9) + 10) % 11 = 0) THEN NULL ELSE (CASE WHEN (g) % 53 = 0 THEN repeat(md5((g)::text), 80) ELSE repeat('ab', (g) % 70) || (g)::text END) END), (CASE WHEN (g) > 700 OR ((((g)*3) + 3) % 13 = 0) THEN NULL ELSE ARRAY[(g), (g) % 7] END), (CASE WHEN (g) > 700 OR ((((g)*1) + 1) % 2 = 0) THEN NULL ELSE int4range((g) % 100, (g) % 100 + 10) END), (CASE WHEN (g) > 700 OR ((g) BETWEEN 373 AND 494) THEN NULL ELSE chr(65 + ((g) % 26))::"char" END), (CASE WHEN (g) % 53 = 0 THEN repeat(md5((g)::text), 80) ELSE repeat('ab', (g) % 70) || (g)::text END), (CASE WHEN (g) > 700 OR ((g) BETWEEN 261 AND 486) THEN NULL ELSE (((g) % 1000) * interval '1 minute 1 second') END), (CASE WHEN (g) > 700 OR ((((g)*6) + 12) % 13 = 0) THEN NULL ELSE (CASE WHEN (g) % 41 = 0 THEN 'NaN'::float8 WHEN (g) % 43 = 0 THEN '-0'::float8 WHEN (g) % 47 = 0 THEN 'Infinity'::float8 ELSE ((g) * 1.25)::float8 END) END), ('nm' || (g))::name, (CASE WHEN (g) > 700 OR ((((g)*7) + 3) % 5 = 0) THEN NULL ELSE (((g) % 9973) / 7.0)::numeric END), ('2001-02-03 04:05:06+00'::timestamptz + ((g) % 10000) * interval '1 hour'), (g), (CASE WHEN (g) > 700 OR ((((g)*4) + 1) % 3 = 0) THEN NULL ELSE (((g) % 1000) * interval '1 minute 1 second') END), (CASE WHEN (g) > 700 OR ((((g)*6) + 9) % 13 = 0) THEN NULL ELSE ('2001-02-03 04:05:06+00'::timestamptz + ((g
```
Before reporting: search the pgsql-bugs archive and `git log --grep` on master; reduce by hand; confirm on REL_19_STABLE/master.

## candidate_new - f_improve_performance_internal_row - hunt_pg4_f_improve_performance_internal_row_r3_scale

* kind: self_check in config `default`; signature: `self_check@default: ( select i , count ( i ) over ( partition by i order by i ) as i , sum ( i ) over ( order by i rows between N preceding and current row ) as i from i where ( i `
* detail: 300 rows, expected none: ["('1', None, '1', '1')", "('10', None, '10', '27')"]
```sql
CREATE TABLE t (c0 timestamptz NOT NULL, c1 real NOT NULL, c2 "char", c3 int4, c4 jsonb, c5 date, c6 char(3), c7 real NOT NULL, c8 numeric NOT NULL, c9 int4range, c10 interval, c11 name, c12 date, c13 int8, c14 float8, j0 bool, c15 real, c16 oid, c17 int4 NOT NULL, c18 numeric, c19 text, c20 int4[], c21 int4range, c22 "char", c23 text NOT NULL, c24 interval, c25 float8, c26 name NOT NULL, c27 numeric, c28 timestamptz NOT NULL, id int4 NOT NULL, c29 interval, c30 timestamptz, vg0 bool GENERATED ALWAYS AS ((c2 IS NULL)) VIRTUAL, c31 bool NOT NULL, c32 date);
INSERT INTO t (c0, c1, c2, c3, c4, c5, c6, c7, c8, c9, c10, c11, c12, c13, c14, c15, c16, c17, c18, c19, c20, c21, c22, c23, c24, c25, c26, c27, c28, id, c29, c30, c31, c32, j0) SELECT ('2001-02-03 04:05:06+00'::timestamptz + ((g) % 10000) * interval '1 hour'), (((g) % 1000) / 8.0)::real, (CASE WHEN (g) > 700 OR ((((g)*4) % 4) <> 0) THEN NULL ELSE chr(65 + ((g) % 26))::"char" END), (CASE WHEN (g) > 700 OR ((((g)*5) + 2) % 3 = 0) THEN NULL ELSE ((((g)*131) % 100003) - 50000) END), (CASE WHEN (g) > 700 OR ((g) BETWEEN 160 AND 353) THEN NULL ELSE jsonb_build_object('k', (g), 'v', repeat('z', (g) % 20)) END), (CASE WHEN (g) > 700 OR ((g) BETWEEN 333 AND 527) THEN NULL ELSE ('2000-01-01'::date + ((g) % 5000)) END), (CASE WHEN (g) > 700 OR false THEN NULL ELSE lpad(((g) % 1000)::text, 3, '0')::char(3) END), (((g) % 1000) / 8.0)::real, (((g) % 9973) / 7.0)::numeric, (CASE WHEN (g) > 700 OR ((((g)*1) + 6) % 13 = 0) THEN NULL ELSE int4range((g) % 100, (g) % 100 + 10) END), (CASE WHEN (g) > 700 OR ((((g)*2) + 11) % 13 = 0) THEN NULL ELSE (((g) % 1000) * interval '1 minute 1 second') END), (CASE WHEN (g) > 700 OR false THEN NULL ELSE ('nm' || (g))::name END), (CASE WHEN (g) > 700 OR ((g) BETWEEN 224 AND 226) THEN NULL ELSE ('2000-01-01'::date + ((g) % 5000)) END), (CASE WHEN (g) > 700 OR ((g) BETWEEN 220 AND 253) THEN NULL ELSE ((((g)::int8*1000003) % 9000000000) - 4000000000) END), (CASE WHEN (g) > 700 OR false THEN NULL ELSE (CASE WHEN (g) % 41 = 0 THEN 'NaN'::float8 WHEN (g) % 43 = 0 THEN '-0'::float8 WHEN (g) % 47 = 0 THEN 'Infinity'::float8 ELSE ((g) * 1.25)::float8 END) END), (CASE WHEN (g) > 700 OR false THEN NULL ELSE (((g) % 1000) / 8.0)::real END), (CASE WHEN (g) > 700 OR ((((g)*1) + 2) % 5 = 0) THEN NULL ELSE (((g) % 70000))::oid END), ((((g)*131) % 100003) - 50000), (CASE WHEN (g) > 700 OR ((((g)*5) % 9) <> 0) THEN NULL ELSE (((g) % 9973) / 7.0)::numeric END), (CASE WHEN (g) > 700 OR ((((g)*9) + 10) % 11 = 0) THEN NULL ELSE (CASE WHEN (g) % 53 = 0 THEN repeat(md5((g)::text), 80) ELSE repeat('ab', (g) % 70) || (g)::text END) END), (CASE WHEN (g) > 700 OR ((((g)*3) + 3) % 13 = 0) THEN NULL ELSE ARRAY[(g), (g) % 7] END), (CASE WHEN (g) > 700 OR ((((g)*1) + 1) % 2 = 0) THEN NULL ELSE int4range((g) % 100, (g) % 100 + 10) END), (CASE WHEN (g) > 700 OR ((g) BETWEEN 373 AND 494) THEN NULL ELSE chr(65 + ((g) % 26))::"char" END), (CASE WHEN (g) % 53 = 0 THEN repeat(md5((g)::text), 80) ELSE repeat('ab', (g) % 70) || (g)::text END), (CASE WHEN (g) > 700 OR ((g) BETWEEN 261 AND 486) THEN NULL ELSE (((g) % 1000) * interval '1 minute 1 second') END), (CASE WHEN (g) > 700 OR ((((g)*6) + 12) % 13 = 0) THEN NULL ELSE (CASE WHEN (g) % 41 = 0 THEN 'NaN'::float8 WHEN (g) % 43 = 0 THEN '-0'::float8 WHEN (g) % 47 = 0 THEN 'Infinity'::float8 ELSE ((g) * 1.25)::float8 END) END), ('nm' || (g))::name, (CASE WHEN (g) > 700 OR ((((g)*7) + 3) % 5 = 0) THEN NULL ELSE (((g) % 9973) / 7.0)::numeric END), ('2001-02-03 04:05:06+00'::timestamptz + ((g) % 10000) * interval '1 hour'), (g), (CASE WHEN (g) > 700 OR ((((g)*4) + 1) % 3 = 0) THEN NULL ELSE (((g) % 1000) * interval '1 minute 1 second') END), (CASE WHEN (g) > 700 OR ((((g)*6) + 9) % 13 = 0) THEN NULL ELSE ('2001-02-03 04:05:06+00'::timestamptz + ((g) % 10000) * interval '1 hour') END), (((g) % 3) = 0), (CASE WHEN (g) > 700 OR ((((g)*1) % 9) <> 0) THEN NULL ELSE ('2000-01-01'::date + ((g) % 5000)) END), (((g) % 3) = 0) FROM generate_series(1, 300) g;
A
```
Before reporting: search the pgsql-bugs archive and `git log --grep` on master; reduce by hand; confirm on REL_19_STABLE/master.

## candidate_new - f_improve_performance_internal_row - hunt_pg4_f_improve_performance_internal_row_r3_scale

* kind: self_check in config `parallel`; signature: `self_check@parallel: ( select i , count ( i ) over ( partition by i order by i ) as i , sum ( i ) over ( order by i rows between N preceding and current row ) as i from i where ( i `
* detail: 300 rows, expected none: ["('1', None, '1', '1')", "('10', None, '10', '27')"]
```sql
SET debug_parallel_query = on;
SET parallel_setup_cost = 0;
SET parallel_tuple_cost = 0;
SET min_parallel_table_scan_size = 0;
SET min_parallel_index_scan_size = 0;
SET max_parallel_workers_per_gather = 2;
CREATE TABLE t (c0 timestamptz NOT NULL, c1 real NOT NULL, c2 "char", c3 int4, c4 jsonb, c5 date, c6 char(3), c7 real NOT NULL, c8 numeric NOT NULL, c9 int4range, c10 interval, c11 name, c12 date, c13 int8, c14 float8, j0 bool, c15 real, c16 oid, c17 int4 NOT NULL, c18 numeric, c19 text, c20 int4[], c21 int4range, c22 "char", c23 text NOT NULL, c24 interval, c25 float8, c26 name NOT NULL, c27 numeric, c28 timestamptz NOT NULL, id int4 NOT NULL, c29 interval, c30 timestamptz, vg0 bool GENERATED ALWAYS AS ((c2 IS NULL)) VIRTUAL, c31 bool NOT NULL, c32 date);
INSERT INTO t (c0, c1, c2, c3, c4, c5, c6, c7, c8, c9, c10, c11, c12, c13, c14, c15, c16, c17, c18, c19, c20, c21, c22, c23, c24, c25, c26, c27, c28, id, c29, c30, c31, c32, j0) SELECT ('2001-02-03 04:05:06+00'::timestamptz + ((g) % 10000) * interval '1 hour'), (((g) % 1000) / 8.0)::real, (CASE WHEN (g) > 700 OR ((((g)*4) % 4) <> 0) THEN NULL ELSE chr(65 + ((g) % 26))::"char" END), (CASE WHEN (g) > 700 OR ((((g)*5) + 2) % 3 = 0) THEN NULL ELSE ((((g)*131) % 100003) - 50000) END), (CASE WHEN (g) > 700 OR ((g) BETWEEN 160 AND 353) THEN NULL ELSE jsonb_build_object('k', (g), 'v', repeat('z', (g) % 20)) END), (CASE WHEN (g) > 700 OR ((g) BETWEEN 333 AND 527) THEN NULL ELSE ('2000-01-01'::date + ((g) % 5000)) END), (CASE WHEN (g) > 700 OR false THEN NULL ELSE lpad(((g) % 1000)::text, 3, '0')::char(3) END), (((g) % 1000) / 8.0)::real, (((g) % 9973) / 7.0)::numeric, (CASE WHEN (g) > 700 OR ((((g)*1) + 6) % 13 = 0) THEN NULL ELSE int4range((g) % 100, (g) % 100 + 10) END), (CASE WHEN (g) > 700 OR ((((g)*2) + 11) % 13 = 0) THEN NULL ELSE (((g) % 1000) * interval '1 minute 1 second') END), (CASE WHEN (g) > 700 OR false THEN NULL ELSE ('nm' || (g))::name END), (CASE WHEN (g) > 700 OR ((g) BETWEEN 224 AND 226) THEN NULL ELSE ('2000-01-01'::date + ((g) % 5000)) END), (CASE WHEN (g) > 700 OR ((g) BETWEEN 220 AND 253) THEN NULL ELSE ((((g)::int8*1000003) % 9000000000) - 4000000000) END), (CASE WHEN (g) > 700 OR false THEN NULL ELSE (CASE WHEN (g) % 41 = 0 THEN 'NaN'::float8 WHEN (g) % 43 = 0 THEN '-0'::float8 WHEN (g) % 47 = 0 THEN 'Infinity'::float8 ELSE ((g) * 1.25)::float8 END) END), (CASE WHEN (g) > 700 OR false THEN NULL ELSE (((g) % 1000) / 8.0)::real END), (CASE WHEN (g) > 700 OR ((((g)*1) + 2) % 5 = 0) THEN NULL ELSE (((g) % 70000))::oid END), ((((g)*131) % 100003) - 50000), (CASE WHEN (g) > 700 OR ((((g)*5) % 9) <> 0) THEN NULL ELSE (((g) % 9973) / 7.0)::numeric END), (CASE WHEN (g) > 700 OR ((((g)*9) + 10) % 11 = 0) THEN NULL ELSE (CASE WHEN (g) % 53 = 0 THEN repeat(md5((g)::text), 80) ELSE repeat('ab', (g) % 70) || (g)::text END) END), (CASE WHEN (g) > 700 OR ((((g)*3) + 3) % 13 = 0) THEN NULL ELSE ARRAY[(g), (g) % 7] END), (CASE WHEN (g) > 700 OR ((((g)*1) + 1) % 2 = 0) THEN NULL ELSE int4range((g) % 100, (g) % 100 + 10) END), (CASE WHEN (g) > 700 OR ((g) BETWEEN 373 AND 494) THEN NULL ELSE chr(65 + ((g) % 26))::"char" END), (CASE WHEN (g) % 53 = 0 THEN repeat(md5((g)::text), 80) ELSE repeat('ab', (g) % 70) || (g)::text END), (CASE WHEN (g) > 700 OR ((g) BETWEEN 261 AND 486) THEN NULL ELSE (((g) % 1000) * interval '1 minute 1 second') END), (CASE WHEN (g) > 700 OR ((((g)*6) + 12) % 13 = 0) THEN NULL ELSE (CASE WHEN (g) % 41 = 0 THEN 'NaN'::float8 WHEN (g) % 43 = 0 THEN '-0'::float8 WHEN (g) % 47 = 0 THEN 'Infinity'::float8 ELSE ((g) * 1.25)::float8 END) END), ('nm' || (g))::name, (CASE WHEN (g) > 700 OR ((((g)*7) + 3) % 5 = 0) THEN NULL ELSE (((g) % 9973) / 7.0)::numeric END), ('2001-02-03 04:05:06+00'::timestamptz + ((g) % 10000) * interval '1 hour'), (g), (CASE WHEN (g) > 700 OR ((((g)*4) + 1) % 3 = 0) THEN NULL ELSE (((g) % 1000) * interval '1 minute 1 second') END), (CASE WHEN (g) > 700 OR ((((g)*6) + 9) % 13 = 0) THEN NULL ELSE ('2001-02-03 04:05:06+00'::timestamptz + ((g
```
Before reporting: search the pgsql-bugs archive and `git log --grep` on master; reduce by hand; confirm on REL_19_STABLE/master.

## candidate_new - f_improve_performance_internal_row - hunt_pg4_f_improve_performance_internal_row_r3_scale

* kind: self_check in config `default`; signature: `self_check@default: ( select i from i where case when i is null then false else i < > chr ( N + ( N ) % N ) : " char " end ) except all ( select i from i where case when i is null `
* detail: 385 rows, expected none: ["('00411460-f7c9-2d21-24a6-7ea0f4cb5f85', '-13459')", "('00ac8ed3-b432-7bdd-4ebb-ebcb2ba10a00', '-11730')"]
```sql
CREATE TABLE t (id int4 NOT NULL, j0 int4range, c0 int2, vg0 bool GENERATED ALWAYS AS ((c0 IS NULL)) VIRTUAL);
INSERT INTO t (id, c0, j0) SELECT (g), (CASE WHEN (g) > 700 OR ((g) BETWEEN 347 AND 408) THEN NULL ELSE ((((g)*7) % 32000) - 16000)::int2 END), int4range((g) % 100, (g) % 100 + 10) FROM generate_series(1, 300) g;
ALTER TABLE t DROP COLUMN j0;
ALTER TABLE t ADD COLUMN c1 char(3) DEFAULT 'zzz'::char(3) NOT NULL;
ALTER TABLE t ADD COLUMN c2 name DEFAULT repeat('q', 63)::name NOT NULL;
ALTER TABLE t ADD COLUMN c3 int4 DEFAULT 0;
ALTER TABLE t ADD COLUMN c4 "char" DEFAULT 'z'::"char";
ALTER TABLE t ADD COLUMN c5 interval DEFAULT interval '178000000 years' NOT NULL;
ALTER TABLE t ADD COLUMN c6 int2 DEFAULT 0::int2;
ALTER TABLE t ADD COLUMN c7 int2 DEFAULT 32767::int2;
ALTER TABLE t ADD COLUMN c8 "char";
ALTER TABLE t ADD COLUMN c9 uuid DEFAULT '00000000-0000-0000-0000-000000000000'::uuid;
ALTER TABLE t ADD COLUMN c10 int4range;
ALTER TABLE t ADD COLUMN c11 int4[] DEFAULT ARRAY[NULL::int4] NOT NULL;
ALTER TABLE t ADD COLUMN c12 uuid;
ALTER TABLE t ADD COLUMN c13 jsonb DEFAULT '{}'::jsonb NOT NULL;
ALTER TABLE t ADD COLUMN c14 text DEFAULT '' NOT NULL;
ALTER TABLE t ADD COLUMN c15 text;
ALTER TABLE t ADD COLUMN c16 real DEFAULT '-Infinity'::real;
ALTER TABLE t ADD COLUMN c17 "char" DEFAULT 'z'::"char";
ALTER TABLE t ADD COLUMN c18 oid DEFAULT 4294967295::oid NOT NULL;
ALTER TABLE t ADD COLUMN c19 "char";
ALTER TABLE t ADD COLUMN c20 int8 DEFAULT 9223372036854775807::int8 NOT NULL;
ALTER TABLE t ADD COLUMN c21 "char" DEFAULT 'z'::"char";
ALTER TABLE t ADD COLUMN c22 date;
ALTER TABLE t ADD COLUMN c23 timestamptz DEFAULT '2000-01-01 00:00:00+00'::timestamptz NOT NULL;
ALTER TABLE t ADD COLUMN c24 int2 DEFAULT (-32768)::int2;
ALTER TABLE t ADD COLUMN c25 uuid DEFAULT 'ffffffff-ffff-ffff-ffff-ffffffffffff'::uuid;
ALTER TABLE t ADD COLUMN c26 int8;
ALTER TABLE t ADD COLUMN c27 uuid DEFAULT '00000000-0000-0000-0000-000000000000'::uuid;
ALTER TABLE t ADD COLUMN c28 oid DEFAULT 0::oid;
ALTER TABLE t ADD COLUMN c29 timetz DEFAULT '23:59:59-15:59'::timetz;
ALTER TABLE t ADD COLUMN c30 int4[] DEFAULT ARRAY[NULL::int4];
ALTER TABLE t ADD COLUMN c31 timestamptz DEFAULT 'infinity'::timestamptz;
ALTER TABLE t ADD COLUMN c32 bytea DEFAULT ''::bytea;
ALTER TABLE t ADD COLUMN c33 bool DEFAULT false;
ALTER TABLE t ADD COLUMN c34 float8;
ALTER TABLE t ADD COLUMN c35 int4[] DEFAULT ARRAY[NULL::int4];
ALTER TABLE t ADD COLUMN c36 bytea;
ALTER TABLE t ADD COLUMN c37 bytea DEFAULT ''::bytea;
ALTER TABLE t ADD COLUMN c38 interval DEFAULT interval '178000000 years';
ALTER TABLE t ADD COLUMN c39 date DEFAULT 'infinity'::date;
ALTER TABLE t ADD COLUMN c40 timestamptz DEFAULT 'infinity'::timestamptz;
ALTER TABLE t ADD COLUMN c41 int4 DEFAULT (-2147483648)::int4 NOT NULL;
ALTER TABLE t ADD COLUMN c42 int8 DEFAULT 0::int8;
ALTER TABLE t ADD COLUMN c43 int2 DEFAULT (-32768)::int2 NOT NULL;
ALTER TABLE t ADD COLUMN c44 int8;
ALTER TABLE t ADD COLUMN c45 bool DEFAULT true NOT NULL;
ALTER TABLE t ADD COLUMN c46 char(3) DEFAULT '   '::char(3) NOT NULL;
ALTER TABLE t ADD COLUMN c47 interval;
ALTER TABLE t ADD COLUMN c48 timetz DEFAULT '00:00:00+15:59'::timetz NOT NULL;
ALTER TABLE t ADD COLUMN c49 uuid;
ALTER TABLE t ADD COLUMN c50 int4 DEFAULT 0;
ALTER TABLE t ADD COLUMN c51 date DEFAULT '4713-01-01 BC'::date;
ALTER TABLE t ADD COLUMN c52 interval DEFAULT interval '178000000 years';
ALTER TABLE t ADD COLUMN c53 interval DEFAULT interval '178000000 years';
ALTER TABLE t ADD COLUMN c54 int4range;
ALTER TABLE t ADD COLUMN c55 date;
ALTER TABLE t ADD COLUMN c56 real DEFAULT '-Infinity'::real;
ALTER TABLE t ADD COLUMN c57 int2 DEFAULT (-32768)::int2;
INSERT INTO t (id, c0, c1, c2, c3, c4, c5, c6, c7, c8, c9, c10, c11, c12, c13, c14, c15, c16, c17, c18, c19, c20, c21, c22, c23, c24, c25, c26, c27, c28, c29, c30, c31, c32, c33, c34, c35, c36, c37, c38, c39, c40, c41, c42, c43, c44, c45, c46, c47, c48, c49, c50, c51, c52, c53, c54, c55, c56, c57) SELECT (g), (CASE WHEN
```
Before reporting: search the pgsql-bugs archive and `git log --grep` on master; reduce by hand; confirm on REL_19_STABLE/master.

## candidate_new - f_improve_performance_internal_row - hunt_pg4_f_improve_performance_internal_row_r3_scale

* kind: self_check in config `parallel`; signature: `self_check@parallel: ( select i from i where case when i is null then false else i < > chr ( N + ( N ) % N ) : " char " end ) except all ( select i from i where case when i is null `
* detail: 385 rows, expected none: ["('00411460-f7c9-2d21-24a6-7ea0f4cb5f85', '-13459')", "('00ac8ed3-b432-7bdd-4ebb-ebcb2ba10a00', '-11730')"]
```sql
SET debug_parallel_query = on;
SET parallel_setup_cost = 0;
SET parallel_tuple_cost = 0;
SET min_parallel_table_scan_size = 0;
SET min_parallel_index_scan_size = 0;
SET max_parallel_workers_per_gather = 2;
CREATE TABLE t (id int4 NOT NULL, j0 int4range, c0 int2, vg0 bool GENERATED ALWAYS AS ((c0 IS NULL)) VIRTUAL);
INSERT INTO t (id, c0, j0) SELECT (g), (CASE WHEN (g) > 700 OR ((g) BETWEEN 347 AND 408) THEN NULL ELSE ((((g)*7) % 32000) - 16000)::int2 END), int4range((g) % 100, (g) % 100 + 10) FROM generate_series(1, 300) g;
ALTER TABLE t DROP COLUMN j0;
ALTER TABLE t ADD COLUMN c1 char(3) DEFAULT 'zzz'::char(3) NOT NULL;
ALTER TABLE t ADD COLUMN c2 name DEFAULT repeat('q', 63)::name NOT NULL;
ALTER TABLE t ADD COLUMN c3 int4 DEFAULT 0;
ALTER TABLE t ADD COLUMN c4 "char" DEFAULT 'z'::"char";
ALTER TABLE t ADD COLUMN c5 interval DEFAULT interval '178000000 years' NOT NULL;
ALTER TABLE t ADD COLUMN c6 int2 DEFAULT 0::int2;
ALTER TABLE t ADD COLUMN c7 int2 DEFAULT 32767::int2;
ALTER TABLE t ADD COLUMN c8 "char";
ALTER TABLE t ADD COLUMN c9 uuid DEFAULT '00000000-0000-0000-0000-000000000000'::uuid;
ALTER TABLE t ADD COLUMN c10 int4range;
ALTER TABLE t ADD COLUMN c11 int4[] DEFAULT ARRAY[NULL::int4] NOT NULL;
ALTER TABLE t ADD COLUMN c12 uuid;
ALTER TABLE t ADD COLUMN c13 jsonb DEFAULT '{}'::jsonb NOT NULL;
ALTER TABLE t ADD COLUMN c14 text DEFAULT '' NOT NULL;
ALTER TABLE t ADD COLUMN c15 text;
ALTER TABLE t ADD COLUMN c16 real DEFAULT '-Infinity'::real;
ALTER TABLE t ADD COLUMN c17 "char" DEFAULT 'z'::"char";
ALTER TABLE t ADD COLUMN c18 oid DEFAULT 4294967295::oid NOT NULL;
ALTER TABLE t ADD COLUMN c19 "char";
ALTER TABLE t ADD COLUMN c20 int8 DEFAULT 9223372036854775807::int8 NOT NULL;
ALTER TABLE t ADD COLUMN c21 "char" DEFAULT 'z'::"char";
ALTER TABLE t ADD COLUMN c22 date;
ALTER TABLE t ADD COLUMN c23 timestamptz DEFAULT '2000-01-01 00:00:00+00'::timestamptz NOT NULL;
ALTER TABLE t ADD COLUMN c24 int2 DEFAULT (-32768)::int2;
ALTER TABLE t ADD COLUMN c25 uuid DEFAULT 'ffffffff-ffff-ffff-ffff-ffffffffffff'::uuid;
ALTER TABLE t ADD COLUMN c26 int8;
ALTER TABLE t ADD COLUMN c27 uuid DEFAULT '00000000-0000-0000-0000-000000000000'::uuid;
ALTER TABLE t ADD COLUMN c28 oid DEFAULT 0::oid;
ALTER TABLE t ADD COLUMN c29 timetz DEFAULT '23:59:59-15:59'::timetz;
ALTER TABLE t ADD COLUMN c30 int4[] DEFAULT ARRAY[NULL::int4];
ALTER TABLE t ADD COLUMN c31 timestamptz DEFAULT 'infinity'::timestamptz;
ALTER TABLE t ADD COLUMN c32 bytea DEFAULT ''::bytea;
ALTER TABLE t ADD COLUMN c33 bool DEFAULT false;
ALTER TABLE t ADD COLUMN c34 float8;
ALTER TABLE t ADD COLUMN c35 int4[] DEFAULT ARRAY[NULL::int4];
ALTER TABLE t ADD COLUMN c36 bytea;
ALTER TABLE t ADD COLUMN c37 bytea DEFAULT ''::bytea;
ALTER TABLE t ADD COLUMN c38 interval DEFAULT interval '178000000 years';
ALTER TABLE t ADD COLUMN c39 date DEFAULT 'infinity'::date;
ALTER TABLE t ADD COLUMN c40 timestamptz DEFAULT 'infinity'::timestamptz;
ALTER TABLE t ADD COLUMN c41 int4 DEFAULT (-2147483648)::int4 NOT NULL;
ALTER TABLE t ADD COLUMN c42 int8 DEFAULT 0::int8;
ALTER TABLE t ADD COLUMN c43 int2 DEFAULT (-32768)::int2 NOT NULL;
ALTER TABLE t ADD COLUMN c44 int8;
ALTER TABLE t ADD COLUMN c45 bool DEFAULT true NOT NULL;
ALTER TABLE t ADD COLUMN c46 char(3) DEFAULT '   '::char(3) NOT NULL;
ALTER TABLE t ADD COLUMN c47 interval;
ALTER TABLE t ADD COLUMN c48 timetz DEFAULT '00:00:00+15:59'::timetz NOT NULL;
ALTER TABLE t ADD COLUMN c49 uuid;
ALTER TABLE t ADD COLUMN c50 int4 DEFAULT 0;
ALTER TABLE t ADD COLUMN c51 date DEFAULT '4713-01-01 BC'::date;
ALTER TABLE t ADD COLUMN c52 interval DEFAULT interval '178000000 years';
ALTER TABLE t ADD COLUMN c53 interval DEFAULT interval '178000000 years';
ALTER TABLE t ADD COLUMN c54 int4range;
ALTER TABLE t ADD COLUMN c55 date;
ALTER TABLE t ADD COLUMN c56 real DEFAULT '-Infinity'::real;
ALTER TABLE t ADD COLUMN c57 int2 DEFAULT (-32768)::int2;
INSERT INTO t (id, c0, c1, c2, c3, c4, c5, c6, c7, c8, c9, c10, c11, c12, c13, c14, c15, c16, c17, c18, c19, c20, c
```
Before reporting: search the pgsql-bugs archive and `git log --grep` on master; reduce by hand; confirm on REL_19_STABLE/master.

## candidate_new - f_perform_earlier_constant_folding - hunt_pg4_f_perform_earlier_constant_folding_r1

* kind: self_check in config `default`; signature: `self_check@default: ( select i , case when exists ( select N from i where i = i and coalesce ( i , - N ) = - N and i < N ) then N when i > N then N else N end as i from i except al`
* detail: 280 rows, expected none: ["('1004', '1')", "('1004', '2')"]
```sql
CREATE TABLE t (id int PRIMARY KEY, x int, k int NOT NULL, s text);
INSERT INTO t SELECT g, CASE WHEN g % 13 = 0 THEN NULL ELSE (g % 10) - 4 END, g % 9, CASE WHEN g % 4 = 0 THEN NULL ELSE 's' || (g % 11) END FROM generate_series(1, 1500) g;
INSERT INTO t VALUES (1501, 0, 0, NULL), (1502, (-2147483648)::integer, 1, 'x'), (1503, 2147483646, 2, '');
ANALYZE t;
CREATE TABLE vgp (a int NOT NULL, c int GENERATED ALWAYS AS (nullif(a, 0)) VIRTUAL NOT NULL, cb bool GENERATED ALWAYS AS (nullif(a, 0) > 3) VIRTUAL NOT NULL, d int) PARTITION BY RANGE (a);
CREATE TABLE vgp0 PARTITION OF vgp (c GENERATED ALWAYS AS (a + 1) VIRTUAL, cb GENERATED ALWAYS AS (a > 3) VIRTUAL) FOR VALUES FROM (-1) TO (1);
CREATE TABLE vgplo PARTITION OF vgp FOR VALUES FROM (MINVALUE) TO (-1);
CREATE TABLE vgphi PARTITION OF vgp FOR VALUES FROM (1) TO (MAXVALUE);
INSERT INTO vgp (a, d) SELECT (g % 16) - 3, CASE WHEN g % 5 = 0 THEN NULL ELSE g END FROM generate_series(1, 200) g;
INSERT INTO vgp (a, d) VALUES (0, NULL), (0, 7), (0, 7), (2147483646, NULL), (-2147483647, 1);
ANALYZE vgp;
CREATE TABLE ip (a int, b int, NOT NULL a NO INHERIT);
CREATE TABLE ic (e int) INHERITS (ip);
INSERT INTO ip SELECT g, g % 12 - 3 FROM generate_series(1, 300) g;
INSERT INTO ic SELECT CASE WHEN g % 3 = 0 THEN NULL ELSE g END, g % 12 - 3, g FROM generate_series(1, 300) g;
ANALYZE ip;
ANALYZE ic;
(SELECT t.id, CASE WHEN EXISTS (SELECT 1 FROM vgp v WHERE t.x = v.a AND coalesce(v.c, -99) = -99 AND v.a < 2147483647) THEN 1 WHEN t.k > 4 THEN 2 ELSE 3 END AS r FROM t EXCEPT ALL SELECT t.id, CASE WHEN EXISTS (SELECT 1 FROM vgp v WHERE t.x = v.a AND coalesce(nullif(v.a, 0), -99) = -99 AND v.a < 2147483647) THEN 1 WHEN t.k > 4 THEN 2 ELSE 3 END AS r FROM t) UNION ALL (SELECT t.id, CASE WHEN EXISTS (SELECT 1 FROM vgp v WHERE t.x = v.a AND coalesce(nullif(v.a, 0), -99) = -99 AND v.a < 2147483647) THEN 1 WHEN t.k > 4 THEN 2 ELSE 3 END AS r FROM t EXCEPT ALL SELECT t.id, CASE WHEN EXISTS (SELECT 1 FROM vgp v WHERE t.x = v.a AND coalesce(v.c, -99) = -99 AND v.a < 2147483647) THEN 1 WHEN t.k > 4 THEN 2 ELSE 3 END AS r FROM t);
```
Before reporting: search the pgsql-bugs archive and `git log --grep` on master; reduce by hand; confirm on REL_19_STABLE/master.

## candidate_new - f_perform_earlier_constant_folding - hunt_pg4_f_perform_earlier_constant_folding_r1

* kind: self_check in config `parallel`; signature: `self_check@parallel: ( select i , case when exists ( select N from i where i = i and coalesce ( i , - N ) = - N and i < N ) then N when i > N then N else N end as i from i except al`
* detail: 280 rows, expected none: ["('1004', '1')", "('1004', '2')"]
```sql
SET debug_parallel_query = on;
SET parallel_setup_cost = 0;
SET parallel_tuple_cost = 0;
SET min_parallel_table_scan_size = 0;
SET min_parallel_index_scan_size = 0;
SET max_parallel_workers_per_gather = 2;
CREATE TABLE t (id int PRIMARY KEY, x int, k int NOT NULL, s text);
INSERT INTO t SELECT g, CASE WHEN g % 13 = 0 THEN NULL ELSE (g % 10) - 4 END, g % 9, CASE WHEN g % 4 = 0 THEN NULL ELSE 's' || (g % 11) END FROM generate_series(1, 1500) g;
INSERT INTO t VALUES (1501, 0, 0, NULL), (1502, (-2147483648)::integer, 1, 'x'), (1503, 2147483646, 2, '');
ANALYZE t;
CREATE TABLE vgp (a int NOT NULL, c int GENERATED ALWAYS AS (nullif(a, 0)) VIRTUAL NOT NULL, cb bool GENERATED ALWAYS AS (nullif(a, 0) > 3) VIRTUAL NOT NULL, d int) PARTITION BY RANGE (a);
CREATE TABLE vgp0 PARTITION OF vgp (c GENERATED ALWAYS AS (a + 1) VIRTUAL, cb GENERATED ALWAYS AS (a > 3) VIRTUAL) FOR VALUES FROM (-1) TO (1);
CREATE TABLE vgplo PARTITION OF vgp FOR VALUES FROM (MINVALUE) TO (-1);
CREATE TABLE vgphi PARTITION OF vgp FOR VALUES FROM (1) TO (MAXVALUE);
INSERT INTO vgp (a, d) SELECT (g % 16) - 3, CASE WHEN g % 5 = 0 THEN NULL ELSE g END FROM generate_series(1, 200) g;
INSERT INTO vgp (a, d) VALUES (0, NULL), (0, 7), (0, 7), (2147483646, NULL), (-2147483647, 1);
ANALYZE vgp;
CREATE TABLE ip (a int, b int, NOT NULL a NO INHERIT);
CREATE TABLE ic (e int) INHERITS (ip);
INSERT INTO ip SELECT g, g % 12 - 3 FROM generate_series(1, 300) g;
INSERT INTO ic SELECT CASE WHEN g % 3 = 0 THEN NULL ELSE g END, g % 12 - 3, g FROM generate_series(1, 300) g;
ANALYZE ip;
ANALYZE ic;
(SELECT t.id, CASE WHEN EXISTS (SELECT 1 FROM vgp v WHERE t.x = v.a AND coalesce(v.c, -99) = -99 AND v.a < 2147483647) THEN 1 WHEN t.k > 4 THEN 2 ELSE 3 END AS r FROM t EXCEPT ALL SELECT t.id, CASE WHEN EXISTS (SELECT 1 FROM vgp v WHERE t.x = v.a AND coalesce(nullif(v.a, 0), -99) = -99 AND v.a < 2147483647) THEN 1 WHEN t.k > 4 THEN 2 ELSE 3 END AS r FROM t) UNION ALL (SELECT t.id, CASE WHEN EXISTS (SELECT 1 FROM vgp v WHERE t.x = v.a AND coalesce(nullif(v.a, 0), -99) = -99 AND v.a < 2147483647) THEN 1 WHEN t.k > 4 THEN 2 ELSE 3 END AS r FROM t EXCEPT ALL SELECT t.id, CASE WHEN EXISTS (SELECT 1 FROM vgp v WHERE t.x = v.a AND coalesce(v.c, -99) = -99 AND v.a < 2147483647) THEN 1 WHEN t.k > 4 THEN 2 ELSE 3 END AS r FROM t);
```
Before reporting: search the pgsql-bugs archive and `git log --grep` on master; reduce by hand; confirm on REL_19_STABLE/master.

## candidate_new - f_perform_earlier_constant_folding - hunt_pg4_f_perform_earlier_constant_folding_r1

* kind: norec_diff in config `norec`; signature: `norec_diff@norec: select sum ( case when i < N or exists ( select N from i as i where i = i and not i is false ) then N else N end ) from i`
* detail: norec p=t.k < 0 OR EXISTS(SELECT 1 FROM vgp AS v WHERE v.a = t.x AND NOT v.cb IS FALSE): count 624 vs sum(case) 694
```sql
CREATE TABLE t (id int PRIMARY KEY, x int, k int NOT NULL, s text);
INSERT INTO t SELECT g, CASE WHEN g % 13 = 0 THEN NULL ELSE (g % 20) - 4 END, g % 9, CASE WHEN g % 4 = 0 THEN NULL ELSE 's' || (g % 11) END FROM generate_series(1, 1500) g;
INSERT INTO t VALUES (1501, 0, 0, NULL), (1502, (-2147483648)::integer, 1, 'x'), (1503, 2147483646, 2, '');
ANALYZE t;
CREATE TABLE vgp (a int NOT NULL, c int GENERATED ALWAYS AS (nullif(a, 0)) VIRTUAL NOT NULL, cb bool GENERATED ALWAYS AS (nullif(a, 0) > 3) VIRTUAL NOT NULL, d int) PARTITION BY LIST (a);
CREATE TABLE vgp0 PARTITION OF vgp (c GENERATED ALWAYS AS (a + 1) VIRTUAL, cb GENERATED ALWAYS AS (a > 3) VIRTUAL) FOR VALUES IN (0);
CREATE TABLE vgpd PARTITION OF vgp DEFAULT;
INSERT INTO vgp (a, d) SELECT (g % 16) - 3, CASE WHEN g % 5 = 0 THEN NULL ELSE g END FROM generate_series(1, 200) g;
INSERT INTO vgp (a, d) VALUES (0, NULL), (0, 7), (0, 7), (2147483646, NULL), (-2147483647, 1);
ANALYZE vgp;
CREATE TABLE ip (a int, b int, NOT NULL a NO INHERIT);
CREATE TABLE ic (e int) INHERITS (ip);
INSERT INTO ip SELECT g, g % 12 - 3 FROM generate_series(1, 300) g;
INSERT INTO ic SELECT CASE WHEN g % 3 = 0 THEN NULL ELSE g END, g % 12 - 3, g FROM generate_series(1, 300) g;
ANALYZE ip;
ANALYZE ic;
SELECT COUNT(*) FROM t WHERE t.k < 0 OR EXISTS(SELECT 1 FROM vgp AS v WHERE v.a = t.x AND NOT v.cb IS FALSE);
SELECT SUM(CASE WHEN t.k < 0 OR EXISTS(SELECT 1 FROM vgp AS v WHERE v.a = t.x AND NOT v.cb IS FALSE) THEN 1 ELSE 0 END) FROM t;
```
Before reporting: search the pgsql-bugs archive and `git log --grep` on master; reduce by hand; confirm on REL_19_STABLE/master.

## candidate_new - f_perform_earlier_constant_folding - hunt_pg4_f_perform_earlier_constant_folding_r1

* kind: self_check in config `default`; signature: `self_check@default: ( select i , exists ( select N from i where i = i and i is not false ) as i from i where i is not null or i = N except all select i , exists ( select N from i w`
* detail: 140 rows, expected none: ["('1004', '0', 'f')", "('1004', '0', 't')"]
```sql
CREATE TABLE t (id int PRIMARY KEY, x int, k int NOT NULL, s text);
INSERT INTO t SELECT g, CASE WHEN g % 13 = 0 THEN NULL ELSE (g % 20) - 4 END, g % 9, CASE WHEN g % 4 = 0 THEN NULL ELSE 's' || (g % 11) END FROM generate_series(1, 1500) g;
INSERT INTO t VALUES (1501, 0, 0, NULL), (1502, (-2147483648)::integer, 1, 'x'), (1503, 2147483646, 2, '');
ANALYZE t;
CREATE TABLE vgp (a int NOT NULL, c int GENERATED ALWAYS AS (nullif(a, 0)) VIRTUAL NOT NULL, cb bool GENERATED ALWAYS AS (nullif(a, 0) > 3) VIRTUAL NOT NULL, d int) PARTITION BY LIST (a);
CREATE TABLE vgp0 PARTITION OF vgp (c GENERATED ALWAYS AS (a + 1) VIRTUAL, cb GENERATED ALWAYS AS (a > 3) VIRTUAL) FOR VALUES IN (0);
CREATE TABLE vgpd PARTITION OF vgp DEFAULT;
INSERT INTO vgp (a, d) SELECT (g % 16) - 3, CASE WHEN g % 5 = 0 THEN NULL ELSE g END FROM generate_series(1, 200) g;
INSERT INTO vgp (a, d) VALUES (0, NULL), (0, 7), (0, 7), (2147483646, NULL), (-2147483647, 1);
ANALYZE vgp;
CREATE TABLE ip (a int, b int, NOT NULL a NO INHERIT);
CREATE TABLE ic (e int) INHERITS (ip);
INSERT INTO ip SELECT g, g % 12 - 3 FROM generate_series(1, 300) g;
INSERT INTO ic SELECT CASE WHEN g % 3 = 0 THEN NULL ELSE g END, g % 12 - 3, g FROM generate_series(1, 300) g;
ANALYZE ip;
ANALYZE ic;
(SELECT t.id, t.x, EXISTS (SELECT 1 FROM vgp v WHERE v.a = t.x AND v.cb IS NOT FALSE) AS e FROM t WHERE t.x IS NOT NULL OR t.k = 0 EXCEPT ALL SELECT t.id, t.x, EXISTS (SELECT 1 FROM vgp v WHERE v.a = t.x AND (nullif(v.a, 0) > 3) IS NOT FALSE) AS e FROM t WHERE t.x IS NOT NULL OR t.k = 0) UNION ALL (SELECT t.id, t.x, EXISTS (SELECT 1 FROM vgp v WHERE v.a = t.x AND (nullif(v.a, 0) > 3) IS NOT FALSE) AS e FROM t WHERE t.x IS NOT NULL OR t.k = 0 EXCEPT ALL SELECT t.id, t.x, EXISTS (SELECT 1 FROM vgp v WHERE v.a = t.x AND v.cb IS NOT FALSE) AS e FROM t WHERE t.x IS NOT NULL OR t.k = 0);
```
Before reporting: search the pgsql-bugs archive and `git log --grep` on master; reduce by hand; confirm on REL_19_STABLE/master.

## candidate_new - f_perform_earlier_constant_folding - hunt_pg4_f_perform_earlier_constant_folding_r1

* kind: self_check in config `parallel`; signature: `self_check@parallel: ( select i , exists ( select N from i where i = i and i is not false ) as i from i where i is not null or i = N except all select i , exists ( select N from i w`
* detail: 140 rows, expected none: ["('1004', '0', 'f')", "('1004', '0', 't')"]
```sql
SET debug_parallel_query = on;
SET parallel_setup_cost = 0;
SET parallel_tuple_cost = 0;
SET min_parallel_table_scan_size = 0;
SET min_parallel_index_scan_size = 0;
SET max_parallel_workers_per_gather = 2;
CREATE TABLE t (id int PRIMARY KEY, x int, k int NOT NULL, s text);
INSERT INTO t SELECT g, CASE WHEN g % 13 = 0 THEN NULL ELSE (g % 20) - 4 END, g % 9, CASE WHEN g % 4 = 0 THEN NULL ELSE 's' || (g % 11) END FROM generate_series(1, 1500) g;
INSERT INTO t VALUES (1501, 0, 0, NULL), (1502, (-2147483648)::integer, 1, 'x'), (1503, 2147483646, 2, '');
ANALYZE t;
CREATE TABLE vgp (a int NOT NULL, c int GENERATED ALWAYS AS (nullif(a, 0)) VIRTUAL NOT NULL, cb bool GENERATED ALWAYS AS (nullif(a, 0) > 3) VIRTUAL NOT NULL, d int) PARTITION BY LIST (a);
CREATE TABLE vgp0 PARTITION OF vgp (c GENERATED ALWAYS AS (a + 1) VIRTUAL, cb GENERATED ALWAYS AS (a > 3) VIRTUAL) FOR VALUES IN (0);
CREATE TABLE vgpd PARTITION OF vgp DEFAULT;
INSERT INTO vgp (a, d) SELECT (g % 16) - 3, CASE WHEN g % 5 = 0 THEN NULL ELSE g END FROM generate_series(1, 200) g;
INSERT INTO vgp (a, d) VALUES (0, NULL), (0, 7), (0, 7), (2147483646, NULL), (-2147483647, 1);
ANALYZE vgp;
CREATE TABLE ip (a int, b int, NOT NULL a NO INHERIT);
CREATE TABLE ic (e int) INHERITS (ip);
INSERT INTO ip SELECT g, g % 12 - 3 FROM generate_series(1, 300) g;
INSERT INTO ic SELECT CASE WHEN g % 3 = 0 THEN NULL ELSE g END, g % 12 - 3, g FROM generate_series(1, 300) g;
ANALYZE ip;
ANALYZE ic;
(SELECT t.id, t.x, EXISTS (SELECT 1 FROM vgp v WHERE v.a = t.x AND v.cb IS NOT FALSE) AS e FROM t WHERE t.x IS NOT NULL OR t.k = 0 EXCEPT ALL SELECT t.id, t.x, EXISTS (SELECT 1 FROM vgp v WHERE v.a = t.x AND (nullif(v.a, 0) > 3) IS NOT FALSE) AS e FROM t WHERE t.x IS NOT NULL OR t.k = 0) UNION ALL (SELECT t.id, t.x, EXISTS (SELECT 1 FROM vgp v WHERE v.a = t.x AND (nullif(v.a, 0) > 3) IS NOT FALSE) AS e FROM t WHERE t.x IS NOT NULL OR t.k = 0 EXCEPT ALL SELECT t.id, t.x, EXISTS (SELECT 1 FROM vgp v WHERE v.a = t.x AND v.cb IS NOT FALSE) AS e FROM t WHERE t.x IS NOT NULL OR t.k = 0);
```
Before reporting: search the pgsql-bugs archive and `git log --grep` on master; reduce by hand; confirm on REL_19_STABLE/master.

## candidate_new - f_perform_earlier_constant_folding - hunt_pg4_f_perform_earlier_constant_folding_r1

* kind: norec_diff in config `norec`; signature: `norec_diff@norec: select sum ( case when i < N or not exists ( select N from i as i where i = i and i is not null and i is distinct from - N ) then N else N end ) from i`
* detail: norec p=t.k < 2 OR NOT EXISTS(SELECT 1 FROM vgp AS v WHERE t.x = v.a AND v.c IS NOT NULL AND v.d IS DISTINCT FROM -1): count 1670 vs sum(case) 1926
```sql
CREATE TABLE t (id int PRIMARY KEY, x int, k int NOT NULL, s text);
INSERT INTO t SELECT g, CASE WHEN g % 13 = 0 THEN NULL ELSE (g % 14) - 4 END, g % 9, CASE WHEN g % 4 = 0 THEN NULL ELSE 's' || (g % 11) END FROM generate_series(1, 5000) g;
INSERT INTO t VALUES (5001, 0, 0, NULL), (5002, (-2147483648)::integer, 1, 'x'), (5003, 2147483646, 2, '');
ANALYZE t;
CREATE TABLE vgp (a int NOT NULL, c int GENERATED ALWAYS AS (nullif(a, 0)) VIRTUAL NOT NULL, cb bool GENERATED ALWAYS AS (nullif(a, 0) > 3) VIRTUAL NOT NULL, d int) PARTITION BY RANGE (a);
CREATE TABLE vgp0 PARTITION OF vgp (c GENERATED ALWAYS AS (a + 1) VIRTUAL, cb GENERATED ALWAYS AS (a > 3) VIRTUAL) FOR VALUES FROM (-1) TO (1);
CREATE TABLE vgplo PARTITION OF vgp FOR VALUES FROM (MINVALUE) TO (-1);
CREATE TABLE vgphi PARTITION OF vgp FOR VALUES FROM (1) TO (MAXVALUE);
INSERT INTO vgp (a, d) SELECT (g % 24) - 3, CASE WHEN g % 5 = 0 THEN NULL ELSE g END FROM generate_series(1, 200) g;
INSERT INTO vgp (a, d) VALUES (0, NULL), (0, 7), (0, 7), (2147483646, NULL), (-2147483647, 1);
ANALYZE vgp;
CREATE TABLE ip (a int, b int, NOT NULL a NO INHERIT);
CREATE TABLE ic (e int) INHERITS (ip);
INSERT INTO ip SELECT g, g % 12 - 3 FROM generate_series(1, 300) g;
INSERT INTO ic SELECT CASE WHEN g % 3 = 0 THEN NULL ELSE g END, g % 12 - 3, g FROM generate_series(1, 300) g;
ANALYZE ip;
ANALYZE ic;
SELECT COUNT(*) FROM t WHERE t.k < 2 OR NOT EXISTS(SELECT 1 FROM vgp AS v WHERE t.x = v.a AND v.c IS NOT NULL AND v.d IS DISTINCT FROM -1);
SELECT SUM(CASE WHEN t.k < 2 OR NOT EXISTS(SELECT 1 FROM vgp AS v WHERE t.x = v.a AND v.c IS NOT NULL AND v.d IS DISTINCT FROM -1) THEN 1 ELSE 0 END) FROM t;
```
Before reporting: search the pgsql-bugs archive and `git log --grep` on master; reduce by hand; confirm on REL_19_STABLE/master.

## candidate_new - f_perform_earlier_constant_folding - hunt_pg4_f_perform_earlier_constant_folding_r1

* kind: tlp_diff in config `tlp_where`; signature: `tlp_diff@tlp_where: select i , exists ( select N from i as i where i = i and i is not null and i is distinct from - N ) as i from i where ( i is not null or i = N ) and ( i . s < >`
* detail: tlp_where p=(t.s <> CAST('s7' AS text)): whole 4662 rows, partitions 4662 rows; e.g. ["('1012', '0', 'f')", "('1012', '0', 't')"]
```sql
CREATE TABLE t (id int PRIMARY KEY, x int, k int NOT NULL, s text);
INSERT INTO t SELECT g, CASE WHEN g % 13 = 0 THEN NULL ELSE (g % 14) - 4 END, g % 9, CASE WHEN g % 4 = 0 THEN NULL ELSE 's' || (g % 11) END FROM generate_series(1, 5000) g;
INSERT INTO t VALUES (5001, 0, 0, NULL), (5002, (-2147483648)::integer, 1, 'x'), (5003, 2147483646, 2, '');
ANALYZE t;
CREATE TABLE vgp (a int NOT NULL, c int GENERATED ALWAYS AS (nullif(a, 0)) VIRTUAL NOT NULL, cb bool GENERATED ALWAYS AS (nullif(a, 0) > 3) VIRTUAL NOT NULL, d int) PARTITION BY RANGE (a);
CREATE TABLE vgp0 PARTITION OF vgp (c GENERATED ALWAYS AS (a + 1) VIRTUAL, cb GENERATED ALWAYS AS (a > 3) VIRTUAL) FOR VALUES FROM (-1) TO (1);
CREATE TABLE vgplo PARTITION OF vgp FOR VALUES FROM (MINVALUE) TO (-1);
CREATE TABLE vgphi PARTITION OF vgp FOR VALUES FROM (1) TO (MAXVALUE);
INSERT INTO vgp (a, d) SELECT (g % 24) - 3, CASE WHEN g % 5 = 0 THEN NULL ELSE g END FROM generate_series(1, 200) g;
INSERT INTO vgp (a, d) VALUES (0, NULL), (0, 7), (0, 7), (2147483646, NULL), (-2147483647, 1);
ANALYZE vgp;
CREATE TABLE ip (a int, b int, NOT NULL a NO INHERIT);
CREATE TABLE ic (e int) INHERITS (ip);
INSERT INTO ip SELECT g, g % 12 - 3 FROM generate_series(1, 300) g;
INSERT INTO ic SELECT CASE WHEN g % 3 = 0 THEN NULL ELSE g END, g % 12 - 3, g FROM generate_series(1, 300) g;
ANALYZE ip;
ANALYZE ic;
SELECT t.id, t.x, EXISTS(SELECT 1 FROM vgp AS v WHERE t.x = v.a AND v.c IS NOT NULL AND v.d IS DISTINCT FROM -1) AS e FROM t WHERE t.x IS NOT NULL OR t.k = 2;
SELECT t.id, t.x, EXISTS(SELECT 1 FROM vgp AS v WHERE t.x = v.a AND v.c IS NOT NULL AND v.d IS DISTINCT FROM -1) AS e FROM t WHERE (t.x IS NOT NULL OR t.k = 2) AND (t.s <> CAST('s7' AS TEXT));
SELECT t.id, t.x, EXISTS(SELECT 1 FROM vgp AS v WHERE t.x = v.a AND v.c IS NOT NULL AND v.d IS DISTINCT FROM -1) AS e FROM t WHERE (t.x IS NOT NULL OR t.k = 2) AND NOT (t.s <> CAST('s7' AS TEXT));
SELECT t.id, t.x, EXISTS(SELECT 1 FROM vgp AS v WHERE t.x = v.a AND v.c IS NOT NULL AND v.d IS DISTINCT FROM -1) AS e FROM t WHERE (t.x IS NOT NULL OR t.k = 2) AND ((t.s <> CAST('s7' AS TEXT))) IS NULL;
```
Before reporting: search the pgsql-bugs archive and `git log --grep` on master; reduce by hand; confirm on REL_19_STABLE/master.

## candidate_new - f_perform_earlier_constant_folding - hunt_pg4_f_perform_earlier_constant_folding_r1

* kind: norec_diff in config `norec`; signature: `norec_diff@norec: select sum ( case when i < N or exists ( select N from i as i where i = i and i is distinct from N ) then N else N end ) from i`
* detail: norec p=t.k < 2 OR EXISTS(SELECT 1 FROM vgp AS v WHERE v.a = t.x AND v.c IS DISTINCT FROM 5): count 2913 vs sum(case) 3169
```sql
CREATE TABLE t (id int PRIMARY KEY, x int, k int NOT NULL, s text);
INSERT INTO t SELECT g, CASE WHEN g % 13 = 0 THEN NULL ELSE (g % 14) - 4 END, g % 9, CASE WHEN g % 4 = 0 THEN NULL ELSE 's' || (g % 11) END FROM generate_series(1, 5000) g;
INSERT INTO t VALUES (5001, 0, 0, NULL), (5002, (-2147483648)::integer, 1, 'x'), (5003, 2147483646, 2, '');
ANALYZE t;
CREATE TABLE vgp (a int NOT NULL, c int GENERATED ALWAYS AS (nullif(a, 0)) VIRTUAL NOT NULL, cb bool GENERATED ALWAYS AS (nullif(a, 0) > 3) VIRTUAL NOT NULL, d int) PARTITION BY RANGE (a);
CREATE TABLE vgp0 PARTITION OF vgp (c GENERATED ALWAYS AS (a + 1) VIRTUAL, cb GENERATED ALWAYS AS (a > 3) VIRTUAL) FOR VALUES FROM (-1) TO (1);
CREATE TABLE vgplo PARTITION OF vgp FOR VALUES FROM (MINVALUE) TO (-1);
CREATE TABLE vgphi PARTITION OF vgp FOR VALUES FROM (1) TO (MAXVALUE);
INSERT INTO vgp (a, d) SELECT (g % 8) - 3, CASE WHEN g % 5 = 0 THEN NULL ELSE g END FROM generate_series(1, 40) g;
INSERT INTO vgp (a, d) VALUES (0, NULL), (0, 7), (0, 7), (2147483646, NULL), (-2147483647, 1);
ANALYZE vgp;
CREATE TABLE ip (a int, b int, NOT NULL a NO INHERIT);
CREATE TABLE ic (e int) INHERITS (ip);
INSERT INTO ip SELECT g, g % 12 - 3 FROM generate_series(1, 300) g;
INSERT INTO ic SELECT CASE WHEN g % 3 = 0 THEN NULL ELSE g END, g % 12 - 3, g FROM generate_series(1, 300) g;
ANALYZE ip;
ANALYZE ic;
SELECT COUNT(*) FROM t WHERE t.k < 2 OR EXISTS(SELECT 1 FROM vgp AS v WHERE v.a = t.x AND v.c IS DISTINCT FROM 5);
SELECT SUM(CASE WHEN t.k < 2 OR EXISTS(SELECT 1 FROM vgp AS v WHERE v.a = t.x AND v.c IS DISTINCT FROM 5) THEN 1 ELSE 0 END) FROM t;
```
Before reporting: search the pgsql-bugs archive and `git log --grep` on master; reduce by hand; confirm on REL_19_STABLE/master.

## candidate_new - f_perform_earlier_constant_folding - hunt_pg4_f_perform_earlier_constant_folding_r1

* kind: tlp_diff in config `tlp_where`; signature: `tlp_diff@tlp_where: select i from i where ( i < N or exists ( select N from i as i where i = i and i is distinct from N ) and ( i < > cast ( S as int ) is null`
* detail: tlp_where p=(t.k <> CAST('2' AS integer)): whole 696 rows, partitions 708 rows; e.g. ["('1082', '0')", "('1208', '0')"]
```sql
CREATE TABLE t (id int PRIMARY KEY, x int, k int NOT NULL, s text);
INSERT INTO t SELECT g, CASE WHEN g % 13 = 0 THEN NULL ELSE (g % 14) - 4 END, g % 9, CASE WHEN g % 4 = 0 THEN NULL ELSE 's' || (g % 11) END FROM generate_series(1, 1500) g;
INSERT INTO t VALUES (1501, 0, 0, NULL), (1502, (-2147483648)::integer, 1, 'x'), (1503, 2147483646, 2, '');
ANALYZE t;
CREATE TABLE vgp (a int NOT NULL, c int GENERATED ALWAYS AS (nullif(a, 0)) VIRTUAL NOT NULL, cb bool GENERATED ALWAYS AS (nullif(a, 0) > 3) VIRTUAL NOT NULL, d int) PARTITION BY LIST (a);
CREATE TABLE vgp0 PARTITION OF vgp (c GENERATED ALWAYS AS (a + 1) VIRTUAL, cb GENERATED ALWAYS AS (a > 3) VIRTUAL) FOR VALUES IN (0);
CREATE TABLE vgpd PARTITION OF vgp DEFAULT;
INSERT INTO vgp (a, d) SELECT (g % 8) - 3, CASE WHEN g % 5 = 0 THEN NULL ELSE g END FROM generate_series(1, 1000) g;
INSERT INTO vgp (a, d) VALUES (0, NULL), (0, 7), (0, 7), (2147483646, NULL), (-2147483647, 1);
ANALYZE vgp;
CREATE TABLE ip (a int, b int, NOT NULL a NO INHERIT);
CREATE TABLE ic (e int) INHERITS (ip);
INSERT INTO ip SELECT g, g % 12 - 3 FROM generate_series(1, 300) g;
INSERT INTO ic SELECT CASE WHEN g % 3 = 0 THEN NULL ELSE g END, g % 12 - 3, g FROM generate_series(1, 300) g;
ANALYZE ip;
ANALYZE ic;
SELECT t.id, t.x FROM t WHERE t.k < 0 OR EXISTS(SELECT 1 FROM vgp AS v WHERE v.a = t.x AND v.c IS DISTINCT FROM 5);
SELECT t.id, t.x FROM t WHERE (t.k < 0 OR EXISTS(SELECT 1 FROM vgp AS v WHERE v.a = t.x AND v.c IS DISTINCT FROM 5)) AND (t.k <> CAST('2' AS INT));
SELECT t.id, t.x FROM t WHERE (t.k < 0 OR EXISTS(SELECT 1 FROM vgp AS v WHERE v.a = t.x AND v.c IS DISTINCT FROM 5)) AND NOT (t.k <> CAST('2' AS INT));
SELECT t.id, t.x FROM t WHERE (t.k < 0 OR EXISTS(SELECT 1 FROM vgp AS v WHERE v.a = t.x AND v.c IS DISTINCT FROM 5)) AND ((t.k <> CAST('2' AS INT))) IS NULL;
```
Before reporting: search the pgsql-bugs archive and `git log --grep` on master; reduce by hand; confirm on REL_19_STABLE/master.

## candidate_new - f_perform_earlier_constant_folding - hunt_pg4_f_perform_earlier_constant_folding_r1

* kind: norec_diff in config `norec`; signature: `norec_diff@norec: select sum ( case when i < N or exists ( select N from i as i where i = i and coalesce ( i , - N ) = - N and i is distinct from - N ) then N else N end ) from i`
* detail: norec p=t.k < 0 OR EXISTS(SELECT 1 FROM vgp AS v WHERE v.a = t.x AND COALESCE(v.c, -99) = -99 AND v.d IS DISTINCT FROM -1): count 0 vs sum(case) 463
```sql
CREATE TABLE t (id int PRIMARY KEY, x int, k int NOT NULL, s text);
INSERT INTO t SELECT g, CASE WHEN g % 13 = 0 THEN NULL ELSE (g % 10) - 4 END, g % 9, CASE WHEN g % 4 = 0 THEN NULL ELSE 's' || (g % 11) END FROM generate_series(1, 5000) g;
INSERT INTO t VALUES (5001, 0, 0, NULL), (5002, (-2147483648)::integer, 1, 'x'), (5003, 2147483646, 2, '');
ANALYZE t;
CREATE TABLE vgp (a int NOT NULL, c int GENERATED ALWAYS AS (nullif(a, 0)) VIRTUAL NOT NULL, cb bool GENERATED ALWAYS AS (nullif(a, 0) > 3) VIRTUAL NOT NULL, d int) PARTITION BY RANGE (a);
CREATE TABLE vgp0 PARTITION OF vgp (c GENERATED ALWAYS AS (a + 1) VIRTUAL, cb GENERATED ALWAYS AS (a > 3) VIRTUAL) FOR VALUES FROM (-1) TO (1);
CREATE TABLE vgplo PARTITION OF vgp FOR VALUES FROM (MINVALUE) TO (-1);
CREATE TABLE vgphi PARTITION OF vgp FOR VALUES FROM (1) TO (MAXVALUE);
INSERT INTO vgp (a, d) SELECT (g % 24) - 3, CASE WHEN g % 5 = 0 THEN NULL ELSE g END FROM generate_series(1, 1000) g;
INSERT INTO vgp (a, d) VALUES (0, NULL), (0, 7), (0, 7), (2147483646, NULL), (-2147483647, 1);
ANALYZE vgp;
CREATE TABLE ip (a int, b int, NOT NULL a NO INHERIT);
CREATE TABLE ic (e int) INHERITS (ip);
INSERT INTO ip SELECT g, g % 12 - 3 FROM generate_series(1, 300) g;
INSERT INTO ic SELECT CASE WHEN g % 3 = 0 THEN NULL ELSE g END, g % 12 - 3, g FROM generate_series(1, 300) g;
ANALYZE ip;
ANALYZE ic;
SELECT COUNT(*) FROM t WHERE t.k < 0 OR EXISTS(SELECT 1 FROM vgp AS v WHERE v.a = t.x AND COALESCE(v.c, -99) = -99 AND v.d IS DISTINCT FROM -1);
SELECT SUM(CASE WHEN t.k < 0 OR EXISTS(SELECT 1 FROM vgp AS v WHERE v.a = t.x AND COALESCE(v.c, -99) = -99 AND v.d IS DISTINCT FROM -1) THEN 1 ELSE 0 END) FROM t;
```
Before reporting: search the pgsql-bugs archive and `git log --grep` on master; reduce by hand; confirm on REL_19_STABLE/master.
