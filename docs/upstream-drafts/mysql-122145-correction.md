# Correction comment for MySQL #122145 (user posts; CAPTCHA)

Correction: my report said this happens with the default optimizer_switch. That was wrong. The server I tested on had
non-default global settings left over from another test tool. On a freshly started 26.10.0.1 server with default
settings, the query returns the correct single row.

The wrong result still reproduces when these three flags are off together:

    SET SESSION optimizer_switch = 'block_nested_loop=off,materialization=off,firstmatch=off';
    SELECT * FROM a LEFT JOIN b ON a.x = b.x AND EXISTS (SELECT 1 FROM c);
    -- (1, 1), (1, 1)   expected (1, 1)

Turning off only two of the three gives the correct result. LooseScan and DuplicateWeedout are still enabled, so the
optimizer should still remove the duplicates. EXPLAIN FORMAT=TREE shows a plain nested loop inner join of c and b
under the outer join, with no duplicate removal:

    -> Nested loop left join
        -> Table scan on a
        -> Nested loop inner join
            -> Table scan on c
            -> Filter: (b.x = a.x)
                -> Table scan on b

Sorry for the noise.
