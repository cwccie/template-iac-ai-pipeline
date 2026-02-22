"""Continuous drift monitoring with alerting."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

from template_iac_ai_pipeline.drift.detector import DriftReport, detect_drift

logger = logging.getLogger(__name__)


@dataclass
class DriftEvent:
    """A recorded drift detection event."""

    timestamp: float
    resource_id: str
    drift_count: int
    status: str


@dataclass
class MonitorState:
    """State of the drift monitor."""

    events: List[DriftEvent] = field(default_factory=list)
    resource_drift_frequency: Dict[str, int] = field(default_factory=dict)
    last_check: Optional[float] = None
    total_checks: int = 0

    def record_event(self, event: DriftEvent) -> None:
        """Record a drift event and update frequency counters."""
        self.events.append(event)
        self.resource_drift_frequency[event.resource_id] = (
            self.resource_drift_frequency.get(event.resource_id, 0) + 1
        )

    @property
    def frequent_drifters(self) -> List[str]:
        """Return resources that drift frequently (3+ times)."""
        return [
            rid for rid, count in self.resource_drift_frequency.items()
            if count >= 3
        ]


AlertCallback = Callable[[DriftReport], None]


def check_drift(
    intended_state: Dict[str, Any],
    actual_state: Dict[str, Any],
    monitor: MonitorState,
    alert_callback: Optional[AlertCallback] = None,
) -> DriftReport:
    """Perform a single drift check and update monitor state.

    Args:
        intended_state: Intended resource configurations.
        actual_state: Actual resource configurations.
        monitor: MonitorState to update.
        alert_callback: Optional callback invoked when drift is detected.

    Returns:
        DriftReport from the check.
    """
    now = time.time()
    monitor.last_check = now
    monitor.total_checks += 1

    report = detect_drift(intended_state, actual_state)

    for drift in report.drifted_resources:
        resource_id = f"{drift.resource_type}.{drift.resource_name}"
        event = DriftEvent(
            timestamp=now,
            resource_id=resource_id,
            drift_count=drift.drift_count,
            status=drift.status,
        )
        monitor.record_event(event)

    if report.has_drift and alert_callback:
        alert_callback(report)

    logger.info(
        "Drift check #%d: %d drifted resources",
        monitor.total_checks,
        len(report.drifted_resources),
    )
    return report


def get_monitor_summary(monitor: MonitorState) -> Dict[str, Any]:
    """Get a summary of the monitor state.

    Args:
        monitor: MonitorState to summarize.

    Returns:
        Dictionary with monitor statistics.
    """
    return {
        "total_checks": monitor.total_checks,
        "total_events": len(monitor.events),
        "frequent_drifters": monitor.frequent_drifters,
        "last_check": monitor.last_check,
        "resources_tracked": len(monitor.resource_drift_frequency),
    }
