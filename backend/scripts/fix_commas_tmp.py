from pathlib import Path

def _strip_combining(s: str) -> str:
    return "".join(ch for ch in s if not (0x0300 <= ord(ch) <= 0x036F))

for p in Path("app").rglob("*.py"):
    s = p.read_text(encoding="utf-8")
    s = _strip_combining(s)
    p.write_text(s, encoding="utf-8")
    print("stripped", p)