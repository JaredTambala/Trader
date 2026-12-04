"""Verify a recorded field against the researcher's currently granted component corpus."""

import json
from hashlib import sha256
from pathlib import Path
from typing import Any

from trader_research.knowledge import KnowledgeStoreError
from trader_research.knowledge.component_evidence import ComponentEvidenceService
from trader_research.methodology.components import MATERIAL_FIELDS

from ..component_library_contracts import ComponentSourceCheck, SourcePassage, SourceRule
from .source_documents import read_regular_file


def _read_assertion(evidence: ComponentEvidenceService, definition: dict[str, Any],
                    rule: SourceRule) -> str | None:
    """Open only a verified field assertion that occurs verbatim in the registered original."""
    reference = definition["field_origins"][rule.field]["reference"]
    citation = rule.citations[0]
    try:
        evidence.verify_field(reference, kind=definition["kind"], operation=definition["operation"],
                              field_path=rule.field, value=rule.value)
        binding = json.loads(reference)
        source = evidence.store.load_source(binding["source_id"])
        result = evidence.read(binding["source_id"], [binding["chunk_id"]])
        if not source or not result.ok:
            return None
        passage = result.data["chunks"][0]["excerpt"]
        if sha256(passage.encode()).hexdigest() != binding["text_sha256"]:
            return None
        citation.title, citation.edition = source.title, binding["file_sha256"]
        original = read_regular_file(Path(source.path), 8_000_000)
        if sha256(original).hexdigest() != binding["file_sha256"]:
            return None
        text = original.decode("utf-8").replace("\r\n", "\n")
        if not passage or text.count(passage) != 1:
            return None
        line = text[:text.index(passage)].count("\n") + 1
        citation.location = f"Line {line}"
        citation.status, citation.reason = "available", None
        return passage
    except OSError:
        citation.status, citation.reason = "unavailable", "The registered original cannot be opened."
    except (ValueError, TypeError, KeyError, KnowledgeStoreError, RecursionError):
        # Keep the field's explicit unverified citation. Do not quote adapter errors or paths.
        return None
    return None


def asserted_passage(evidence: ComponentEvidenceService | None, definition: dict[str, Any],
                     review: ComponentSourceCheck, citation_id: str | None) -> SourcePassage | None:
    """Recheck source origins under the exact owner, scope, file, generation and value."""
    if evidence is None or (evidence.requested_by, evidence.scope_id) != (
        definition["requested_by"], definition["scope_id"]
    ):
        return None
    for rule in review.rules:
        if rule.origin != "source_supported" or rule.field not in MATERIAL_FIELDS:
            continue
        if citation_id is not None and citation_id != rule.citations[0].citation_id:
            continue
        passage = _read_assertion(evidence, definition, rule)
        if citation_id and passage is not None:
            return SourcePassage(definition_id=review.definition_id, citation_id=citation_id,
                                 format="text", text=passage, image_base64=None)
    return None
