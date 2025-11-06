# SPDX-License-Identifier: MIT OR Apache-2.0
# This file is dual licensed under the terms of the Apache License, Version
# 2.0, and the MIT License.  See the LICENSE file in the root of this
# repository for complete details.

"""
Causal relationship graph for log events.
"""

from __future__ import annotations

import uuid
from contextvars import ContextVar
from typing import Any, Callable, Dict, List, Optional, Set

from structlog.typing import EventDict, Processor, WrappedLogger

# Context variables to track current correlation and parent IDs
_current_correlation_id: ContextVar[Optional[str]] = ContextVar("current_correlation_id", default=None)
_current_parent_id: ContextVar[Optional[str]] = ContextVar("current_parent_id", default=None)


class CausalEvent:
    """
    Represents a single event in the causal graph.
    """
    def __init__(
        self,
        event_id: str,
        correlation_id: str,
        parent_id: Optional[str],
        timestamp: float,
        event_dict: EventDict,
    ):
        self.event_id = event_id
        self.correlation_id = correlation_id
        self.parent_id = parent_id
        self.timestamp = timestamp
        self.event_dict = event_dict
        self.children: Set[str] = set()


class CausalGraph:
    """
    In-memory causal relationship graph.
    """
    def __init__(self):
        self._events: Dict[str, CausalEvent] = {}
        self._correlation_events: Dict[str, List[str]] = {}

    def add_event(self, event: CausalEvent) -> None:
        """Add a new event to the graph."""
        self._events[event.event_id] = event
        
        # Add to correlation index
        if event.correlation_id not in self._correlation_events:
            self._correlation_events[event.correlation_id] = []
        self._correlation_events[event.correlation_id].append(event.event_id)
        
        # Link with parent
        if event.parent_id and event.parent_id in self._events:
            self._events[event.parent_id].children.add(event.event_id)

    def get_event(self, event_id: str) -> Optional[CausalEvent]:
        """Get an event by ID."""
        return self._events.get(event_id)

    def get_events_by_correlation_id(self, correlation_id: str) -> List[CausalEvent]:
        """Get all events for a given correlation ID."""
        event_ids = self._correlation_events.get(correlation_id, [])
        return [self._events[event_id] for event_id in event_ids]

    def get_event_chain(self, event_id: str) -> List[CausalEvent]:
        """Get the full chain of events from root to this event."""
        chain: List[CausalEvent] = []
        current = self.get_event(event_id)
        
        while current:
            chain.insert(0, current)
            if not current.parent_id:
                break
            current = self.get_event(current.parent_id)
        
        return chain

    def get_descendants(self, event_id: str) -> List[CausalEvent]:
        """Get all descendants of an event."""
        descendants: List[CausalEvent] = []
        event = self.get_event(event_id)
        
        if not event:
            return descendants
        
        stack = [event]
        while stack:
            current = stack.pop()
            for child_id in current.children:
                child = self.get_event(child_id)
                if child:
                    descendants.append(child)
                    stack.append(child)
        
        return descendants


# Global causal graph instance
_causal_graph = CausalGraph()


def causal_processor(logger: WrappedLogger, method_name: str, event_dict: EventDict) -> EventDict:
    """
    Processor that adds causal relationship information to log events.
    """
    import time
    
    # Generate unique event ID
    event_id = str(uuid.uuid4())
    
    # Get current correlation ID or generate a new one
    correlation_id = _current_correlation_id.get()
    if not correlation_id:
        correlation_id = str(uuid.uuid4())
        _current_correlation_id.set(correlation_id)
    
    # Get current parent ID
    parent_id = _current_parent_id.get()
    
    # Add causal fields to event dict
    event_dict["event_id"] = event_id
    event_dict["correlation_id"] = correlation_id
    if parent_id:
        event_dict["parent_id"] = parent_id
    
    # Create and add to causal graph
    timestamp = time.time()
    event = CausalEvent(event_id, correlation_id, parent_id, timestamp, event_dict.copy())
    _causal_graph.add_event(event)
    
    # Set current parent ID for future events
    _current_parent_id.set(event_id)
    
    return event_dict


def bind_correlation_id(correlation_id: str) -> None:
    """
    Bind a specific correlation ID to the current context.
    """
    _current_correlation_id.set(correlation_id)


def get_current_correlation_id() -> Optional[str]:
    """
    Get the current correlation ID from the context.
    """
    return _current_correlation_id.get()


def get_causal_graph() -> CausalGraph:
    """
    Get the global causal graph instance.
    """
    return _causal_graph


def reset_causal_context() -> None:
    """
    Reset the causal context variables.
    """
    _current_correlation_id.set(None)
    _current_parent_id.set(None)
