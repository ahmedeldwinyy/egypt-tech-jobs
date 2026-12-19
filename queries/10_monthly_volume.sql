-- Posting volume per month, split by local vs remote, to show the collection window.
SELECT
    posted_month,
    COUNT(*) AS n_postings,
    SUM(CASE WHEN country = 'Egypt' THEN 1 ELSE 0 END) AS n_local,
    SUM(CASE WHEN country <> 'Egypt' THEN 1 ELSE 0 END) AS n_remote
FROM postings
WHERE posted_month IS NOT NULL
GROUP BY posted_month
ORDER BY posted_month;
