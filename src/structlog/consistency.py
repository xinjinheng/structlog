# SPDX-License-Identifier: MIT OR Apache-2.0
# This file is dual licensed under the terms of the Apache License, Version
# 2.0, and the MIT License.  See the LICENSE file in the root of this
# repository for complete details.

"""
Distributed log consistency tracking and data calibration system.
"""

from __future__ import annotations

import hashlib
import time
from contextvars import ContextVar
from typing import Any, Dict, List, Optional, Set, Tuple

from structlog.typing import EventDict, Processor, WrappedLogger


class LogConsistencyTracker:
    """
    Tracks and ensures consistency of distributed logs.
    """
    def __init__(self):
        self._global_seq: int = 0
        self._node_id: str = self._generate_node_id()
        self._log_entries: Dict[str, EventDict] = {}
        self._checksums: Dict[str, str] = {}
        self._context_fingerprints: Dict[str, str] = {}

    def _generate_node_id(self) -> str:
        """Generate a unique node ID for this instance."""
        import uuid
        return str(uuid.uuid4())[:8]

    def _generate_checksum(self, event_dict: EventDict) -> str:
        """
        Generate a checksum for a log event to detect tampering.
        """
        # Create a sorted string representation of the event dict
        sorted_items = sorted(event_dict.items())
        event_str = str(sorted_items).encode("utf-8")
        return hashlib.sha256(event_str).hexdigest()

    def _generate_context_fingerprint(self, event_dict: EventDict) -> str:
        """
        Generate a fingerprint for the context of a log event.
        """
        # Use correlation ID and parent ID to generate context fingerprint
        correlation_id = event_dict.get("correlation_id", "")
        parent_id = event_dict.get("parent_id", "")
        user_id = event_dict.get("user_id", "")
        session_id = event_dict.get("session_id", "")
        
        context_str = f"{correlation_id}:{parent_id}:{user_id}:{session_id}".encode("utf-8")
        return hashlib.md5(context_str).hexdigest()

    def assign_global_seq(self) -> int:
        """
        Assign a global sequence number to a log event.
        """
        self._global_seq += 1
        return self._global_seq

    def add_log_entry(self, event_dict: EventDict) -> str:
        """
        Add a log entry and generate consistency metadata.
        """
        # Generate and add global sequence number
        global_seq = self.assign_global_seq()
        event_dict["global_seq"] = global_seq
        
        # Generate and add node ID
        event_dict["node_id"] = self._node_id
        
        # Generate and add checksum
        checksum = self._generate_checksum(event_dict)
        event_dict["checksum"] = checksum
        
        # Generate and add context fingerprint
        context_fingerprint = self._generate_context_fingerprint(event_dict)
        event_dict["context_fingerprint"] = context_fingerprint
        
        # Store the log entry
        entry_id = f"{self._node_id}-{global_seq}"
        self._log_entries[entry_id] = event_dict
        self._checksums[entry_id] = checksum
        self._context_fingerprints[context_fingerprint] = entry_id
        
        return entry_id

    def verify_checksum(self, entry_id: str, event_dict: EventDict) -> bool:
        """
        Verify the checksum of a log entry to ensure integrity.
        """
        if entry_id not in self._checksums:
            return False
        
        expected_checksum = self._checksums[entry_id]
        actual_checksum = self._generate_checksum(event_dict)
        
        return expected_checksum == actual_checksum

    def calibrate_timestamp(self, event_dict: EventDict) -> EventDict:
        """
        Calibrate the timestamp of a log event to account for clock drift.
        """
        # Simple implementation - in real world, this would use
        # distributed clock synchronization algorithms
        calibrated = event_dict.copy()
        
        # Add a calibrated timestamp field
        calibrated["calibrated_timestamp"] = time.time()
        
        # If original timestamp is present, calculate drift
        if "timestamp" in calibrated:
            drift = calibrated["calibrated_timestamp"] - calibrated["timestamp"]
            calibrated["clock_drift"] = drift
        
        return calibrated

    def repair_context(self, event_dict: EventDict) -> EventDict:
        """
        Repair broken context in a log event using context fingerprint.
        """
        repaired = event_dict.copy()
        
        if "context_fingerprint" in repaired:
            fingerprint = repaired["context_fingerprint"]
            if fingerprint in self._context_fingerprints:
                reference_entry_id = self._context_fingerprints[fingerprint]
                reference_entry = self._log_entries[reference_entry_id]
                
                # Fill missing context fields from reference entry
                for key in ["correlation_id", "parent_id", "user_id", "session_id"]:
                    if key not in repaired and key in reference_entry:
                        repaired[key] = reference_entry[key]
        
        return repaired

    def generate_audit_report(self) -> Dict[str, Any]:
        """
        Generate a consistency audit report.
        """
        total_entries = len(self._log_entries)
        
        # Verify all checksums
        corrupted_entries = []
        for entry_id, event_dict in self._log_entries.items():
            if not self.verify_checksum(entry_id, event_dict):
                corrupted_entries.append(entry_id)
        
        # Calculate clock drift statistics
        drifts = []
        for event_dict in self._log_entries.values():
            if "clock_drift" in event_dict:
                drifts.append(event_dict["clock_drift"])
        
        avg_drift = sum(drifts) / len(drifts) if drifts else 0.0
        max_drift = max(drifts) if drifts else 0.0
        min_drift = min(drifts) if drifts else 0.0
        
        return {
            "total_entries": total_entries,
            "corrupted_entries": corrupted_entries,
            "corruption_rate": len(corrupted_entries) / total_entries if total_entries > 0 else 0.0,
            "clock_drift_stats": {
                "average": avg_drift,
                "max": max_drift,
                "min": min_drift,
                "count": len(drifts),
            },
            "node_id": self._node_id,
            "global_sequence": self._global_seq,
        }


# Global instance
_consistency_tracker = LogConsistencyTracker()


class ConsensusManager:
    """
    Simple consensus manager for distributed log metadata.
    """
    def __init__(self):
        self._known_nodes: Set[str] = set()
        self._consensus_metadata: Dict[str, Any] = {}

    def add_node(self, node_id: str) -> None:
        """
        Add a node to the consensus group.
        """
        self._known_nodes.add(node_id)

    def remove_node(self, node_id: str) -> None:
        """
        Remove a node from the consensus group.
        """
        self._known_nodes.discard(node_id)

    def get_known_nodes(self) -> Set[str]:
        """
        Get all known nodes in the consensus group.
        """
        return self._known_nodes.copy()

    def update_consensus(self, key: str, value: Any) -> None:
        """
        Update metadata with consensus from nodes.
        """
        self._consensus_metadata[key] = value

    def get_consensus(self, key: str) -> Optional[Any]:
        """
        Get consensus metadata for a key.
        """
        return self._consensus_metadata.get(key)


# Global consensus manager
_consensus_manager = ConsensusManager()


def consistency_processor(logger: WrappedLogger, method_name: str, event_dict: EventDict) -> EventDict:
    """
    Processor that adds consistency metadata and ensures log integrity.
    """
    # Add consistency metadata
    entry_id = _consistency_tracker.add_log_entry(event_dict)
    event_dict["entry_id"] = entry_id
    
    # Calibrate timestamp
    calibrated_event = _consistency_tracker.calibrate_timestamp(event_dict)
    
    # Repair context if needed
    repaired_event = _consistency_tracker.repair_context(calibrated_event)
    
    return repaired_event


def get_consistency_tracker() -> LogConsistencyTracker:
    """
    Get the global consistency tracker instance.
    """
    return _consistency_tracker


def get_consensus_manager() -> ConsensusManager:
    """
    Get the global consensus manager instance.
    """
    return _consensus_manager
