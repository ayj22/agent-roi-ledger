import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ASSUMPTIONS_PATH = ROOT / "assumptions.yaml"
RECORDED_CATEGORIES = ROOT / "roi" / "recorded_categories.json"      # categories of the bundled sample questions


def local_categories() -> Path:
    """Where categories for your own questions are remembered, so each question is sent to the model only once."""
    return Path(os.environ.get("ROI_CATEGORY_CACHE") or ROOT / "data" / "categories.json")


def load_env() -> None:
    """Read KEY=value lines from .env without overriding variables that are already set."""
    path = ROOT / ".env"
    if path.exists():
        for line in path.read_text().splitlines():
            key, sep, value = line.partition("=")
            if sep and not line.lstrip().startswith("#") and value.strip():
                os.environ.setdefault(key.strip(), value.strip())


def model_name() -> str:
    return os.environ.get("ROI_MODEL", "gpt-6-luna")
