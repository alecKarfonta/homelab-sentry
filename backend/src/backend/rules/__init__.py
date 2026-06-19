"""Rule engine + v1 rule catalog.

See docs/detection-rules.md.
"""

from backend.rules.catalog import DEFAULT_RULES, RULE_FACTORIES
from backend.rules.engine import (
    EventPayload,
    RuleBase,
    SignalPayload,
    load_rules,
    persist_event,
    process_event,
)

__all__ = [
    "DEFAULT_RULES",
    "RULE_FACTORIES",
    "EventPayload",
    "RuleBase",
    "SignalPayload",
    "load_rules",
    "persist_event",
    "process_event",
]
