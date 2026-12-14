"""The starter files and the sample collection are usable as shipped."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from tests.paths import SAMPLE_COLLECTION, STARTER_ROOT
from agent_knowledge_base import document
from tests.skills import split_frontmatter

SAMPLE_KNOWLEDGE = SAMPLE_COLLECTION / ".knowledge"
SAMPLE_DOCUMENTS = sorted(
    path.relative_to(SAMPLE_COLLECTION)
    for directory in ("plans", "decisions", "docs")
    for path in (SAMPLE_COLLECTION / directory).glob("*.md")
)
APPROVED_SAMPLE_DOCUMENTS = [
    path
    for path in SAMPLE_DOCUMENTS
    if "approved_hash" in split_frontmatter((SAMPLE_COLLECTION / path).read_text())[0]
]
GUIDANCE_AND_TEMPLATES = sorted(
    path.relative_to(STARTER_ROOT) for path in STARTER_ROOT.rglob("*.md")
)
ISSUE_EXAMPLE_CONFIGURATION = {
    "version": 1,
    "documents": {
        "plan": {
            "directory": "plans",
            "template": "templates/plan.md",
            "required_metadata": ["project", "issue", "status"],
        },
        "decision": {
            "directory": "decisions",
            "template": "templates/decision.md",
            "required_metadata": ["project", "status"],
        },
        "doc": {"directory": "docs"},
    },
    "lifecycle": {
        "statuses": ["active", "superseded", "deprecated"],
        "default_status": "active",
        "current": ["active"],
        "historical": ["superseded", "deprecated"],
    },
    "publish": {"strategy": "pull_request"},
    "search": {"scope": "project", "include_related": True, "max_results": 10},
}


class TestStarterFiles:
    def test_starter_configuration_is_the_documented_example(self) -> None:
        assert yaml.safe_load((STARTER_ROOT / "config.yaml").read_text()) == ISSUE_EXAMPLE_CONFIGURATION

    @pytest.mark.parametrize("knowledge_root", [STARTER_ROOT, SAMPLE_KNOWLEDGE], ids=["starter", "sample"])
    def test_every_configured_template_exists(self, knowledge_root: Path) -> None:
        documents = yaml.safe_load((knowledge_root / "config.yaml").read_text())["documents"]
        templates = [rules["template"] for rules in documents.values() if "template" in rules]

        assert [template for template in templates if not (knowledge_root / template).is_file()] == []

    @pytest.mark.parametrize("path", GUIDANCE_AND_TEMPLATES, ids=str)
    def test_sample_collection_carries_the_starter_guidance_and_templates(self, path: Path) -> None:
        assert (SAMPLE_KNOWLEDGE / path).read_text() == (STARTER_ROOT / path).read_text()

    @pytest.mark.parametrize("path", APPROVED_SAMPLE_DOCUMENTS, ids=str)
    def test_sample_document_body_matches_its_approved_hash(self, path: Path) -> None:
        frontmatter, body = split_frontmatter((SAMPLE_COLLECTION / path).read_text())

        assert document.approved_hash(body) == frontmatter["approved_hash"]
