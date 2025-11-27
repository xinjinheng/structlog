# SPDX-License-Identifier: MIT OR Apache-2.0
# This file is dual licensed under the terms of the Apache License, Version
# 2.0, and the MIT License.  See the LICENSE file in the root of this
# repository for complete details.

"""
Exception handling utilities for structlog.

Provides enhanced exception handling mechanisms to improve stability and
debuggability of logging systems.
"""

from __future__ import annotations

import asyncio
import gc
import json
import logging
import os
import sys
import threading
import time
import traceback
from collections.abc import Iterable, Mapping, Sequence
from typing import Any, Callable, ClassVar, Dict, List, Optional, Set, Tuple, Type, Union

from structlog.exceptions import DropEvent
from structlog.typing import EventDict, Processor, WrappedLogger


__all__ = [
    "ExceptionHandler",
    "NullPointerExceptionHandler",
    "NetworkTimeoutHandler",
    "CircularReferenceHandler",
    "ProcessorWrapper",
    "ExceptionContextCollector",
    "RetryPolicy",
    "LogBuffer",
    "ResourceProtection",
    "ExceptionMonitor",
    "wrap_processors_with_exception_handling",
]


class ExceptionHandler:
    """
    Base class for exception handlers.

    Exception handlers are responsible for catching and handling specific types
    of exceptions that may occur during log processing.
    """
    def handle(self, exc: Exception, logger: WrappedLogger, method_name: str, event_dict: EventDict) -> Optional[EventDict]:
        """
        Handle an exception.

        Args:
            exc: The exception to handle.
            logger: The wrapped logger instance.
            method_name: The name of the logger method being called.
            event_dict: The event dictionary being processed.

        Returns:
            The modified event dictionary if the exception was handled,
            None if the exception should be re-raised.
        """
        raise NotImplementedError("handle() method must be implemented in subclass")


class NullPointerExceptionHandler(ExceptionHandler):
    """
    Handler for null pointer exceptions (AttributeError on None values).

    This handler detects and handles cases where None values are accessed
    during log processing, preventing log processing from中断.
    """
    def handle(self, exc: Exception, logger: WrappedLogger, method_name: str, event_dict: EventDict) -> Optional[EventDict]:
        if isinstance(exc, AttributeError) and "'NoneType' object has no attribute" in str(exc):
            # Add context about the null pointer exception
            event_dict["null_pointer_exception"] = {
                "type": type(exc).__name__,
                "message": str(exc),
                "traceback": traceback.format_exc(),
            }
            
            # Try to sanitize the event_dict by removing None values that might cause issues
            self._sanitize_event_dict(event_dict)
            
            return event_dict
        
        return None
    
    def _sanitize_event_dict(self, event_dict: EventDict) -> None:
        """
        Sanitize the event dictionary by removing None values that might cause issues.
        """
        keys_to_remove = []
        for key, value in event_dict.items():
            if value is None:
                keys_to_remove.append(key)
            elif isinstance(value, (dict, list, tuple)):
                self._sanitize_value(value)
        
        for key in keys_to_remove:
            del event_dict[key]
    
    def _sanitize_value(self, value: Any) -> None:
        """
        Recursively sanitize a value by removing None values.
        """
        if isinstance(value, dict):
            keys_to_remove = []
            for key, val in value.items():
                if val is None:
                    keys_to_remove.append(key)
                else:
                    self._sanitize_value(val)
            
            for key in keys_to_remove:
                del value[key]
        elif isinstance(value, list):
            i = 0
            while i < len(value):
                if value[i] is None:
                    del value[i]
                else:
                    self._sanitize_value(value[i])
                    i += 1
        elif isinstance(value, tuple):
            # Convert tuple to list for modification
            sanitized_list = list(value)
            self._sanitize_value(sanitized_list)
            # Replace the tuple with the sanitized list
            value = tuple(sanitized_list)


class NetworkTimeoutHandler(ExceptionHandler):
    """
    Handler for network timeout exceptions.

    This handler detects and handles network-related exceptions that may occur
    during log output, such as connection timeouts.
    """
    def __init__(self, retry_policy: Optional[RetryPolicy] = None):
        self.retry_policy = retry_policy or RetryPolicy()
    
    def handle(self, exc: Exception, logger: WrappedLogger, method_name: str, event_dict: EventDict) -> Optional[EventDict]:
        # Check if this is a network-related exception
        if any(
            isinstance(exc, exc_type)
            for exc_type in [ConnectionError, TimeoutError, asyncio.TimeoutError]
        ) or any(
            keyword in str(exc).lower()
            for keyword in ["timeout", "connection", "network", "socket"]
        ):
            # Add context about the network exception
            event_dict["network_exception"] = {
                "type": type(exc).__name__,
                "message": str(exc),
                "traceback": traceback.format_exc(),
            }
            
            # Try to retry the operation
            if self._should_retry():
                time.sleep(self.retry_policy.get_next_delay())
                return event_dict
            
            # If retry failed, return the event_dict with error context
            return event_dict
        
        return None
    
    def _should_retry(self) -> bool:
        """
        Determine if the operation should be retried.
        """
        return self.retry_policy.should_retry()


class CircularReferenceHandler(ExceptionHandler):
    """
    Handler for circular reference exceptions during serialization.

    This handler detects and handles circular references in objects being
    serialized, preventing infinite recursion.
    """
    def handle(self, exc: Exception, logger: WrappedLogger, method_name: str, event_dict: EventDict) -> Optional[EventDict]:
        # Check if this is a circular reference exception
        if isinstance(exc, (RecursionError, ValueError)) and any(
            keyword in str(exc).lower()
            for keyword in ["circular", "recursion", "reference"]
        ):
            # Add context about the circular reference exception
            event_dict["circular_reference_exception"] = {
                "type": type(exc).__name__,
                "message": str(exc),
                "traceback": traceback.format_exc(),
            }
            
            # Try to serialize the event_dict with circular reference detection
            try:
                serialized = self._serialize_with_circular_detection(event_dict)
                event_dict["serialized_event"] = serialized
            except Exception as e:
                event_dict["serialization_failure"] = {
                    "type": type(e).__name__,
                    "message": str(e),
                }
            
            return event_dict
        
        return None
    
    def _serialize_with_circular_detection(self, obj: Any) -> str:
        """
        Serialize an object with circular reference detection.
        """
        seen = set()
        
        def default(o: Any) -> Any:
            if id(o) in seen:
                return f"<CircularReference type={type(o).__name__} id={id(o)}>"
            seen.add(id(o))
            
            if isinstance(o, dict):
                result = {}
                for key, value in o.items():
                    try:
                        result[key] = default(value)
                    except Exception:
                        result[key] = f"<Unserializable type={type(value).__name__}>"
                seen.remove(id(o))
                return result
            elif isinstance(o, (list, tuple)):
                result = []
                for item in o:
                    try:
                        result.append(default(item))
                    except Exception:
                        result.append(f"<Unserializable type={type(item).__name__}>")
                seen.remove(id(o))
                return result
            elif hasattr(o, "__dict__"):
                result = {}
                for key, value in o.__dict__.items():
                    try:
                        result[key] = default(value)
                    except Exception:
                        result[key] = f"<Unserializable type={type(value).__name__}>"
                seen.remove(id(o))
                return result
            
            seen.remove(id(o))
            return o
        
        return json.dumps(obj, default=default)


class ProcessorWrapper:
    """
    Wrapper for processors that adds exception handling.

    This wrapper catches exceptions raised by the wrapped processor and
    delegates to the configured exception handlers.
    """
    def __init__(self, processor: Processor, exception_handlers: Optional[List[ExceptionHandler]] = None):
        self.processor = processor
        self.exception_handlers = exception_handlers or []
        self.fallback_processor: Optional[Processor] = None
    
    def __call__(self, logger: WrappedLogger, method_name: str, event_dict: EventDict) -> EventDict:
        try:
            return self.processor(logger, method_name, event_dict)
        except Exception as exc:
            # Try to handle the exception with the configured handlers
            for handler in self.exception_handlers:
                try:
                    result = handler.handle(exc, logger, method_name, event_dict)
                    if result is not None:
                        return result
                except Exception:
                    # If the handler itself fails, continue to the next one
                    pass
            
            # If no handler could handle the exception, try the fallback processor
            if self.fallback_processor is not None:
                try:
                    return self.fallback_processor(logger, method_name, event_dict)
                except Exception:
                    # If the fallback also fails, return a minimal event dict
                    pass
            
            # Return a minimal event dict with error information
            return {
                "event": "Log processing failed",
                "error": {
                    "type": type(exc).__name__,
                    "message": str(exc),
                    "traceback": traceback.format_exc(),
                },
                "original_event": str(event_dict),
            }
    
    def set_fallback_processor(self, fallback_processor: Processor) -> None:
        """
        Set the fallback processor to use when the main processor fails.
        """
        self.fallback_processor = fallback_processor


class ExceptionContextCollector(Processor):
    """
    Processor that collects additional context when an exception occurs.

    This processor adds information about the current thread/coroutine,
    log configuration, and system resources when an exception is detected.
    """
    def __call__(self, logger: WrappedLogger, method_name: str, event_dict: EventDict) -> EventDict:
        # Check if an exception has occurred
        if any(key in event_dict for key in ["error", "exception", "null_pointer_exception", "network_exception", "circular_reference_exception"]):
            # Add thread/coroutine context
            event_dict["thread_context"] = {
                "thread_id": threading.get_ident(),
                "thread_name": threading.current_thread().name,
                "is_main_thread": threading.current_thread() is threading.main_thread(),
            }
            
            # Add process context
            event_dict["process_context"] = {
                "process_id": os.getpid(),
                "process_name": os.path.basename(sys.argv[0]) if sys.argv else "unknown",
            }
            
            # Add system resource context
            try:
                import psutil
                process = psutil.Process()
                with process.oneshot():
                    event_dict["resource_context"] = {
                        "cpu_percent": process.cpu_percent(),
                        "memory_info": process.memory_info()._asdict(),
                        "open_files_count": len(process.open_files()),
                        "threads_count": process.num_threads(),
                    }
            except ImportError:
                # psutil is not installed, skip resource context
                pass
            except Exception:
                # Failed to get resource information, skip
                pass
        
        return event_dict


class RetryPolicy:
    """
    Configurable retry policy for network operations.
    """
    def __init__(self, max_retries: int = 3, initial_delay: float = 0.1, max_delay: float = 1.0, backoff_factor: float = 2.0):
        self.max_retries = max_retries
        self.initial_delay = initial_delay
        self.max_delay = max_delay
        self.backoff_factor = backoff_factor
        self._attempts = 0
    
    def should_retry(self) -> bool:
        """
        Determine if another retry attempt should be made.
        """
        return self._attempts < self.max_retries
    
    def get_next_delay(self) -> float:
        """
        Get the delay for the next retry attempt.
        """
        delay = self.initial_delay * (self.backoff_factor ** self._attempts)
        self._attempts += 1
        return min(delay, self.max_delay)
    
    def reset(self) -> None:
        """
        Reset the retry attempt counter.
        """
        self._attempts = 0


class LogBuffer:
    """
    Buffer for storing log entries when output is unavailable.
    """
    def __init__(self, max_size: int = 1000, flush_interval: float = 10.0):
        self.max_size = max_size
        self.flush_interval = flush_interval
        self._buffer: List[Tuple[WrappedLogger, str, EventDict]] = []
        self._last_flush_time = time.time()
        self._lock = threading.Lock()
    
    def add_log_entry(self, logger: WrappedLogger, method_name: str, event_dict: EventDict) -> None:
        """
        Add a log entry to the buffer.
        """
        with self._lock:
            if len(self._buffer) >= self.max_size:
                # Remove oldest entries if buffer is full
                self._buffer.pop(0)
            self._buffer.append((logger, method_name, event_dict))
            
            # Check if we should flush the buffer
            if time.time() - self._last_flush_time >= self.flush_interval:
                self.flush()
    
    def flush(self) -> None:
        """
        Flush the buffer to the output.
        """
        with self._lock:
            if not self._buffer:
                return
            
            # Try to flush all entries
            successful = []
            failed = []
            
            for entry in self._buffer:
                logger, method_name, event_dict = entry
                try:
                    # Process the event dict and log it
                    from structlog._base import BoundLoggerBase
                    if isinstance(logger, BoundLoggerBase):
                        args, kw = logger._process_event(method_name, event_dict.get("event"), event_dict)
                        getattr(logger._logger, method_name)(*args, **kw)
                    else:
                        # Fallback for non-BoundLogger instances
                        getattr(logger, method_name)(event_dict)
                    successful.append(entry)
                except Exception:
                    failed.append(entry)
            
            # Remove successful entries from the buffer
            for entry in successful:
                self._buffer.remove(entry)
            
            self._last_flush_time = time.time()
    
    def get_buffer_size(self) -> int:
        """
        Get the current size of the buffer.
        """
        with self._lock:
            return len(self._buffer)
    
    def clear(self) -> None:
        """
        Clear the buffer.
        """
        with self._lock:
            self._buffer.clear()


class ResourceProtection:
    """
    Protection mechanism for when system resources are exhausted.
    """
    def __init__(self, memory_threshold: float = 0.9, temp_file_path: str = "/tmp/structlog_buffer.json"):
        self.memory_threshold = memory_threshold
        self.temp_file_path = temp_file_path
        self._buffer: List[Tuple[WrappedLogger, str, EventDict]] = []
        self._lock = threading.Lock()
    
    def should_protect(self) -> bool:
        """
        Determine if resource protection should be activated.
        """
        try:
            import psutil
            virtual_memory = psutil.virtual_memory()
            return virtual_memory.percent >= self.memory_threshold * 100
        except ImportError:
            # psutil is not installed, assume no protection needed
            return False
        except Exception:
            # Failed to get memory information, assume no protection needed
            return False
    
    def add_log_entry(self, logger: WrappedLogger, method_name: str, event_dict: EventDict) -> None:
        """
        Add a log entry to the protection buffer.
        """
        with self._lock:
            self._buffer.append((logger, method_name, event_dict))
            
            # If protection is active, write to temp file
            if self.should_protect():
                self._write_to_temp_file()
    
    def _write_to_temp_file(self) -> None:
        """
        Write the buffer to a temporary file.
        """
        try:
            with open(self.temp_file_path, "a") as f:
                for entry in self._buffer:
                    logger, method_name, event_dict = entry
                    json.dump({
                        "timestamp": time.time(),
                        "method_name": method_name,
                        "event_dict": event_dict,
                    }, f)
                    f.write("\n")
            
            # Clear the buffer after writing to file
            self._buffer.clear()
        except Exception:
            # Failed to write to temp file, keep the buffer in memory
            pass
    
    def recover(self) -> None:
        """
        Recover log entries from the temporary file.
        """
        try:
            if not os.path.exists(self.temp_file_path):
                return
            
            with open(self.temp_file_path, "r") as f:
                lines = f.readlines()
            
            # Try to process each line
            successful = []
            failed = []
            
            for i, line in enumerate(lines):
                try:
                    data = json.loads(line)
                    method_name = data["method_name"]
                    event_dict = data["event_dict"]
                    
                    # We can't recover the original logger, so we'll use a simple logger
                    logger = logging.getLogger("structlog.recovery")
                    logger.log(getattr(logging, method_name.upper(), logging.INFO), event_dict)
                    successful.append(i)
                except Exception:
                    failed.append(i)
            
            # If all entries were successful, delete the temp file
            if len(successful) == len(lines):
                os.unlink(self.temp_file_path)
            else:
                # Otherwise, write back the failed entries
                with open(self.temp_file_path, "w") as f:
                    for i in failed:
                        f.write(lines[i])
        except Exception:
            # Failed to recover from temp file, leave it for later
            pass


class ExceptionMonitor:
    """
    Monitor for tracking exceptions in log processing.
    """
    _instance: ClassVar[Optional[ExceptionMonitor]] = None
    
    def __init__(self):
        self._exception_counts: Dict[str, int] = {}  # Exception type to count
        self._processor_exceptions: Dict[str, int] = {}  # Processor name to exception count
        self._lock = threading.Lock()
    
    @classmethod
    def get_instance(cls) -> ExceptionMonitor:
        """
        Get the singleton instance of the ExceptionMonitor.
        """
        if cls._instance is None:
            cls._instance = ExceptionMonitor()
        return cls._instance
    
    def record_exception(self, exc_type: str, processor_name: Optional[str] = None) -> None:
        """
        Record an exception occurrence.
        """
        with self._lock:
            # Update exception type count
            self._exception_counts[exc_type] = self._exception_counts.get(exc_type, 0) + 1
            
            # Update processor exception count
            if processor_name:
                self._processor_exceptions[processor_name] = self._processor_exceptions.get(processor_name, 0) + 1
    
    def get_exception_stats(self) -> Dict[str, Any]:
        """
        Get statistics about recorded exceptions.
        """
        with self._lock:
            return {
                "total_exceptions": sum(self._exception_counts.values()),
                "exception_counts": self._exception_counts.copy(),
                "processor_exceptions": self._processor_exceptions.copy(),
            }
    
    def reset_stats(self) -> None:
        """
        Reset all exception statistics.
        """
        with self._lock:
            self._exception_counts.clear()
            self._processor_exceptions.clear()


# Helper functions
def wrap_processors_with_exception_handling(
    processors: Iterable[Processor],
    exception_handlers: Optional[List[ExceptionHandler]] = None,
    fallback_processor: Optional[Processor] = None,
) -> List[Processor]:
    """
    Wrap a list of processors with exception handling.

    Args:
        processors: The processors to wrap.
        exception_handlers: The exception handlers to use.
        fallback_processor: The fallback processor to use when a processor fails.

    Returns:
        A new list of processors with exception handling wrapped around each one.
    """
    wrapped_processors = []
    
    # Add the ExceptionContextCollector first
    wrapped_processors.append(ExceptionContextCollector())
    
    # Wrap each processor with exception handling
    for processor in processors:
        wrapper = ProcessorWrapper(processor, exception_handlers)
        if fallback_processor:
            wrapper.set_fallback_processor(fallback_processor)
        wrapped_processors.append(wrapper)
    
    return wrapped_processors


def create_default_exception_handlers() -> List[ExceptionHandler]:
    """
    Create a list of default exception handlers.
    """
    return [
        NullPointerExceptionHandler(),
        NetworkTimeoutHandler(),
        CircularReferenceHandler(),
    ]
