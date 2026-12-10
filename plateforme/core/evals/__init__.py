"""Eval harness of CERVEAU (plan section 9, ADR-009): cases, fixture web, checks, judge, report.

The promptfoo runs, offline and live, replayed the LangGraph orchestrator; they were set aside
with it (decision E9, ADR-082; branch ``archive/langgraph``). What remains loads the cases,
checks answers deterministically, holds the judge's rubric and the promotion gate, and drives
the bench that passes a golden set in Claude Code (ADR-074).
"""
