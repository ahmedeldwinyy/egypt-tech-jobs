-- Salary spread per role family, in USD/year, using only postings that state a salary.
WITH base AS (
    SELECT role_family,
           salary_usd_annual_min AS usd,
           ROW_NUMBER() OVER (PARTITION BY role_family ORDER BY salary_usd_annual_min) AS rn,
           COUNT(*) OVER (PARTITION BY role_family) AS n
    FROM postings
    WHERE has_salary = 1 AND salary_usd_annual_min IS NOT NULL
)
SELECT
    role_family,
    n                                              AS n_with_salary,
    ROUND(AVG(usd))                                AS mean_usd,
    ROUND(AVG(CASE WHEN rn IN ((n + 1) / 2, (n + 2) / 2) THEN usd END)) AS median_usd,
    ROUND(MIN(usd))                                AS min_usd,
    ROUND(MAX(usd))                                AS max_usd
FROM base
GROUP BY role_family, n
HAVING n >= 3
ORDER BY median_usd DESC;
