# SPDX-License-Identifier: MIT OR Apache-2.0
# This file is dual licensed under the terms of the Apache License, Version
# 2.0, and the MIT License.  See the LICENSE file in the root of this
# repository for complete details.

"""
NLP-based log semantic understanding and intelligent completion.
"""

from __future__ import annotations

import re
from typing import Any, Callable, Dict, List, Optional, Tuple

from structlog.typing import EventDict, Processor, WrappedLogger


class LogSemanticAnalyzer:
    """
    Analyzes log messages to extract entities and intents.
    """
    def __init__(self):
        # Regular expressions for entity extraction
        self._entity_patterns = {
            "resource_name": r"(?:resource|file|database|table|queue|topic)[:=]?\s*([\w\-_./]+)",
            "operation_type": r"(?:create|delete|update|read|get|set|put|post|patch|delete|query|execute)",
            "error_code": r"(?:error|code|status)[:=]?\s*(\d{3}|[A-Z_]+\d*)",
            "user_id": r"(?:user|user_id|uid)[:=]?\s*([\w\-_]+)",
            "order_id": r"(?:order|order_id|oid)[:=]?\s*([\w\-_]+)",
            "session_id": r"(?:session|session_id|sid)[:=]?\s*([\w\-_]+)",
        }
        
        # Intent mapping
        self._intent_mapping = {
            "create": ["create", "add", "new"],
            "read": ["read", "get", "query", "fetch"],
            "update": ["update", "modify", "patch"],
            "delete": ["delete", "remove", "drop"],
            "error": ["error", "fail", "exception", "timeout"],
            "success": ["success", "ok", "completed", "done"],
        }

    def extract_entities(self, message: str) -> Dict[str, str]:
        """
        Extract entities from a log message.
        """
        entities: Dict[str, str] = {}
        
        for entity_type, pattern in self._entity_patterns.items():
            match = re.search(pattern, message, re.IGNORECASE)
            if match:
                entities[entity_type] = match.group(1)
        
        return entities

    def detect_intent(self, message: str) -> Optional[str]:
        """
        Detect the intent from a log message.
        """
        message_lower = message.lower()
        
        for intent, keywords in self._intent_mapping.items():
            for keyword in keywords:
                if keyword in message_lower:
                    return intent
        
        return None

    def analyze(self, message: str) -> Tuple[Optional[str], Dict[str, str]]:
        """
        Analyze a log message and return intent and entities.
        """
        intent = self.detect_intent(message)
        entities = self.extract_entities(message)
        return intent, entities


class LogCompletionEngine:
    """
    Completes missing fields in log events based on historical patterns.
    """
    def __init__(self):
        # Simple rule-based completion for demonstration
        # In a real implementation, this would use a Transformer model
        self._completion_rules = {
            "operation_result": {
                "create": "success",
                "read": "success",
                "update": "success",
                "delete": "success",
            }
        }

    def complete(self, event_dict: EventDict) -> EventDict:
        """
        Complete missing fields in the event dictionary.
        """
        completed = event_dict.copy()
        
        # Example: Complete operation_result if missing
        if "operation_type" in completed and "operation_result" not in completed:
            op_type = completed["operation_type"]
            if op_type in self._completion_rules["operation_result"]:
                completed["operation_result"] = self._completion_rules["operation_result"][op_type]
        
        # Example: Complete resource_type based on resource_name
        if "resource_name" in completed and "resource_type" not in completed:
            resource_name = completed["resource_name"]
            if ".log" in resource_name:
                completed["resource_type"] = "log_file"
            elif ".db" in resource_name:
                completed["resource_type"] = "database"
            elif "/" in resource_name:
                completed["resource_type"] = "file_path"
        
        return completed

    def validate(self, event_dict: EventDict) -> Tuple[bool, List[str]]:
        """
        Validate the event dictionary for semantic conflicts.
        """
        is_valid = True
        errors: List[str] = []
        
        # Example: Check for conflicting operation type and result
        if "operation_type" in event_dict and "operation_result" in event_dict:
            op_type = event_dict["operation_type"]
            result = event_dict["operation_result"]
            
            if op_type == "create" and result == "deleted":
                is_valid = False
                errors.append(f"Conflicting operation type '{op_type}' and result '{result}'")
            elif op_type == "delete" and result == "created":
                is_valid = False
                errors.append(f"Conflicting operation type '{op_type}' and result '{result}'")
        
        return is_valid, errors


# Global instances
_semantic_analyzer = LogSemanticAnalyzer()
_completion_engine = LogCompletionEngine()


def nlp_processor(logger: WrappedLogger, method_name: str, event_dict: EventDict) -> EventDict:
    """
    Processor that adds NLP-based semantic analysis and completion.
    """
    # Analyze message if present
    if "event" in event_dict:
        message = str(event_dict["event"])
        intent, entities = _semantic_analyzer.analyze(message)
        
        if intent:
            event_dict["intent"] = intent
        
        for entity_type, entity_value in entities.items():
            if entity_type not in event_dict:
                event_dict[entity_type] = entity_value
    
    # Complete missing fields
    completed_event = _completion_engine.complete(event_dict)
    
    # Validate for semantic conflicts
    is_valid, errors = _completion_engine.validate(completed_event)
    if not is_valid:
        completed_event["semantic_errors"] = errors
        completed_event["semantic_valid"] = False
    else:
        completed_event["semantic_valid"] = True
    
    return completed_event


def get_semantic_analyzer() -> LogSemanticAnalyzer:
    """
    Get the global semantic analyzer instance.
    """
    return _semantic_analyzer


def get_completion_engine() -> LogCompletionEngine:
    """
    Get the global completion engine instance.
    """
    return _completion_engine
