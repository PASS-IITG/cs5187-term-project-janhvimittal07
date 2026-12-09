CREATE TABLE ts(s VARCHAR(40));
CREATE TABLE tk(k INT);
INSERT INTO tk VALUES (5);
INSERT INTO ts VALUES ('.5e1'), ('5e0'), ('50e-1'), ('0.5E+1'), ('5');

SELECT ts.s FROM ts JOIN tk ON ts.s = tk.k ORDER BY 1;       -- inner join
SELECT ts.s FROM ts WHERE ts.s = 5 ORDER BY 1;               -- control: same comparison as a filter
