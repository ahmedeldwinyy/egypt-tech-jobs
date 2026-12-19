-- The shape of the market: how many postings per role family, and median skills asked.
SELECT
    role_family,
    COUNT(*) AS n_postings,
    ROUND(100.0 * COUNT(*) / (SELECT COUNT(*) FROM postings), 1) AS pct_of_all,
    ROUND(AVG(n_skills), 1) AS avg_skills_per_posting,
    SUM(has_salary) AS n_with_salary
FROM postings
GROUP BY role_family
ORDER BY n_postings DESC;
