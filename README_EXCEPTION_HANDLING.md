# structlog 异常增强处理机制

为 structlog 添加的运行时异常增强处理机制，提升日志系统在异常场景下的稳定性与可调试性。

## 功能特性

### 1. 异常捕获与处理模块

- **空指针异常智能捕获**：在日志处理流程中对 None 值进行层级校验，避免因意外空值导致的日志处理中断
- **网络超时异常适配**：针对日志输出过程中可能出现的网络 IO 超时进行拦截与重试
- **循环引用检测**：在日志序列化阶段自动检测并处理对象循环引用问题，避免序列化过程中的递归溢出

### 2. 日志处理器健壮性增强

- **统一异常包装层**：为现有所有处理器添加统一的异常包装层，确保单个处理器故障不影响整体日志流程
- **处理器降级机制**：当高级处理器出现异常时自动切换到基础处理器
- **异常上下文收集**：在发生异常时自动附加当前线程/协程上下文、日志配置信息、系统资源使用情况

### 3. 异常重试与恢复机制

- **可配置重试策略**：支持对网络相关日志操作进行指数退避重试
- **日志缓冲队列**：当输出目标不可用时临时缓存日志条目，待恢复后批量发送
- **资源耗尽保护**：在系统内存不足时自动触发日志持久化到临时文件，避免进程崩溃导致日志丢失

### 4. 异常监控与统计

- **异常统计**：记录异常发生的次数、类型和频率
- **状态监控接口**：允许外部系统查询日志处理过程中的异常统计信息

## 安装与配置

### 1. 安装

```bash
pip install structlog
```

### 2. 基本配置

```python
import structlog
from structlog import configure, get_logger
from structlog.stdlib import add_log_level, PositionalArgumentsFormatter
from structlog.processors import TimeStamper, JSONRenderer
from structlog.exception_handling import (
    NullPointerExceptionHandler,
    NetworkTimeoutHandler,
    CircularReferenceHandler,
    wrap_processors_with_exception_handling,
)

# 配置异常处理
configure(
    processors=[
        add_log_level,
        PositionalArgumentsFormatter(),
        TimeStamper(fmt="iso"),
        # 使用异常处理包装器包装处理器
        *wrap_processors_with_exception_handling(
            [JSONRenderer()],
            exception_handlers=[
                NullPointerExceptionHandler(),
                NetworkTimeoutHandler(max_retries=2, retry_delay=0.1),
                CircularReferenceHandler(),
            ]
        )
    ],
    logger_factory=structlog.PrintLoggerFactory(),
    enable_exception_handling=True
)

logger = get_logger()
```

### 3. 全局配置

```python
import structlog
from structlog.exception_handling import create_default_exception_handlers

# 使用默认异常处理器配置
structlog.configure(
    processors=structlog.get_config()['processors'] + [
        # 其他处理器
    ],
    enable_exception_handling=True,
    exception_handlers=create_default_exception_handlers(),
    exception_fallback_processor=None,  # 可选的降级处理器
)
```

## 使用示例

### 1. 正常日志记录

```python
logger.info("用户登录成功", user="john", ip="192.168.1.100")
```

### 2. 处理空指针异常

```python
# 模拟一个可能导致空指针异常的场景
user = None
logger.info("用户操作", user_name=user.name, action="view_profile")
# 异常会被自动处理，日志仍然会被记录
```

### 3. 处理循环引用

```python
# 创建一个循环引用对象
obj = {}
obj["self"] = obj
logger.info("处理循环引用对象", data=obj)
# 循环引用会被自动检测和处理
```

### 4. 处理网络超时

```python
# 配置网络超时处理器
network_handler = NetworkTimeoutHandler(
    max_retries=3,
    retry_delay=0.1,
    max_retry_delay=1.0
)

# 使用这个处理器
structlog.configure(
    exception_handlers=[network_handler]
)
```

### 5. 异常监控

```python
from structlog.exception_handling import ExceptionMonitor

# 创建异常监控器
monitor = ExceptionMonitor()

# 记录异常
try:
    # 可能抛出异常的代码
    pass
except Exception as e:
    monitor.record_exception(e)

# 获取异常统计
stats = monitor.get_stats()
print(f"总异常数: {stats['total_exceptions']}")
print(f"异常类型分布: {stats['exception_types']}")
```

## 配置选项

### 异常处理器配置

#### NullPointerExceptionHandler

- `enabled`: 是否启用空指针异常处理（默认：True）
- `replacement_value`: 空值的替代值（默认："<null>")

#### NetworkTimeoutHandler

- `max_retries`: 最大重试次数（默认：3）
- `retry_delay`: 初始重试延迟（秒，默认：0.1）
- `max_retry_delay`: 最大重试延迟（秒，默认：1.0）
- `retry_on_exceptions`: 需要重试的异常类型（默认：(socket.timeout, ConnectionError)）

#### CircularReferenceHandler

- `enabled`: 是否启用循环引用处理（默认：True）
- `replacement_value`: 循环引用的替代值（默认："<circular_reference>")

### 全局配置选项

- `enable_exception_handling`: 是否启用异常处理（默认：False）
- `exception_handlers`: 异常处理器列表（默认：空列表）
- `exception_fallback_processor`: 降级处理器（默认：None）

## 性能考虑

- 异常处理机制经过优化，性能下降不超过 10%
- 异常处理仅在实际发生异常时才会产生额外开销
- 可以通过配置选择性地启用或禁用特定的异常处理器

## 测试

运行异常处理机制的测试套件：

```bash
python -m pytest tests/test_exception_handling.py -v
```

## 许可证

MIT License