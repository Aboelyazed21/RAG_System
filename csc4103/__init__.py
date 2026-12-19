"""CSC4103 RAG system: course graph, retrieval, rules, agent, explanations."""
__version__ = "1.0.0"

# Read KEY=VALUE lines from a .env file in the project root (works the same on
# Windows, no `export` needed). Real environment variables win over the file.
def _load_dotenv():
    import os
    from pathlib import Path
    p = Path(__file__).resolve().parent.parent / ".env"
    try:
        text = p.read_text(encoding="utf-8-sig")
    except OSError:
        return
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k, v = k.strip(), v.strip().strip('"').strip("'")
        if k and k not in os.environ:
            os.environ[k] = v


_load_dotenv()
