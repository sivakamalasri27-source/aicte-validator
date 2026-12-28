"""Explicit LangGraph state schema for the read-only Officer Agent."""

from typing import Annotated, Any, TypedDict

from langgraph.graph.message import add_messages


class AgentState(TypedDict, total=False):
    """State passed explicitly between LangGraph nodes."""

    # Request and server-enforced identity/scope (never chosen by the LLM)
    institution_id: str
    officer_id: str
    user_role: str
    dataset: str
    reference_date: str
    user_question: str

    # Conversation memory persisted per thread_id = f"{officer_id}:{institution_id}"
    messages: Annotated[list[Any], add_messages]

    # Per-turn working state (reset on every turn so prior turns never leak)
    route: str
    route_source: str
    route_fallback_reason: str | None
    handbook_query: str | None
    application_data: dict[str, Any] | None
    alerts: list[dict[str, Any]]
    audit_history: list[dict[str, Any]]
    handbook_context: dict[str, Any] | None
    citations: list[dict[str, Any]]
    tools_used: list[str]
    needs_human_review: bool
    final_answer: str
    answer_source: str
    llm_model: str | None
    fallback_reason: str | None
