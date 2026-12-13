#!/usr/bin/env python3
"""Compatibility shim — PR #46 helpers now live in ops_events.py.

Prefer importing ops_events directly. This module re-exports the CYCLELOG /
gate-parse surface used by cycle-events workflows.
"""
from __future__ import annotations

from ops_events import (  # noqa: F401
    EVENT_TYPES,
    OPS_TOPIC,
    append_cyclelog_entry,
    append_event_jsonl,
    build_cyclelog_row,
    cyclelog_has_pr,
    escalation_issue_body,
    escalation_issue_title,
    event_json_line,
    extract_next_backlog_item,
    format_gate_results,
    is_revert_title,
    make_event,
    parse_gate_results,
    today_utc,
    utc_now_iso,
)
