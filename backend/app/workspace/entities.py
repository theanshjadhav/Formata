"""Offline organization name review."""

import re
from collections import defaultdict
from dataclasses import dataclass
from difflib import SequenceMatcher

from . import engine

CONCEPTS = {
    "auto": "automotive",
    "labs": "laboratories",
    "lab": "laboratories",
    "medical": "healthcare",
    "tech": "technology",
    "technologies": "technology",
    "intl": "international",
    "inc": "incorporated",
    "ltd": "limited",
    "co": "company",
    "corp": "corporation",
    "freight": "shipping",
}
THRESHOLD = 0.87


@dataclass(frozen=True)
class Pair:
    source: str
    target: str
    lexical: float
    semantic: float

    @property
    def score(self):
        return max(self.semantic, 0.85 * self.lexical + 0.15 * self.semantic)


def candidates(values):
    blocks = defaultdict(list)
    remaining = 10_000
    for source in dict.fromkeys(values):
        if len(source) > 256:
            raise ValueError("Split input or shorten names to 256 characters")
        words = re.findall(r"\w+", source.casefold())
        if not words:
            continue
        concepts = tuple(CONCEPTS.get(w, w) for w in words)
        key = concepts[0][:3]
        remaining -= len(blocks[key])
        if remaining < 0:
            raise ValueError("Split input to stay within 10,000 comparisons")
        for target, other in blocks[key]:
            a, b = set(concepts), set(other)
            semantic = len(a & b) / len(a | b)
            lexical = SequenceMatcher(
                None, source.casefold(), target.casefold()
            ).ratio()
            yield Pair(source, target, lexical, semantic)
        blocks[key].append((source, concepts))


def review(raw, column, approve):
    names, rows = engine.parse(raw)
    index = names.index(column)
    info = engine.profile(names, rows)
    if index in info["protected"]:
        raise ValueError("Protected identifier")
    if info["columns"][index]["kind"] not in ("text", "category"):
        raise ValueError("Expected a text or category column")
    mapping = {}
    pairs = [p for p in candidates(row[index] for row in rows) if p.score >= THRESHOLD]
    # Prefer the earliest retained spelling. Never chain or overwrite approvals.
    for pair in pairs:
        if pair.source in mapping or pair.target in mapping:
            continue
        if approve(pair) is True:
            if len(mapping) >= 200:
                raise ValueError("Split input to stay within 200 mappings")
            mapping[pair.source] = pair.target
    if not mapping:
        return raw
    operation = engine.Operation(type="map_categories", column=index, mapping=mapping)
    return engine.execute(names, rows, info, engine.Plan(operations=[operation]))[0]
