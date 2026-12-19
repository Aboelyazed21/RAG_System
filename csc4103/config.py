"""Where the data lives. Everything the package reads sits in data/ next to it."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
XLSX = DATA / "AIDM_Regulation_Course_Data.xlsx"
COURSES_CSV = DATA / "courses.csv"
PREREQS_CSV = DATA / "prerequisites.csv"
GRAPH_JSON = DATA / "course_graph.json"
ARTICLES_JSON = DATA / "regulation_articles.json"
PAGES_JSON = DATA / "regulation_pages.json"
PDF = DATA / "BUA-AIDM-regulation-2023.pdf"
MODELS_JSON = ROOT / "config" / "models.json"      # the model registry (roles, models, limits)
