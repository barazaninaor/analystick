"""Every lesson id used by the API or the pages must exist on the Knowledge page."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "frontend" / "src"


def test_links_point_to_lessons():
    topics = (SRC / "knowledge" / "topics.ts").read_text(encoding="utf-8")
    ids = re.findall(r'^\s+id: "([a-z-]+)"', topics, re.M)
    assert len(ids) == len(set(ids)) > 45
    used = set()
    for file in [*SRC.rglob("*.tsx"), SRC / "knowledge" / "checklist.ts"]:
        text = file.read_text(encoding="utf-8")
        used |= set(re.findall(r'<Learn [^>]*?id="([a-z-]+)"', text)) | set(re.findall(r'learn[=:]\s?"([a-z-]+)"', text))
        for group in re.findall(r"learn=\{([^}]*)\}", text):
            used |= set(re.findall(r'"([a-z-]+)"', group))
    for file in (ROOT / "backend" / "app").glob("*.py"):
        text = file.read_text(encoding="utf-8")
        used |= set(re.findall(r'"learn": "([a-z-]+)"', text))
        if file.name == "scoring.py":
            calls = re.sub(r"(_change| in )\([^)]*\)", "", text)
            used |= set(re.findall(r', "([a-z-]+)"\)', calls))
    assert len(used) > 30
    assert used - set(ids) == set()


def test_every_document_is_in_the_library():
    library = (SRC / "knowledge" / "library.ts").read_text(encoding="utf-8")
    docs = re.findall(r'\{ id: "([a-z0-9-]+)"', library)
    assert len(docs) == len(set(docs)) == 51
    cited = set()
    for group in re.findall(r"sources: \[([^\]]*)\]", (SRC / "knowledge" / "topics.ts").read_text(encoding="utf-8")):
        cited |= set(re.findall(r'"([a-z0-9-]+)"', group))
    assert cited == set(docs)
