-- Companies with the most open technical roles in the window.
SELECT company_display, n_postings, role_families, cities
FROM companies
WHERE n_postings >= 2
ORDER BY n_postings DESC, company_display
LIMIT 20;
