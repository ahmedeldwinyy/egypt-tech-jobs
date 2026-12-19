-- Same skill, different demand: remote-from-Egypt postings versus Egypt-based ones.
SELECT
    s.skill,
    SUM(CASE WHEN p.country = 'Egypt' THEN 1 ELSE 0 END) AS n_local,
    SUM(CASE WHEN p.country <> 'Egypt' THEN 1 ELSE 0 END) AS n_remote,
    ROUND(100.0 * SUM(CASE WHEN p.country = 'Egypt' THEN 1 ELSE 0 END) /
          (SELECT COUNT(*) FROM postings WHERE country = 'Egypt'), 1) AS pct_local,
    ROUND(100.0 * SUM(CASE WHEN p.country <> 'Egypt' THEN 1 ELSE 0 END) /
          (SELECT COUNT(*) FROM postings WHERE country <> 'Egypt'), 1) AS pct_remote
FROM skills s
JOIN postings p ON p.posting_id = s.posting_id
GROUP BY s.skill
HAVING COUNT(*) >= 8
ORDER BY (pct_remote - pct_local) DESC
LIMIT 20;
