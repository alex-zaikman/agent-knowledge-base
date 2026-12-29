"""The starter files and the sample collection are usable as shipped."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from agent_knowledge_base import document
from tests.kit import DOCUMENT_DIRECTORIES
from tests.paths import SAMPLE_COLLECTION, STARTER_ROOT
from tests.skills import sections, split_frontmatter

SAMPLE_KNOWLEDGE = SAMPLE_COLLECTION / ".knowledge"
SAMPLE_DOCUMENTS = sorted(
    path.relative_to(SAMPLE_COLLECTION)
    for directory in DOCUMENT_DIRECTORIES
    for path in (SAMPLE_COLLECTION / directory).glob("*.md")
)
SAMPLE_DECISIONS = [path for path in SAMPLE_DOCUMENTS if path.parts[0] == "decisions"]
DECISION_SECTIONS = ["Context", "Decision", "Alternatives considered", "Constraints", "Consequences"]
APPROVED_SAMPLE_DOCUMENTS = [
    path for path in SAMPLE_DOCUMENTS if "approved_hash" in split_frontmatter((SAMPLE_COLLECTION / path).read_text())[0]
]
GUIDANCE_AND_TEMPLATES = sorted(path.relative_to(STARTER_ROOT) for path in STARTER_ROOT.rglob("*.md"))
STARTER_CONFIGURATION = {
    "version": 1,
    "documents": {
        "decision": {
            "directory": "decisions",
            "template": "templates/decision.md",
            "required_metadata": ["project", "status"],
        },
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
    def test_starter_configuration_defines_decisions_alone(self) -> None:
        assert yaml.safe_load((STARTER_ROOT / "config.yaml").read_text()) == STARTER_CONFIGURATION

    def test_the_decision_template_names_the_five_sections(self) -> None:
        template = (STARTER_ROOT / "templates" / "decision.md").read_text()

        assert sections(template) == DECISION_SECTIONS

    @pytest.mark.parametrize("path", SAMPLE_DECISIONS, ids=str)
    def test_every_sample_decision_holds_the_template_s_sections(self, path: Path) -> None:
        _, body = split_frontmatter((SAMPLE_COLLECTION / path).read_text())

        assert [section for section in DECISION_SECTIONS if section not in sections(body)] == []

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
