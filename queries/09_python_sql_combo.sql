-- Share of postings asking for Python and SQL together, per role family.
WITH tagged AS (
    SELECT p.posting_id, p.role_family,
           MAX(CASE WHEN s.skill = 'Python' THEN 1 ELSE 0 END) AS has_python,
           MAX(CASE WHEN s.skill = 'SQL'    THEN 1 ELSE 0 END) AS has_sql
    FROM postings p JOIN skills s ON s.posting_id = p.posting_id
    GROUP BY p.posting_id, p.role_family
)
SELECT role_family,
       COUNT(*) AS n_postings,
       SUM(has_python) AS n_python,
       SUM(has_sql)    AS n_sql,
       SUM(CASE WHEN has_python = 1 AND has_sql = 1 THEN 1 ELSE 0 END) AS n_both,
       ROUND(100.0 * SUM(CASE WHEN has_python = 1 AND has_sql = 1 THEN 1 ELSE 0 END) / COUNT(*), 1) AS pct_both
FROM tagged
GROUP BY role_family
HAVING COUNT(*) >= 5
ORDER BY pct_both DESC;
