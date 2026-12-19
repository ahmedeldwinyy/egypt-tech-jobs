-- Share of monthly postings that mention any LLM / GenAI term.
WITH monthly AS (
    SELECT posted_month, COUNT(*) AS n_postings
    FROM postings
    WHERE posted_month IS NOT NULL
    GROUP BY posted_month
    HAVING COUNT(*) >= 15
), llm AS (
    SELECT p.posted_month, COUNT(DISTINCT p.posting_id) AS n_llm
    FROM postings p
    JOIN skills s ON s.posting_id = p.posting_id
    WHERE s.category = 'LLM / GenAI' AND p.posted_month IS NOT NULL
    GROUP BY p.posted_month
)
SELECT m.posted_month,
       m.n_postings,
       COALESCE(l.n_llm, 0) AS n_llm_postings,
       ROUND(100.0 * COALESCE(l.n_llm, 0) / m.n_postings, 1) AS pct_llm
FROM monthly m
LEFT JOIN llm l ON l.posted_month = m.posted_month
ORDER BY m.posted_month;
