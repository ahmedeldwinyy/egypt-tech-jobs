"""Role-family and seniority classification from posting titles.

Titles are messy: "Senior Data Scientist (NLP) - Remote" has to become
``Data Scientist`` / ``Senior``, and "Financial Analyst" must not be counted as a
data role just because it says "Analyst". Two ordered rules keep that honest:

1. A non-tech exclusion list runs first (finance, sales, civil engineering...).
2. Tech families are matched most-specific first, so "Machine Learning Engineer"
   is not swallowed by the generic "engineer" rule.
"""

from __future__ import annotations

import re

# Titles that mean the posting is not a tech role even though it may contain a
# tech-looking word ("Data Entry", "Sales Engineer", "Financial Analyst").
NON_TECH_PATTERNS = (
    r"sales|account manager|business development|presales|pre-sales",
    r"accountant|accounting|finance|financial|auditor|tax|treasury|payroll",
    r"\bhr\b|human resources|recruit|talent acquisition|people partner",
    r"marketing|seo|social media|content writer|copywriter|brand",
    r"procurement|purchasing|supply chain|logistics|warehouse|inventory",
    r"customer service|customer support|call center|telemarketing|receptionist",
    r"civil engineer|mechanical engineer|electrical engineer|chemical engineer",
    r"production engineer|maintenance engineer|site engineer|quality engineer \(iso",
    r"nurse|pharmac|medical|doctor|dentist|teacher|tutor|translator",
    r"driver|security guard|technician|operator|foreman|chef|waiter",
    r"legal|counsel|paralegal|compliance officer",
    r"graphic designer|interior designer|fashion designer|video editor",
    r"data entry|data operator",
    r"product manager|project manager|program manager|scrum master",
    r"operations manager|office manager|general manager|branch manager",
    r"business analyst|business intelligence analyst \(finance\)",
)

ROLE_FAMILIES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("ML / AI Engineer", (
        r"machine learning|ml engineer|mlops|ai engineer|artificial intelligence engineer",
        r"deep learning|nlp engineer|computer vision engineer|applied scientist",
        r"ai specialist|ai developer|generative ai|llm engineer|ai automation",
        r"ai researcher|research scientist|applied research|machine learning researcher",
    )),
    ("Data Scientist", (r"data scientist|decision scientist|quantitative analyst",)),
    ("Data Engineer", (
        r"data engineer|analytics engineer|etl developer|big data|data platform",
        r"data architect|bi engineer|dataops",
    )),
    ("BI / Reporting", (
        r"business intelligence|\bbi\b developer|power bi|tableau|reporting analyst",
        r"insights analyst|analytics consultant|mis analyst|dashboard",
    )),
    ("Data Analyst", (
        r"data analyst|product analyst|marketing analyst|growth analyst|data analytics",
        r"research analyst|statistical analyst|pricing analyst|risk analyst",
    )),
    ("DevOps / Cloud / SRE", (
        r"devops|site reliability|\bsre\b|cloud engineer|cloud architect|platform engineer",
        r"infrastructure engineer|systems engineer|system administrator|sysadmin",
        r"network engineer|kubernetes|release engineer",
    )),
    ("Security", (
        r"security engineer|cyber\s?security|information security|soc analyst|penetration",
        r"application security|security analyst|grc analyst",
    )),
    ("Mobile", (r"android|ios developer|ios engineer|mobile developer|flutter|react native",)),
    ("QA / Test", (
        r"\bqa\b|quality assurance|test engineer|test analyst|automation tester|sdet",
        r"software tester|testing engineer",
    )),
    ("Database", (r"database administrator|\bdba\b|database engineer|database developer",)),
    ("Software Engineer", (
        r"software engineer|software developer|backend|back-end|frontend|front-end|full\s?stack",
        r"web developer|web engineer|java developer|python developer|\.net developer|php developer",
        r"node developer|react developer|angular developer|mobile app|application developer",
        r"developer|programmer|software architect|technical lead|tech lead|engineering lead",
        r"integration engineer|api developer|erp developer|odoo developer|salesforce developer",
        r"technical consultant|solutions engineer|implementation engineer",
    )),
    ("IT / Support", (
        r"it support|help ?desk|technical support|it specialist|it administrator",
        r"systems administrator|erp functional",
    )),
)

SENIORITY_PATTERNS: tuple[tuple[str, str], ...] = (
    ("Intern", r"\bintern(?:ship)?\b|\btrainee\b|\bgraduate program"),
    ("Junior", r"\bjunior\b|\bjr\.?\b|\bentry[- ]level\b|\bfresh graduate"),
    ("Lead", r"\blead\b|\bprincipal\b|\bstaff\b|\bhead of\b|\bchief\b|\barchitect\b"),
    ("Manager", r"\bmanager\b|\bdirector\b|\bvp\b|\bpresident\b"),
    ("Senior", r"\bsenior\b|\bsr\.?\b|\bexpert\b"),
    ("Mid", r"\bmid[- ]level\b|\bmid\b"),
)

_NON_TECH_RE = re.compile("|".join(NON_TECH_PATTERNS), re.IGNORECASE)
_FAMILY_RES = tuple(
    (family, re.compile("|".join(patterns), re.IGNORECASE))
    for family, patterns in ROLE_FAMILIES
)
_SENIORITY_RES = tuple((label, re.compile(pattern, re.IGNORECASE)) for label, pattern in SENIORITY_PATTERNS)

OTHER = "Other tech"
NON_TECH = "Non-tech"


def is_non_tech(title: str) -> bool:
    """True when the title clearly names a non-technical job."""
    return bool(_NON_TECH_RE.search(title or ""))


def classify_role(title: str, description: str | None = None) -> str:
    """Map a posting title to a role family.

    The description is only consulted when the title matches nothing, which
    keeps the classification explainable from the title in the vast majority of
    rows.
    """
    if not title:
        return OTHER
    if is_non_tech(title):
        return NON_TECH
    for family, regex in _FAMILY_RES:
        if regex.search(title):
            return family
    if description:
        head = description[:600]
        for family, regex in _FAMILY_RES:
            if regex.search(head):
                return family
    return OTHER


def classify_seniority(title: str, description: str | None = None) -> str:
    """Map a title (and, failing that, the opening of the description) to a level."""
    text = title or ""
    for label, regex in _SENIORITY_RES:
        if regex.search(text):
            return label
    if description:
        for label, regex in _SENIORITY_RES:
            if regex.search(description[:400]):
                return label
    return "Unspecified"


def is_tech_role(family: str) -> bool:
    """Whether a role family belongs in the tech-market dataset."""
    return family not in {NON_TECH}
