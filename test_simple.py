import sys
import os

# 添加src目录到Python路径
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'src'))

from structlog.exception_handling import (
    NullPointerExceptionHandler,
    NetworkTimeoutHandler,
    CircularReferenceHandler,
    ProcessorWrapper,
    ExceptionContextCollector,
)

print("Testing exception handling modules...")

# 测试空指针异常处理器
try:
    handler = NullPointerExceptionHandler()
    print("✓ NullPointerExceptionHandler created successfully")
except Exception as e:
    print(f"✗ Failed to create NullPointerExceptionHandler: {e}")

# 测试网络超时异常处理器
try:
    handler = NetworkTimeoutHandler(max_retries=3, retry_delay=0.1)
    print("✓ NetworkTimeoutHandler created successfully")
except Exception as e:
    print(f"✗ Failed to create NetworkTimeoutHandler: {e}")

# 测试循环引用异常处理器
try:
    handler = CircularReferenceHandler()
    print("✓ CircularReferenceHandler created successfully")
except Exception as e:
    print(f"✗ Failed to create CircularReferenceHandler: {e}")

# 测试异常上下文收集器
try:
    collector = ExceptionContextCollector()
    print("✓ ExceptionContextCollector created successfully")
except Exception as e:
    print(f"✗ Failed to create ExceptionContextCollector: {e}")

# 测试处理器包装器
try:
    def test_processor(logger, method_name, event_dict):
        return event_dict
    
    wrapper = ProcessorWrapper(test_processor, [NullPointerExceptionHandler()])
    print("✓ ProcessorWrapper created successfully")
except Exception as e:
    print(f"✗ Failed to create ProcessorWrapper: {e}")

print("All tests completed!")