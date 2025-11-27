"""
示例：如何使用 structlog 的异常增强处理机制
"""

import sys
import os
import time
import structlog
from structlog import configure, get_logger
from structlog.stdlib import add_log_level, PositionalArgumentsFormatter
from structlog.processors import TimeStamper, JSONRenderer
from structlog.exception_handling import (
    NullPointerExceptionHandler,
    NetworkTimeoutHandler,
    CircularReferenceHandler,
    wrap_processors_with_exception_handling,
    ExceptionMonitor,
)

# 添加src目录到Python路径
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'src'))

print("=== structlog 异常增强处理机制示例 ===")
print()

# 1. 配置异常处理
print("1. 配置异常处理...")

# 创建异常处理器
exception_handlers = [
    NullPointerExceptionHandler(),
    NetworkTimeoutHandler(max_retries=2, retry_delay=0.1),
    CircularReferenceHandler(),
]

# 创建异常监控
monitor = ExceptionMonitor()

# 配置日志
configure(
    processors=[
        add_log_level,
        PositionalArgumentsFormatter(),
        TimeStamper(fmt="iso"),
        # 使用异常处理包装器包装JSONRenderer
        *wrap_processors_with_exception_handling(
            [JSONRenderer()],
            exception_handlers=exception_handlers
        )
    ],
    logger_factory=structlog.PrintLoggerFactory(),
    enable_exception_handling=True
)

logger = get_logger("example.logger")

print("✓ 异常处理配置完成")
print()

# 2. 测试正常日志
print("2. 测试正常日志...")
try:
    logger.info("这是一条正常的日志消息", user="john", action="login")
    print("✓ 正常日志记录成功")
except Exception as e:
    print(f"✗ 正常日志记录失败: {e}")
print()

# 3. 测试空指针异常处理
print("3. 测试空指针异常处理...")
try:
    # 模拟一个会导致空指针异常的场景
    user = None
    logger.info("用户操作", user_name=user.name, action="view_profile")
except Exception as e:
    print(f"✗ 空指针异常处理失败: {e}")
else:
    print("✓ 空指针异常被成功处理")
print()

# 4. 测试循环引用处理
print("4. 测试循环引用处理...")
try:
    # 创建一个循环引用对象
    obj = {}
    obj["self"] = obj
    logger.info("处理循环引用对象", data=obj)
except Exception as e:
    print(f"✗ 循环引用处理失败: {e}")
else:
    print("✓ 循环引用被成功处理")
print()

# 5. 测试网络超时处理
print("5. 测试网络超时处理...")

# 创建一个模拟网络超时的处理器
def simulate_network_processor(logger, method_name, event_dict):
    """模拟网络超时的处理器"""
    print("   模拟网络请求...")
    time.sleep(0.1)
    # 模拟网络超时
    import socket
    raise socket.timeout("连接超时: 无法连接到远程服务器")

# 使用异常处理包装这个处理器
wrapped_processor = wrap_processors_with_exception_handling(
    [simulate_network_processor],
    exception_handlers=exception_handlers
)[0]

try:
    wrapped_processor(logger, "info", {"event": "测试网络超时"})
except Exception as e:
    print(f"✗ 网络超时处理失败: {e}")
else:
    print("✓ 网络超时被成功处理")
print()

# 6. 查看异常统计
print("6. 查看异常统计...")
stats = monitor.get_stats()
print(f"   总异常数: {stats['total_exceptions']}")
print(f"   异常类型分布: {stats['exception_types']}")
print()

print("=== 示例结束 ===")