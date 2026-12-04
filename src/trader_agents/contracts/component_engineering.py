"""Exact invocation context for Engineering's reusable-component capability.

Meaning remains the canonical Methodology definition. This request contains
only references, authenticated-context identities and bounded work limits;
the specialist resolves the accepted implementation brief through MCP.
"""

from typing import Literal

from pydantic import Field

from trader_research.governance import ComponentPins

from .domain import StrictPublicModel


COMPONENT_SUBMISSION_MODEL_FIELDS = ("version", "factory_name", "timeout_seconds")


class ComponentEngineeringRequest(StrictPublicModel):
    """Delegate one accepted component without copying its semantic definition.

    Attributes:
        entry_kind: Explicit discriminator from an existing strategy/risk contract.
        pins: Exact meaning, formal report and independently retained cases.
        expected_revision: Working revision observed by the delegating Coordinator.
        authorization_receipt_id: Human work grant; it never authorizes adoption.
        max_repairs: Upper bound further reduced by actual remaining grant budget.
    """

    entry_kind: Literal["component"] = "component"
    session_id: str = Field(min_length=1, max_length=200)
    branch_id: str = Field(min_length=1, max_length=200)
    conversation_id: str = Field(min_length=1, max_length=200)
    working_id: str = Field(min_length=1, max_length=200)
    pins: ComponentPins
    expected_revision: int = Field(strict=True, ge=0)
    authorization_receipt_id: str = Field(min_length=1, max_length=200)
    max_repairs: int = Field(strict=True, ge=0, le=2)

    @property
    def contract_id(self) -> str:
        """Use the canonical definition identity for existing workspace custody."""
        uri = self.pins.definition_ref.uri
        if not uri:
            raise ValueError("A component workspace requires the definition URI.")
        return uri.rsplit("/", 1)[-1]
