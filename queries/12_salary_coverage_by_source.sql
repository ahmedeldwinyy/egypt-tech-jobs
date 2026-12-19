-- How often does each source state a salary? This is the honesty check behind
-- every salary number in the report.
SELECT
    source,
    COUNT(*) AS n_postings,
    SUM(has_salary) AS n_with_salary,
    ROUND(100.0 * SUM(has_salary) / COUNT(*), 1) AS pct_with_salary,
    GROUP_CONCAT(DISTINCT salary_currency) AS currencies
FROM postings
GROUP BY source
ORDER BY n_postings DESC;
