# SPDX-License-Identifier: MIT OR Apache-2.0
# This file is dual licensed under the terms of the Apache License, Version
# 2.0, and the MIT License.  See the LICENSE file in the root of this
# repository for complete details.

"""
Adaptive threshold-based log anomaly detection and dynamic response system.
"""

from __future__ import annotations

import collections
import statistics
from typing import Any, Callable, Dict, List, Optional, Tuple

from structlog.typing import EventDict, Processor, WrappedLogger


class Baseline:
    """
    Represents a dynamic baseline for a specific log feature.
    """
    def __init__(
        self,
        window_size: int = 100,
        alpha: float = 0.1,
        threshold_multiplier: float = 3.0,
    ):
        self.window_size = window_size
        self.alpha = alpha  # Smoothing factor for EMA
        self.threshold_multiplier = threshold_multiplier
        self.values = collections.deque(maxlen=window_size)
        self.ema_mean: Optional[float] = None
        self.ema_std: Optional[float] = None

    def update(self, value: float) -> None:
        """
        Update the baseline with a new value.
        """
        self.values.append(value)
        
        if len(self.values) < 2:
            return
        
        # Calculate EMA mean and standard deviation
        if self.ema_mean is None:
            self.ema_mean = value
            self.ema_std = statistics.stdev(self.values)
        else:
            # Update mean using EMA
            self.ema_mean = self.alpha * value + (1 - self.alpha) * self.ema_mean
            
            # Calculate current standard deviation for the window
            current_std = statistics.stdev(self.values)
            # Update std using EMA
            self.ema_std = self.alpha * current_std + (1 - self.alpha) * self.ema_std

    def is_anomalous(self, value: float) -> Tuple[bool, float, float]:
        """
        Check if a value is anomalous compared to the baseline.
        
        Returns: (is_anomalous, z_score, threshold)
        """
        if self.ema_mean is None or self.ema_std is None or self.ema_std == 0:
            return False, 0.0, 0.0
        
        z_score = abs(value - self.ema_mean) / self.ema_std
        threshold = self.ema_mean + (self.threshold_multiplier * self.ema_std)
        
        return z_score > self.threshold_multiplier, z_score, threshold


class AnomalyDetector:
    """
    Detects anomalies in log events based on adaptive baselines.
    """
    def __init__(self):
        self._baselines: Dict[str, Baseline] = {}
        self._feature_extractors: Dict[str, Callable[[EventDict], float]] = {
            "error_rate": self._extract_error_rate,
            "response_time": self._extract_response_time,
            "event_frequency": self._extract_event_frequency,
        }
        self._event_counter = 0

    def _extract_error_rate(self, event_dict: EventDict) -> float:
        """Extract error rate feature from log event."""
        return 1.0 if event_dict.get("level") in ["ERROR", "CRITICAL"] else 0.0

    def _extract_response_time(self, event_dict: EventDict) -> float:
        """Extract response time feature from log event."""
        return float(event_dict.get("response_time", 0.0))

    def _extract_event_frequency(self, event_dict: EventDict) -> float:
        """Extract event frequency feature from log event."""
        self._event_counter += 1
        return float(self._event_counter)

    def add_feature_extractor(self, feature_name: str, extractor: Callable[[EventDict], float]) -> None:
        """
        Add a custom feature extractor.
        """
        self._feature_extractors[feature_name] = extractor

    def add_baseline(self, feature_name: str, baseline: Baseline) -> None:
        """
        Add a custom baseline for a feature.
        """
        self._baselines[feature_name] = baseline

    def detect_anomalies(self, event_dict: EventDict) -> Dict[str, Any]:
        """
        Detect anomalies in a log event.
        """
        anomalies: Dict[str, Any] = {}
        
        for feature_name, extractor in self._feature_extractors.items():
            try:
                value = extractor(event_dict)
                
                # Get or create baseline
                if feature_name not in self._baselines:
                    self._baselines[feature_name] = Baseline()
                
                baseline = self._baselines[feature_name]
                
                # Update baseline first
                baseline.update(value)
                
                # Check for anomaly
                is_anomalous, z_score, threshold = baseline.is_anomalous(value)
                
                if is_anomalous:
                    anomalies[feature_name] = {
                        "value": value,
                        "mean": baseline.ema_mean,
                        "std": baseline.ema_std,
                        "z_score": z_score,
                        "threshold": threshold,
                    }
            except Exception:
                # Skip if feature extraction fails
                continue
        
        return anomalies


class RiskAssessor:
    """
    Assesses the risk level of detected anomalies.
    """
    def __init__(self):
        self._feature_weights: Dict[str, float] = {
            "error_rate": 0.5,
            "response_time": 0.3,
            "event_frequency": 0.2,
        }
        self._risk_thresholds: Dict[str, float] = {
            "low": 0.0,
            "medium": 0.5,
            "high": 1.0,
        }

    def set_feature_weights(self, weights: Dict[str, float]) -> None:
        """
        Set custom weights for features.
        """
        self._feature_weights.update(weights)

    def set_risk_thresholds(self, thresholds: Dict[str, float]) -> None:
        """
        Set custom risk thresholds.
        """
        self._risk_thresholds.update(thresholds)

    def assess_risk(self, anomalies: Dict[str, Any]) -> Tuple[str, float]:
        """
        Assess risk level based on detected anomalies.
        
        Returns: (risk_level, risk_score)
        """
        if not anomalies:
            return "low", 0.0
        
        total_weight = sum(self._feature_weights.values())
        if total_weight == 0:
            return "low", 0.0
        
        # Calculate weighted risk score
        risk_score = 0.0
        for feature_name, anomaly_data in anomalies.items():
            if feature_name in self._feature_weights:
                weight = self._feature_weights[feature_name]
                z_score = anomaly_data["z_score"]
                # Normalize z-score to 0-1 range
                normalized_score = min(z_score / 10.0, 1.0)  # Cap at 10x std
                risk_score += weight * normalized_score
        
        risk_score = risk_score / total_weight
        
        # Determine risk level
        if risk_score >= self._risk_thresholds["high"]:
            return "high", risk_score
        elif risk_score >= self._risk_thresholds["medium"]:
            return "medium", risk_score
        else:
            return "low", risk_score


class ResponseEngine:
    """
    Executes dynamic responses based on risk levels.
    """
    def __init__(self):
        self._response_actions: Dict[str, List[Callable[[EventDict, Dict[str, Any], str, float], None]]] = {
            "low": [self._log_anomaly],
            "medium": [self._log_anomaly, self._notify_team],
            "high": [self._log_anomaly, self._notify_team, self._execute_preset_actions],
        }

    def _log_anomaly(self, event_dict: EventDict, anomalies: Dict[str, Any], risk_level: str, risk_score: float) -> None:
        """Log the anomaly."""
        print(f"[Anomaly] Risk: {risk_level} ({risk_score:.2f}), Anomalies: {anomalies}, Event: {event_dict}")

    def _notify_team(self, event_dict: EventDict, anomalies: Dict[str, Any], risk_level: str, risk_score: float) -> None:
        """Notify the team about the anomaly."""
        print(f"[Notification] Risk: {risk_level} anomaly detected. Please investigate.")

    def _execute_preset_actions(self, event_dict: EventDict, anomalies: Dict[str, Any], risk_level: str, risk_score: float) -> None:
        """Execute preset high-risk actions."""
        print(f"[High Risk Action] Executing preset actions for risk level: {risk_level}")

    def add_response_action(self, risk_level: str, action: Callable[[EventDict, Dict[str, Any], str, float], None]) -> None:
        """
        Add a custom response action for a risk level.
        """
        if risk_level not in self._response_actions:
            self._response_actions[risk_level] = []
        self._response_actions[risk_level].append(action)

    def respond(self, event_dict: EventDict, anomalies: Dict[str, Any], risk_level: str, risk_score: float) -> None:
        """
        Execute appropriate responses based on risk level.
        """
        actions = self._response_actions.get(risk_level, [self._log_anomaly])
        for action in actions:
            try:
                action(event_dict, anomalies, risk_level, risk_score)
            except Exception as e:
                print(f"[Response Error] Failed to execute action: {e}")


# Global instances
_anomaly_detector = AnomalyDetector()
_risk_assessor = RiskAssessor()
_response_engine = ResponseEngine()


def anomaly_processor(logger: WrappedLogger, method_name: str, event_dict: EventDict) -> EventDict:
    """
    Processor that detects anomalies and triggers responses.
    """
    # Detect anomalies
    anomalies = _anomaly_detector.detect_anomalies(event_dict)
    
    if anomalies:
        # Assess risk
        risk_level, risk_score = _risk_assessor.assess_risk(anomalies)
        
        # Add anomaly info to event dict
        event_dict["anomalies"] = anomalies
        event_dict["risk_level"] = risk_level
        event_dict["risk_score"] = risk_score
        
        # Trigger response
        _response_engine.respond(event_dict, anomalies, risk_level, risk_score)
    
    return event_dict


def get_anomaly_detector() -> AnomalyDetector:
    """
    Get the global anomaly detector instance.
    """
    return _anomaly_detector


def get_risk_assessor() -> RiskAssessor:
    """
    Get the global risk assessor instance.
    """
    return _risk_assessor


def get_response_engine() -> ResponseEngine:
    """
    Get the global response engine instance.
    """
    return _response_engine
