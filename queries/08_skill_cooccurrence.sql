-- Which skills are asked for together? Top pairs by number of shared postings.
SELECT
    a.skill AS skill_a,
    b.skill AS skill_b,
    COUNT(*) AS n_postings
FROM skills a
JOIN skills b ON a.posting_id = b.posting_id AND a.skill < b.skill
GROUP BY a.skill, b.skill
HAVING COUNT(*) >= 10
ORDER BY n_postings DESC
LIMIT 20;
