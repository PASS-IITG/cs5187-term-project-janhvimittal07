DROP SCHEMA IF EXISTS rx CASCADE; CREATE SCHEMA rx; SET search_path = rx;
CREATE TABLE a (id int PRIMARY KEY, x int, y bigint, k int NOT NULL, sm smallint, n numeric, nn numeric NOT NULL, s text, v varchar(3) NOT NULL);
CREATE TABLE b (id int PRIMARY KEY, x int, y bigint, k int NOT NULL, sm smallint, n numeric, nn numeric NOT NULL, s text, v varchar(3) NOT NULL);
INSERT INTO b VALUES (1,1,3,5,1,5,1.00,NULL,'ab'),(2,NULL,1,1,1,1,-1,'b ',''),(3,2,2,2,5,2,3,'abc','abc'),(4,NULL,NULL,-1,1,0.0,1,'abc','ab'),(5,3,NULL,2,NULL,0,1.00,'b ','b'),(6,NULL,1,7,7,1,2,NULL,''),(7,NULL,5,0,-1,1,5,'','abc'),(8,5,1,2,5,0.0,1,'b','abc'),(9,NULL,7,-1,NULL,0,-1,'A','ab'),(10,5,1,1,5,-1,5,'a',''),(11,2,1,1,-1,NULL,2,'','ab'),(12,7,-1,7,-1,7,1.00,'A','ab'),(13,NULL,1,2,-1,3,1.00,NULL,''),(14,NULL,1,3,2,0,-1,NULL,'ab'),(15,1,7,0,1,NULL,7,'abc','ab'),(16,0,3,3,1,1,0,NULL,''),(17,2,3,1,5,1.0,3,'abc','ab'),(18,7,NULL,1,NULL,NULL,3,'b ',''),(19,7,2,0,7,3,2,'b','b'),(20,2,5,-1,5,2,7,NULL,'abc'),(21,0,NULL,3,NULL,1.0,1,'A','a'),(22,NULL,2,1,2,0,7,NULL,'b'),(23,5,NULL,2,2,1.00,1.00,'a','ab'),(24,7,1,1,NULL,1.0,1.00,'','ab'),(25,NULL,1,0,3,1.00,-1,NULL,'abc'),(26,7,NULL,7,NULL,7,2,'','ab'),(27,0,7,1,NULL,NULL,1,'a','b'),(28,3,-1,7,5,3,2,'b','abc'),(29,-1,2,0,NULL,NULL,1,'b ','abc'),(30,5,2,5,NULL,2,5,NULL,'ab');
ANALYZE b;
CREATE TABLE c (id int PRIMARY KEY, x int, y bigint, k int NOT NULL, sm smallint, n numeric, nn numeric NOT NULL, s text, v varchar(3) NOT NULL);
INSERT INTO c VALUES (1,7,NULL,1,2,-1,1.00,'a','ab'),(2,5,2,7,0,2,1,'b','a'),(3,3,-1,7,1,1,-1,NULL,''),(4,7,3,1,-1,1.0,1.00,NULL,'abc'),(5,7,-1,5,1,1,2,'b ','a'),(6,3,7,3,2,1.00,7,'a','b'),(7,1,-1,5,1,7,-1,'a','abc'),(8,7,-1,7,5,-1,7,'b ','b'),(9,2,NULL,-1,5,NULL,-1,NULL,'ab'),(10,1,1,1,2,1.0,0,NULL,'ab'),(11,NULL,1,1,3,NULL,1,'abc','abc'),(12,NULL,NULL,0,2,5,7,'b ',''),(13,1,NULL,7,5,1,5,'b',''),(14,5,1,3,NULL,1.00,5,'b ',''),(15,NULL,NULL,2,1,1.0,5,'A','abc'),(16,1,NULL,5,1,NULL,1,'','a'),(17,-1,NULL,3,NULL,1.00,7,'A','b'),(18,NULL,-1,1,-1,1.00,5,NULL,'b'),(19,1,2,1,2,NULL,7,'b','b'),(20,NULL,1,3,0,1.00,1,'a','a'),(21,2,0,1,NULL,NULL,1.00,'A','ab'),(22,3,7,1,5,2,1,'b ','ab'),(23,NULL,-1,1,NULL,NULL,1.00,'','abc'),(24,NULL,1,1,5,0,5,'','b'),(25,2,2,1,0,7,1,'','abc');
ANALYZE c;
SET parallel_setup_cost = 0;
SET parallel_tuple_cost = 0;
SET min_parallel_table_scan_size = 0;
SET max_parallel_workers_per_gather = 2;
EXPLAIN (COSTS OFF)
SELECT a.id FROM a WHERE a.x NOT IN (SELECT u.k::numeric FROM b s LEFT JOIN c u ON u.k = s.k AND u.id > 0);
