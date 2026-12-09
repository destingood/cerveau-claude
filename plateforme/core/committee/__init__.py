"""The investment committee's schemas and checks (phase 3, F11).

The committee itself, a LangGraph subgraph of roles, was set aside with the orchestrator
(decision E9, ADR-082; branch ``archive/langgraph``). Its schemas and its limit checks stay: the
order-intent drafter and the evals read them.
"""

from core.committee.rules import LimitCheck

__all__ = ["LimitCheck"]
