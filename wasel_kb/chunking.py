"""Split the Wasel knowledge base into chunks: one chunk = one `## ` section.

Same idea as the agents-lab handbook: the page title is kept at the top of
every chunk so the chunk still makes sense on its own. Pure Python, no
dependencies, so it can be tested without Ollama or Chroma.
"""
import re
from dataclasses import dataclass
from pathlib import Path

DOCS = Path(__file__).parent / "docs"
LANGS = ("en", "ar")


@dataclass
class Chunk:
    id: str
    text: str
    metadata: dict


def chunk_file(path: Path, lang: str) -> list[Chunk]:
    text = path.read_text(encoding="utf-8")
    title = text.splitlines()[0].lstrip("# ").strip()
    chunks = []
    for part in re.split(r"\n(?=## )", text):
        part = part.strip()
        if not part.startswith("## "):
            # The page title line. Keep it only if it has intro text under it.
            body = "\n".join(part.splitlines()[1:]).strip()
            if not body:
                continue
            part = "## " + title + "\n\n" + body
        section = part.splitlines()[0][3:].strip()
        chunks.append(
            Chunk(
                id=f"{lang}/{path.stem}#{len(chunks)}",
                text=f"[{title}]\n{part}",
                metadata={"lang": lang, "topic": path.stem, "title": title, "section": section},
            )
        )
    return chunks


def load_chunks(langs=LANGS) -> list[Chunk]:
    chunks = []
    for lang in langs:
        for path in sorted((DOCS / lang).glob("*.md")):
            chunks.extend(chunk_file(path, lang))
    return chunks


if __name__ == "__main__":
    for c in load_chunks():
        print(c.id, "|", c.metadata["section"], f"({len(c.text.split())} words)")
