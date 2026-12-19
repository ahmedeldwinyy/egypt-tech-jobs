-- Seniority mix inside each role family (share of postings by level).
SELECT
    role_family,
    seniority,
    COUNT(*) AS n_postings,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (PARTITION BY role_family), 1) AS pct_within_family
FROM postings
GROUP BY role_family, seniority
HAVING COUNT(*) >= 2
ORDER BY role_family, n_postings DESC;
