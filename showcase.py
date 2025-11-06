#!/usr/bin/env python3
"""
Showcase of the new structlog features:
1. Causal relationship graph
2. NLP semantic understanding
3. Multi-modal log fusion
4. Anomaly detection
5. Distributed log consistency
"""

import structlog
import time

# Configure structlog with all new processors
structlog.configure(
    processors=[
        structlog.causal.causal_processor,
        structlog.nlp.nlp_processor,
        structlog.anomaly.anomaly_processor,
        structlog.consistency.consistency_processor,
        structlog.multimodal.multimodal_processor,
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.JSONRenderer(indent=2),
    ],
    logger_factory=structlog.PrintLoggerFactory(),
)

logger = structlog.get_logger()

print("=" * 60)
print("Structlog Advanced Features Showcase")
print("=" * 60)

# 1. Causal Relationship Graph Demo
print("\n1. Causal Relationship Graph Demo:")
print("-" * 40)

# Start a new correlation context
structlog.causal.bind_correlation_id("user-12345-order-67890")

# Log a user action
logger.info("User clicked 'Place Order' button", user_id="user-12345", order_id="order-67890")

# Simulate API call
logger.info("API received order request", endpoint="/api/orders", method="POST", response_time=0.123)

# Simulate database operation
logger.info("Database inserting order record", table="orders", resource_name="orders.db")

# Simulate payment processing
logger.info("Payment gateway processing transaction", gateway="stripe", amount=100.0)

# Simulate error
logger.error("Payment failed due to timeout", error_code="PAY-001", gateway="stripe")

# 2. NLP Semantic Understanding Demo
print("\n2. NLP Semantic Understanding Demo:")
print("-" * 40)

# Log with natural language message
logger.info("Creating new user account for user_id=john123 with email john@example.com")

# Log with error message
logger.error("Failed to delete resource file=/tmp/data.txt due to permission denied")

# 3. Anomaly Detection Demo
print("\n3. Anomaly Detection Demo:")
print("-" * 40)

# Generate normal response times
for i in range(5):
    logger.info("API request processed", endpoint="/api/users", response_time=0.1 + (i * 0.01))

# Generate an anomaly (slow response)
logger.info("API request processed", endpoint="/api/users", response_time=2.5)

# 4. Distributed Log Consistency Demo
print("\n4. Distributed Log Consistency Demo:")
print("-" * 40)

# Log events with consistency metadata
for i in range(3):
    logger.info(f"Processing task {i}", task_id=f"task-{i}", status="running")
    time.sleep(0.01)

# 5. Multi-modal Log Fusion Demo
print("\n5. Multi-modal Log Fusion Demo:")
print("-" * 40)

# Get the multi-modal fusion engine
fusion = structlog.multimodal.get_multi_modal_fusion()
query_engine = structlog.multimodal.get_unified_query_engine()

# Normalize different log formats
json_log = '{"timestamp": "2023-01-01T12:00:00", "level": "INFO", "message": "JSON log message", "user_id": "test-123"}'
text_log = "2023-01-01 12:00:01,123 INFO app.module: Text log message"
metric_log = "http_requests_total{endpoint='/api/orders', method='POST'} 100 1234567890"

try:
    normalized_json = fusion.normalize(json_log, format_type="json")
    normalized_text = fusion.normalize(text_log, format_type="text")
    normalized_metric = fusion.normalize(metric_log, format_type="metrics")
    
    print(f"Normalized JSON: {normalized_json}")
    print(f"Normalized Text: {normalized_text}")
    print(f"Normalized Metric: {normalized_metric}")
    
    # Index normalized logs
    query_engine.index_log(normalized_json)
    query_engine.index_log(normalized_text)
    query_engine.index_log(normalized_metric)
    
    # Query logs
    print("\nQuery results (all logs):")
    results = query_engine.query({})
    for result in results:
        print(f"  - {result.get('message', 'No message')}")
        
except Exception as e:
    print(f"Error: {e}")

# Generate causal graph report
print("\n6. Causal Graph Analysis:")
print("-" * 40)

graph = structlog.causal.get_causal_graph()
correlation_id = structlog.causal.get_current_correlation_id()

if correlation_id:
    events = graph.get_events_by_correlation_id(correlation_id)
    print(f"Events for correlation ID {correlation_id}:")
    for event in events:
        print(f"  - {event.event_id} (parent: {event.parent_id}) - {event.event_dict.get('message', 'No message')}")

# Generate consistency audit report
print("\n7. Consistency Audit Report:")
print("-" * 40)

tracker = structlog.consistency.get_consistency_tracker()
audit_report = tracker.generate_audit_report()
print(f"Total entries: {audit_report['total_entries']}")
print(f"Corrupted entries: {audit_report['corrupted_entries']}")
print(f"Corruption rate: {audit_report['corruption_rate']:.2%}")
print(f"Average clock drift: {audit_report['clock_drift_stats']['average']:.6f}s")

print("\n" + "=" * 60)
print("Showcase completed!")
print("=" * 60)
