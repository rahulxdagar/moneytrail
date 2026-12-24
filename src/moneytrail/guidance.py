"""Search over FINTRAC's public list of money laundering indicators.

The text is downloaded, not stored in this repository. Source: "Money laundering and terrorist
financing indicators-Financial entities", Financial Transactions and Reports Analysis Centre of
Canada (FINTRAC). Reproduced for non-commercial use, see https://www.canada.ca/en/transparency/terms.html
"""

import re
from dataclasses import dataclass

import ollama
import psycopg
from bs4 import BeautifulSoup

SOURCE_URL = (
    "https://fintrac-canafe.canada.ca/guidance-directives/transaction-operation/"
    "indicators-indicateurs/fin_mltf-eng"
)
# The other sections cover corruption and terrorism financing, which this dataset can't show.
SECTION = "General ML/TF indicators"
EMBEDDING_MODEL = "bge-m3"
# Only reachable from this computer (see docker-compose.yml), so this password is not a secret.
DATABASE_URL = "postgresql://moneytrail:moneytrail@localhost:5433/moneytrail"


@dataclass
class Indicator:
    indicator_id: str
    topic: str
    text: str


def clean(text: str) -> str:
    text = re.sub(r"\s+", " ", text)
    return re.sub(r" ([.,;)])", r"\1", text).strip()


def parse_indicators(page: str) -> list[Indicator]:
    """Every bullet point in the general section, with the heading above it as its topic."""
    soup = BeautifulSoup(page, "html.parser")
    indicators = []
    in_section = False
    topic = ""
    for element in soup.find_all(["h2", "h3", "h4", "li"]):
        text = clean(element.get_text(" "))
        if element.name == "h2":
            in_section = text == SECTION
        elif in_section and element.name in ("h3", "h4"):
            topic = re.sub(
                r"^ML/TF indicators (related to|surrounding|based on|involving) ", "", text
            )
        elif in_section and element.name == "li":
            indicators.append(Indicator(f"FIN-{len(indicators) + 1:03d}", topic, text))
    return indicators


def embed(texts: list[str]) -> list[list[float]]:
    """Turn texts into lists of numbers. Texts with a similar meaning get similar numbers."""
    return [list(vector) for vector in ollama.embed(model=EMBEDDING_MODEL, input=texts).embeddings]


def as_vector(embedding: list[float]) -> str:
    return "[" + ",".join(str(value) for value in embedding) + "]"


def store(indicators: list[Indicator]) -> None:
    embeddings = embed([f"{i.topic}: {i.text}" for i in indicators])
    with psycopg.connect(DATABASE_URL) as db:
        db.execute("create extension if not exists vector")
        db.execute("drop table if exists indicators")
        db.execute(
            f"""
            create table indicators (
                indicator_id text primary key,
                topic text not null,
                text text not null,
                embedding vector({len(embeddings[0])}) not null
            )
            """
        )
        with db.cursor() as cursor:
            cursor.executemany(
                "insert into indicators values (%s, %s, %s, %s)",
                [
                    (i.indicator_id, i.topic, i.text, as_vector(e))
                    for i, e in zip(indicators, embeddings, strict=True)
                ],
            )


def search(question: str, limit: int = 5) -> list[Indicator]:
    """The indicators closest in meaning to the question."""
    with psycopg.connect(DATABASE_URL) as db:
        rows = db.execute(
            """
            select indicator_id, topic, text
            from indicators
            order by embedding <=> %s::vector, indicator_id
            limit %s
            """,
            (as_vector(embed([question])[0]), limit),
        ).fetchall()
    return [Indicator(*row) for row in rows]


def keyword_search(question: str, limit: int = 5) -> list[Indicator]:
    """Plain word matching. Only used to check whether the search by meaning is worth it."""
    words = " or ".join(re.findall(r"\w+", question))
    with psycopg.connect(DATABASE_URL) as db:
        rows = db.execute(
            """
            select indicator_id, topic, text
            from indicators, websearch_to_tsquery('english', %s) as query
            where to_tsvector('english', topic || ' ' || text) @@ query
            order by ts_rank(to_tsvector('english', topic || ' ' || text), query) desc, indicator_id
            limit %s
            """,
            (words, limit),
        ).fetchall()
    return [Indicator(*row) for row in rows]
