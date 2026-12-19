"""Controlled skill vocabulary and its extraction rules.

The vocabulary is deliberately explicit rather than a free-text tag cloud: every
skill is a named entity with a category and a set of regex patterns, so the same
text always yields the same set and a reviewer can see exactly what "counts as
SQL". Patterns are case-insensitive and word-boundary aware, with a few
deliberate exclusions where a naive match would produce false positives
(``SQL`` inside ``MySQL``, ``R`` as a language, ``Go`` as a verb).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache


@dataclass(frozen=True)
class Skill:
    """One vocabulary entry."""

    name: str
    category: str
    patterns: tuple[str, ...]


# Categories are used for grouping in the report and the dashboard.
CATEGORIES = {
    "language": "Programming language",
    "data": "Data engineering / BI",
    "database": "Database",
    "ml": "Machine learning",
    "llm": "LLM / GenAI",
    "cloud": "Cloud & DevOps",
    "web": "Web & backend framework",
    "mobile": "Mobile",
    "testing": "Testing & QA",
    "process": "Process & collaboration",
}


SKILLS: tuple[Skill, ...] = (
    # -- languages -----------------------------------------------------------
    Skill("Python", "language", (r"python",)),
    Skill("SQL", "language", (r"(?<!my)(?<!postgre)(?<!no)sql\b",)),
    Skill("Java", "language", (r"\bjava\b(?!script)",)),
    Skill("JavaScript", "language", (r"javascript|\bjs\b",)),
    Skill("TypeScript", "language", (r"typescript",)),
    Skill("C++", "language", (r"c\+\+",)),
    Skill("C#", "language", (r"c#|c\s?sharp",)),
    Skill("Go", "language", (r"golang|\bgo\s+(?:developer|engineer|programming)",)),
    Skill("Scala", "language", (r"\bscala\b",)),
    Skill("Kotlin", "language", (r"kotlin",)),
    Skill("Swift", "language", (r"\bswift\b",)),
    Skill("PHP", "language", (r"\bphp\b",)),
    Skill("Ruby", "language", (r"\bruby\b(?!\s*on\s*rails)",)),
    Skill("Rust", "language", (r"\brust\b",)),
    Skill("Bash", "language", (r"\bbash\b|shell script",)),
    # -- data engineering / BI ----------------------------------------------
    Skill("pandas", "data", (r"\bpandas\b",)),
    Skill("NumPy", "data", (r"numpy",)),
    Skill("Apache Spark", "data", (r"\bspark\b|pyspark",)),
    Skill("Hadoop", "data", (r"hadoop",)),
    Skill("Kafka", "data", (r"kafka",)),
    Skill("Airflow", "data", (r"airflow",)),
    Skill("dbt", "data", (r"\bdbt\b",)),
    Skill("ETL", "data", (r"\betl\b|\belt\b",)),
    Skill("Data Warehouse", "data", (r"data warehouse|data warehousing",)),
    Skill("Snowflake", "data", (r"snowflake",)),
    Skill("BigQuery", "data", (r"bigquery",)),
    Skill("Redshift", "data", (r"redshift",)),
    Skill("Databricks", "data", (r"databricks",)),
    Skill("Excel", "data", (r"\bexcel\b|spreadsheet",)),
    Skill("Power BI", "data", (r"power\s?bi",)),
    Skill("Tableau", "data", (r"tableau",)),
    Skill("Looker", "data", (r"looker",)),
    Skill("Metabase", "data", (r"metabase",)),
    Skill("Superset", "data", (r"superset",)),
    Skill("Data Modeling", "data", (r"data model(l)?ing|dimensional model",)),
    # -- databases -----------------------------------------------------------
    Skill("MySQL", "database", (r"mysql",)),
    Skill("PostgreSQL", "database", (r"postgres(?:ql)?",)),
    Skill("MongoDB", "database", (r"mongo\s?db",)),
    Skill("Redis", "database", (r"\bredis\b",)),
    Skill("Oracle DB", "database", (r"\boracle\b",)),
    Skill("SQL Server", "database", (r"sql\s?server|mssql|t-?sql",)),
    Skill("Elasticsearch", "database", (r"elastic\s?search",)),
    Skill("SQLite", "database", (r"sqlite",)),
    # -- machine learning ----------------------------------------------------
    Skill("Machine Learning", "ml", (r"machine learning|\bml\b",)),
    Skill("Deep Learning", "ml", (r"deep learning",)),
    Skill("scikit-learn", "ml", (r"scikit[- ]?learn|sklearn",)),
    Skill("TensorFlow", "ml", (r"tensorflow",)),
    Skill("PyTorch", "ml", (r"pytorch",)),
    Skill("Keras", "ml", (r"\bkeras\b",)),
    Skill("XGBoost", "ml", (r"xgboost|lightgbm",)),
    Skill("NLP", "ml", (r"\bnlp\b|natural language processing",)),
    Skill("Computer Vision", "ml", (r"computer vision|\bopencv\b",)),
    Skill("MLOps", "ml", (r"mlops|ml ops",)),
    Skill("Statistics", "ml", (r"statistic(?:s|al)",)),
    Skill("A/B Testing", "ml", (r"a/?b test(?:ing)?|experimentation",)),
    Skill("Feature Engineering", "ml", (r"feature engineering",)),
    Skill("Recommender Systems", "ml", (r"recommend(?:er|ation) system",)),
    Skill("Time Series", "ml", (r"time[- ]series",)),
    # -- LLM / GenAI ---------------------------------------------------------
    Skill("LLM", "llm", (r"\bllms?\b|large language model",)),
    Skill("Generative AI", "llm", (r"generative ai|gen\s?ai",)),
    Skill("Prompt Engineering", "llm", (r"prompt engineering|prompting",)),
    Skill("RAG", "llm", (r"\brag\b|retrieval[- ]augmented",)),
    Skill("LangChain", "llm", (r"lang\s?chain",)),
    Skill("OpenAI API", "llm", (r"openai|gpt-?4|gpt-?3|chatgpt",)),
    Skill("Hugging Face", "llm", (r"hugging\s?face|transformers library",)),
    Skill("Fine-tuning", "llm", (r"fine[- ]tun(?:e|ing)",)),
    Skill("Vector Database", "llm", (r"vector (?:database|db|store)|pinecone|weaviate|faiss|pgvector|chroma",)),
    Skill("AI Agents", "llm", (r"ai agents?|agentic|multi[- ]agent",)),
    # -- cloud & devops ------------------------------------------------------
    Skill("AWS", "cloud", (r"\baws\b|amazon web services",)),
    Skill("Azure", "cloud", (r"\bazure\b",)),
    Skill("GCP", "cloud", (r"\bgcp\b|google cloud",)),
    Skill("Docker", "cloud", (r"docker",)),
    Skill("Kubernetes", "cloud", (r"kubernetes|\bk8s\b",)),
    Skill("Terraform", "cloud", (r"terraform",)),
    Skill("CI/CD", "cloud", (r"ci/?cd|continuous integration|continuous delivery",)),
    Skill("Jenkins", "cloud", (r"jenkins",)),
    Skill("Git", "cloud", (r"\bgit\b(?!hub)|git flow|version control",)),
    Skill("GitHub Actions", "cloud", (r"github actions",)),
    Skill("Linux", "cloud", (r"\blinux\b|unix",)),
    Skill("Ansible", "cloud", (r"ansible",)),
    Skill("Serverless", "cloud", (r"serverless|lambda function",)),
    # -- web / backend -------------------------------------------------------
    Skill("React", "web", (r"\breact(?:\.?js)?\b",)),
    Skill("Angular", "web", (r"angular",)),
    Skill("Vue", "web", (r"\bvue(?:\.?js)?\b",)),
    Skill("Node.js", "web", (r"node\.?js|node js",)),
    Skill("Django", "web", (r"django",)),
    Skill("Flask", "web", (r"\bflask\b",)),
    Skill("FastAPI", "web", (r"fast\s?api",)),
    Skill("Spring", "web", (r"spring boot|\bspring\b",)),
    Skill("Laravel", "web", (r"laravel",)),
    Skill("REST API", "web", (r"rest(?:ful)? api|restful services",)),
    Skill("GraphQL", "web", (r"graphql",)),
    Skill("HTML/CSS", "web", (r"\bhtml\b|\bcss\b",)),
    Skill("Next.js", "web", (r"next\.?js",)),
    # -- mobile --------------------------------------------------------------
    Skill("Flutter", "mobile", (r"flutter",)),
    Skill("React Native", "mobile", (r"react native",)),
    Skill("Android", "mobile", (r"\bandroid\b",)),
    Skill("iOS", "mobile", (r"\bios\b|swiftui|uikit",)),
    # -- testing -------------------------------------------------------------
    Skill("Selenium", "testing", (r"selenium",)),
    Skill("Cypress", "testing", (r"cypress",)),
    Skill("pytest", "testing", (r"pytest",)),
    Skill("JUnit", "testing", (r"junit",)),
    Skill("Unit Testing", "testing", (r"unit test",)),
    Skill("Test Automation", "testing", (r"test automation|automated testing",)),
    Skill("Postman", "testing", (r"postman",)),
    # -- process -------------------------------------------------------------
    Skill("Agile", "process", (r"\bagile\b|scrum",)),
    Skill("Jira", "process", (r"\bjira\b",)),
)

SKILL_BY_NAME: dict[str, Skill] = {skill.name: skill for skill in SKILLS}

# Skills whose presence in a posting is interesting enough to appear on the
# report's "LLM wave" trend line. Kept together so the chart and the query agree.
LLM_FAMILY = ("LLM", "Generative AI", "Prompt Engineering", "RAG", "LangChain",
              "OpenAI API", "Hugging Face", "Fine-tuning", "Vector Database", "AI Agents")
ML_FAMILY = ("Machine Learning", "Deep Learning", "scikit-learn", "TensorFlow",
             "PyTorch", "Keras", "XGBoost", "NLP", "Computer Vision", "MLOps",
             "Feature Engineering", "Recommender Systems", "Time Series")
DATA_STACK = ("SQL", "Python", "pandas", "Apache Spark", "Airflow", "dbt", "ETL",
              "Data Warehouse", "Snowflake", "BigQuery", "Power BI", "Tableau")


@lru_cache(maxsize=None)
def _compiled() -> tuple[tuple[str, str, re.Pattern[str]], ...]:
    compiled = []
    for skill in SKILLS:
        for pattern in skill.patterns:
            compiled.append((skill.name, skill.category, re.compile(pattern, re.IGNORECASE)))
    return tuple(compiled)


def extract_skills(text: str | None) -> list[str]:
    """Return the sorted list of vocabulary skills mentioned in ``text``."""
    if not text:
        return []
    found: set[str] = set()
    for name, _category, regex in _compiled():
        if name in found:
            continue
        if regex.search(text):
            found.add(name)
    return sorted(found)


def skill_categories() -> dict[str, str]:
    """Map skill name to its category label."""
    return {skill.name: CATEGORIES.get(skill.category, skill.category) for skill in SKILLS}


def vocabulary_table() -> list[dict]:
    """A serialisable view of the vocabulary, used by the schema documentation."""
    return [
        {
            "skill": skill.name,
            "category": CATEGORIES.get(skill.category, skill.category),
            "patterns": " | ".join(skill.patterns),
        }
        for skill in SKILLS
    ]
