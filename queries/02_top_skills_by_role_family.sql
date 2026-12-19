-- The five most requested skills inside each role family.
WITH counts AS (
    SELECT p.role_family, s.skill, COUNT(*) AS n_postings
    FROM postings p
    JOIN skills s ON s.posting_id = p.posting_id
    GROUP BY p.role_family, s.skill
), ranked AS (
    SELECT *, ROW_NUMBER() OVER (PARTITION BY role_family ORDER BY n_postings DESC, skill) AS rn
    FROM counts
)
SELECT role_family, skill, n_postings
FROM ranked
WHERE rn <= 5
ORDER BY role_family, rn;
