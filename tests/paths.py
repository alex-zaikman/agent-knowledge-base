"""Repository-anchored paths shared by every test."""

from __future__ import annotations

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SKILLS_ROOT = REPO_ROOT / "skills"
SKILL_NAMES = ("knowledge-publish", "knowledge-search")
STARTER_ROOT = REPO_ROOT / "src" / "agent_knowledge_base" / "starter"
SAMPLE_COLLECTION = REPO_ROOT / "examples" / "sample-collection"
CHANGELOG = REPO_ROOT / "CHANGELOG.md"
VECTORS_ROOT = REPO_ROOT / "tests" / "vectors"
CONFIG_CASES_ROOT = REPO_ROOT / "tests" / "config_cases"
