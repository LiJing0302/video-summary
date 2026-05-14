from __future__ import annotations

import json
from pathlib import Path
from typing import Any


ROOT_DIR = Path(__file__).resolve().parents[3]
APP_DATA_DIR = Path(__import__("os").environ.get("APP_DATA_DIR", str(ROOT_DIR / "app_data"))).resolve()
PROJECTS_DIR = APP_DATA_DIR / "projects"
COLLECTIONS_DIR = APP_DATA_DIR / "collections"
JOBS_DIR = APP_DATA_DIR / "jobs"


def ensure_layout() -> None:
    PROJECTS_DIR.mkdir(parents=True, exist_ok=True)
    COLLECTIONS_DIR.mkdir(parents=True, exist_ok=True)
    JOBS_DIR.mkdir(parents=True, exist_ok=True)


def read_json(path: Path) -> Any:
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def project_dir(project_id: str) -> Path:
    return PROJECTS_DIR / project_id


def project_file(project_id: str, filename: str) -> Path:
    return project_dir(project_id) / filename


def collection_dir(collection_id: str) -> Path:
    return COLLECTIONS_DIR / collection_id


def job_file(job_id: str) -> Path:
    return JOBS_DIR / f"{job_id}.json"


def list_job_files() -> list[Path]:
    ensure_layout()
    return sorted(JOBS_DIR.glob("*.json"))
