-- Remote share by role family, and how much of the remote pool is Egypt-eligible.
SELECT
    role_family,
    COUNT(*) AS n_postings,
    SUM(is_remote) AS n_remote,
    ROUND(100.0 * SUM(is_remote) / COUNT(*), 1) AS pct_remote
FROM postings
GROUP BY role_family
HAVING COUNT(*) >= 5
ORDER BY pct_remote DESC;
