-- Which skills appear most often across every posting in the dataset?
SELECT
    s.skill,
    s.category,
    COUNT(*)                                        AS n_postings,
    ROUND(100.0 * COUNT(*) / (SELECT COUNT(*) FROM postings), 1) AS pct_of_postings
FROM skills s
GROUP BY s.skill, s.category
ORDER BY n_postings DESC, s.skill
LIMIT 25;
