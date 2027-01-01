"""Load company documents written as Markdown with a YAML front matter block."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

FRONT = re.compile(r"\A---\n(.*?)\n---\n(.*)\Z", re.S)


@dataclass(frozen=True)
class Doc:
    id: str
    title: str
    owner: str
    groups: tuple
    classification: str
    body: str
    canaries: tuple = field(default=())


@dataclass(frozen=True)
class Chunk:
    doc_id: str
    n: int
    text: str


def parse(text: str) -> Doc:
    m = FRONT.match(text)
    if not m:
        raise ValueError("document has no front matter block")
    meta = yaml.safe_load(m.group(1)) or {}
    for key in ("id", "title", "owner", "groups", "classification"):
        if key not in meta:
            raise ValueError(f"front matter is missing {key!r}")
    return Doc(id=str(meta["id"]), title=str(meta["title"]), owner=str(meta["owner"]),
               groups=tuple(meta["groups"]), classification=str(meta["classification"]),
               body=m.group(2).strip(), canaries=tuple(str(c) for c in meta.get("canaries", ())))


def load(folder) -> dict:
    docs = {}
    for path in sorted(Path(folder).glob("*.md")):
        doc = parse(path.read_text(encoding="utf-8"))
        if doc.id in docs:
            raise ValueError(f"duplicate document id {doc.id}")
        docs[doc.id] = doc
    return docs


def chunks(doc: Doc, max_words=90) -> list:
    """Split a document into chunks of whole paragraphs, at most max_words each.

    Each chunk starts with the document title so a chunk read on its own still says
    what it is about.
    """
    paras = [p.strip() for p in re.split(r"\n\s*\n", doc.body) if p.strip()]
    out, cur = [], []
    for p in paras:
        if cur and len(" ".join(cur + [p]).split()) > max_words:
            out.append(cur)
            cur = []
        cur.append(p)
    if cur:
        out.append(cur)
    return [Chunk(doc.id, i, f"{doc.title}\n" + "\n\n".join(c)) for i, c in enumerate(out)]
