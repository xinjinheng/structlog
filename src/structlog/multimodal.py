# SPDX-License-Identifier: MIT OR Apache-2.0
# This file is dual licensed under the terms of the Apache License, Version
# 2.0, and the MIT License.  See the LICENSE file in the root of this
# repository for complete details.

"""
Multi-modal log fusion and unified query framework.
"""

from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional, Protocol, Tuple, Union

from structlog.typing import EventDict, Processor, WrappedLogger


class LogNormalizer(Protocol):
    """
    Protocol for log normalizers.
    """
    def normalize(self, log_input: Any) -> EventDict:
        """Normalize input log to standard EventDict format."""
        ...


class JSONNormalizer:
    """
    Normalizes JSON-formatted logs.
    """
    def normalize(self, log_input: Any) -> EventDict:
        if isinstance(log_input, str):
            return json.loads(log_input)
        elif isinstance(log_input, dict):
            return log_input.copy()
        else:
            raise ValueError(f"JSONNormalizer: Unsupported input type {type(log_input)}")


class TextNormalizer:
    """
    Normalizes text-formatted logs.
    """
    def __init__(self):
        # Simple pattern for common log formats
        self._log_pattern = re.compile(
            r"(?P<timestamp>\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2},\d{3}) "
            r"(?P<level>\w+) "
            r"(?P<logger>[\w\.]+): "
            r"(?P<message>.+)"
        )

    def normalize(self, log_input: Any) -> EventDict:
        if isinstance(log_input, str):
            match = self._log_pattern.match(log_input)
            if match:
                return match.groupdict()
            else:
                # Fallback: treat as raw message
                return {"message": log_input}
        else:
            raise ValueError(f"TextNormalizer: Unsupported input type {type(log_input)}")


class BinaryNormalizer:
    """
    Normalizes binary logs.
    """
    def normalize(self, log_input: Any) -> EventDict:
        if isinstance(log_input, bytes):
            try:
                # Try to decode as JSON first
                return json.loads(log_input.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                # Fallback: treat as raw bytes
                return {"binary_data": log_input.hex()}
        else:
            raise ValueError(f"BinaryNormalizer: Unsupported input type {type(log_input)}")


class MetricsNormalizer:
    """
    Normalizes metrics logs.
    """
    def normalize(self, log_input: Any) -> EventDict:
        if isinstance(log_input, dict):
            # Assume Prometheus-like format
            normalized = log_input.copy()
            if "name" in normalized:
                normalized["metric_name"] = normalized.pop("name")
            if "value" in normalized:
                normalized["metric_value"] = normalized.pop("value")
            if "labels" in normalized:
                normalized.update(normalized.pop("labels"))
            return normalized
        elif isinstance(log_input, str):
            # Simple metric format: name{labels} value timestamp
            metric_pattern = re.compile(
                r"(?P<name>[\w_]+)\{(?P<labels>[^}]+)\} (?P<value>[\d\.]+) (?P<timestamp>\d+)"
            )
            match = metric_pattern.match(log_input)
            if match:
                groups = match.groupdict()
                labels = {}
                for label in groups["labels"].split(","):
                    if "=" in label:
                        key, value = label.split("=", 1)
                        labels[key.strip()] = value.strip().strip('"')
                return {
                    "metric_name": groups["name"],
                    "metric_value": float(groups["value"]),
                    "timestamp": int(groups["timestamp"]),
                    **labels
                }
            else:
                raise ValueError(f"MetricsNormalizer: Invalid metric format: {log_input}")
        else:
            raise ValueError(f"MetricsNormalizer: Unsupported input type {type(log_input)}")


class MultiModalFusion:
    """
    Fuses multiple log formats into a unified structure.
    """
    def __init__(self):
        self._normalizers = {
            "json": JSONNormalizer(),
            "text": TextNormalizer(),
            "binary": BinaryNormalizer(),
            "metrics": MetricsNormalizer(),
        }

    def add_normalizer(self, format_type: str, normalizer: LogNormalizer) -> None:
        """
        Add a custom normalizer for a specific format type.
        """
        self._normalizers[format_type] = normalizer

    def normalize(self, log_input: Any, format_type: Optional[str] = None) -> EventDict:
        """
        Normalize log input to standard EventDict format.
        """
        if format_type:
            if format_type not in self._normalizers:
                raise ValueError(f"Unknown format type: {format_type}")
            return self._normalizers[format_type].normalize(log_input)
        else:
            # Try all normalizers in order
            for normalizer in self._normalizers.values():
                try:
                    return normalizer.normalize(log_input)
                except ValueError:
                    continue
            raise ValueError(f"Could not normalize log input: {log_input}")


class UnifiedQueryEngine:
    """
    Unified query engine for multi-modal logs.
    """
    def __init__(self):
        self._logs: List[EventDict] = []

    def index_log(self, log_event: EventDict) -> None:
        """
        Index a log event for querying.
        """
        self._logs.append(log_event)

    def query(self, query_dict: Dict[str, Any]) -> List[EventDict]:
        """
        Query logs using a dictionary-based query language.
        
        Example query_dict:
        {
            "timestamp": {"$gte": 1234567890, "$lte": 1234567900},
            "level": "ERROR",
            "message": {"$contains": "timeout"}
        }
        """
        results: List[EventDict] = []
        
        for log in self._logs:
            match = True
            for key, condition in query_dict.items():
                if key not in log:
                    match = False
                    break
                
                log_value = log[key]
                
                if isinstance(condition, dict):
                    # Handle comparison operators
                    for op, op_value in condition.items():
                        if op == "$eq" and log_value != op_value:
                            match = False
                            break
                        elif op == "$ne" and log_value == op_value:
                            match = False
                            break
                        elif op == "$gt" and not (isinstance(log_value, (int, float)) and log_value > op_value):
                            match = False
                            break
                        elif op == "$gte" and not (isinstance(log_value, (int, float)) and log_value >= op_value):
                            match = False
                            break
                        elif op == "$lt" and not (isinstance(log_value, (int, float)) and log_value < op_value):
                            match = False
                            break
                        elif op == "$lte" and not (isinstance(log_value, (int, float)) and log_value <= op_value):
                            match = False
                            break
                        elif op == "$contains" and not (isinstance(log_value, str) and op_value in log_value):
                            match = False
                            break
                        elif op == "$regex" and not (isinstance(log_value, str) and re.search(op_value, log_value)):
                            match = False
                            break
                else:
                    # Exact match
                    if log_value != condition:
                        match = False
                        break
            
            if match:
                results.append(log)
        
        return results

    def aggregate(self, results: List[EventDict], group_by: List[str]) -> Dict[str, List[EventDict]]:
        """
        Aggregate query results by specified fields.
        """
        aggregated: Dict[str, List[EventDict]] = {}
        
        for log in results:
            key = tuple(log.get(field, "") for field in group_by)
            key_str = "|" .join(map(str, key))
            
            if key_str not in aggregated:
                aggregated[key_str] = []
            aggregated[key_str].append(log)
        
        return aggregated


# Global instances
_multi_modal_fusion = MultiModalFusion()
_unified_query_engine = UnifiedQueryEngine()


def multimodal_processor(logger: WrappedLogger, method_name: str, event_dict: EventDict) -> EventDict:
    """
    Processor that ensures log events conform to the unified schema.
    """
    # This is a simple implementation - in real world, this would
    # handle more complex schema validation and transformation
    
    # Ensure basic fields exist
    if "timestamp" not in event_dict:
        import time
        event_dict["timestamp"] = time.time()
    
    if "level" not in event_dict:
        event_dict["level"] = method_name.upper()
    
    if "event" in event_dict and "message" not in event_dict:
        event_dict["message"] = str(event_dict["event"])
    
    # Index for querying
    _unified_query_engine.index_log(event_dict)
    
    return event_dict


def get_multi_modal_fusion() -> MultiModalFusion:
    """
    Get the global multi-modal fusion instance.
    """
    return _multi_modal_fusion


def get_unified_query_engine() -> UnifiedQueryEngine:
    """
    Get the global unified query engine instance.
    """
    return _unified_query_engine
