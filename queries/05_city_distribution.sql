-- Where are Egyptian tech postings located?
SELECT
    city,
    governorate,
    COUNT(*) AS n_postings,
    ROUND(100.0 * COUNT(*) / (SELECT COUNT(*) FROM postings WHERE country = 'Egypt'), 1) AS pct_of_egypt
FROM postings
WHERE country = 'Egypt' AND city NOT IN ('Unknown', 'Remote')
GROUP BY city, governorate
ORDER BY n_postings DESC
LIMIT 15;
