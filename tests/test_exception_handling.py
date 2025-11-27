import sys
import unittest
import time
import gc
from unittest.mock import Mock, patch
import structlog
from structlog import configure, get_logger
from structlog.exception_handling import (
    ExceptionHandler,
    NullPointerExceptionHandler,
    NetworkTimeoutHandler,
    CircularReferenceHandler,
    ProcessorWrapper,
    ExceptionContextCollector,
    RetryPolicy,
    LogBuffer,
    ResourceProtection,
    ExceptionMonitor,
    wrap_processors_with_exception_handling,
    create_default_exception_handlers,
)
from structlog.processors import JSONRenderer, LogfmtRenderer, ConsoleRenderer

class TestExceptionHandling(unittest.TestCase):
    """测试异常处理机制"""
    
    def setUp(self):
        """设置测试环境"""
        # 重置配置
        structlog.reset_defaults()
        # 创建一个模拟的logger
        self.mock_logger = Mock()
        self.mock_logger.name = "test.logger"
        
    def test_null_pointer_exception_handler(self):
        """测试空指针异常处理器"""
        handler = NullPointerExceptionHandler()
        
        # 创建一个会导致空指针异常的处理器
        def faulty_processor(logger, method_name, event_dict):
            # 尝试访问None的属性
            event_dict["none_value"].some_attr
            return event_dict
        
        # 包装处理器
        wrapped = ProcessorWrapper(faulty_processor, [handler])
        
        # 测试处理空指针异常
        event_dict = {"event": "test", "none_value": None}
        result = wrapped(self.mock_logger, "info", event_dict)
        
        # 验证异常被处理
        self.assertIn("_exception_handled", result)
        self.assertIn("_null_pointer_fixed", result)
        self.assertEqual(result["_exception_type"], "AttributeError")
        
    def test_network_timeout_exception_handler(self):
        """测试网络超时异常处理器"""
        handler = NetworkTimeoutHandler(max_retries=2, retry_delay=0.01)
        
        # 创建一个会导致超时异常的处理器
        attempts = []
        def faulty_processor(logger, method_name, event_dict):
            attempts.append(1)
            # 模拟网络超时
            import socket
            raise socket.timeout("Connection timed out")
        
        # 包装处理器
        wrapped = ProcessorWrapper(faulty_processor, [handler])
        
        # 测试处理超时异常
        event_dict = {"event": "test"}
        
        # 第一次调用应该会重试
        with self.assertRaises(Exception):
            wrapped(self.mock_logger, "info", event_dict)
        
        # 验证重试次数
        self.assertEqual(len(attempts), 3)  # 1 + 2 retries
        
    def test_circular_reference_handler(self):
        """测试循环引用处理器"""
        handler = CircularReferenceHandler()
        
        # 创建一个会导致循环引用的处理器
        def faulty_processor(logger, method_name, event_dict):
            # 创建循环引用
            obj = {}
            obj["self"] = obj
            event_dict["circular"] = obj
            # 尝试序列化
            import json
            json.dumps(event_dict)
            return event_dict
        
        # 包装处理器
        wrapped = ProcessorWrapper(faulty_processor, [handler])
        
        # 测试处理循环引用
        event_dict = {"event": "test"}
        result = wrapped(self.mock_logger, "info", event_dict)
        
        # 验证异常被处理
        self.assertIn("_exception_handled", result)
        self.assertIn("_circular_reference_fixed", result)
        self.assertEqual(result["_exception_type"], "RecursionError")
        
    def test_processor_wrapper(self):
        """测试处理器包装器"""
        # 创建一个正常的处理器
        def normal_processor(logger, method_name, event_dict):
            event_dict["processed"] = True
            return event_dict
        
        # 创建一个会抛出异常的处理器
        def error_processor(logger, method_name, event_dict):
            raise ValueError("Test error")
        
        # 创建异常处理器
        handler = Mock(spec=ExceptionHandler)
        handler.can_handle.return_value = True
        handler.handle_exception.return_value = {"event": "handled"}
        
        # 包装正常处理器
        wrapped_normal = ProcessorWrapper(normal_processor, [handler])
        result = wrapped_normal(self.mock_logger, "info", {"event": "test"})
        self.assertTrue(result["processed"])
        
        # 包装错误处理器
        wrapped_error = ProcessorWrapper(error_processor, [handler])
        result = wrapped_error(self.mock_logger, "info", {"event": "test"})
        
        # 验证异常被处理
        handler.can_handle.assert_called_once()
        handler.handle_exception.assert_called_once()
        self.assertEqual(result["event"], "handled")
        
    def test_exception_context_collector(self):
        """测试异常上下文收集器"""
        collector = ExceptionContextCollector()
        
        try:
            raise ValueError("Test error")
        except Exception as e:
            context = collector.collect_context(e)
        
        # 验证上下文信息
        self.assertIn("exception_type", context)
        self.assertIn("exception_message", context)
        self.assertIn("exception_traceback", context)
        self.assertIn("thread_id", context)
        self.assertIn("thread_name", context)
        self.assertIn("process_id", context)
        self.assertIn("process_name", context)
        self.assertIn("timestamp", context)
        
    def test_retry_policy(self):
        """测试重试策略"""
        policy = RetryPolicy(max_retries=3, base_delay=0.01, max_delay=0.1)
        
        # 测试重试次数
        self.assertTrue(policy.should_retry(0))
        self.assertTrue(policy.should_retry(2))
        self.assertFalse(policy.should_retry(3))
        
        # 测试退避延迟
        delays = []
        for i in range(3):
            delays.append(policy.get_delay(i))
            time.sleep(delays[-1])
        
        # 验证延迟是递增的
        self.assertTrue(delays[0] <= delays[1] <= delays[2])
        self.assertLessEqual(delays[-1], 0.1)
        
    def test_log_buffer(self):
        """测试日志缓冲"""
        buffer = LogBuffer(max_size=3)
        
        # 添加日志条目
        buffer.add_entry({"event": "test1"})
        buffer.add_entry({"event": "test2"})
        buffer.add_entry({"event": "test3"})
        
        # 验证缓冲大小
        self.assertEqual(len(buffer), 3)
        
        # 添加第4个条目，应该移除最旧的
        buffer.add_entry({"event": "test4"})
        self.assertEqual(len(buffer), 3)
        
        # 获取所有条目
        entries = buffer.get_all_entries()
        self.assertEqual(len(entries), 3)
        
        # 清空缓冲
        buffer.clear()
        self.assertEqual(len(buffer), 0)
        
    def test_resource_protection(self):
        """测试资源保护"""
        protection = ResourceProtection(
            memory_threshold=0.95,  # 设置很高的阈值，确保测试不会触发实际的内存保护
            max_file_size=1024
        )
        
        # 测试内存检查（应该返回False，因为阈值设置得很高）
        self.assertFalse(protection.is_memory_low())
        
        # 测试临时文件功能
        with patch('structlog.exception_handling.tempfile.NamedTemporaryFile') as mock_temp:
            mock_file = Mock()
            mock_temp.return_value.__enter__.return_value = mock_file
            
            # 保存日志到临时文件
            protection.save_to_temp_file([{"event": "test"}])
            
            # 验证临时文件被创建和写入
            mock_temp.assert_called_once()
            mock_file.write.assert_called_once()
        
    def test_exception_monitor(self):
        """测试异常监控"""
        monitor = ExceptionMonitor()
        
        # 记录异常
        monitor.record_exception(ValueError("Test error"))
        monitor.record_exception(TypeError("Another error"))
        monitor.record_exception(ValueError("Third error"))
        
        # 验证异常统计
        stats = monitor.get_stats()
        self.assertEqual(stats["total_exceptions"], 3)
        self.assertEqual(stats["exception_types"]["ValueError"], 2)
        self.assertEqual(stats["exception_types"]["TypeError"], 1)
        
        # 测试重置统计
        monitor.reset_stats()
        stats = monitor.get_stats()
        self.assertEqual(stats["total_exceptions"], 0)
        self.assertEqual(len(stats["exception_types"]), 0)
        
    def test_wrap_processors_with_exception_handling(self):
        """测试用异常处理包装处理器链"""
        # 创建处理器链
        processors = [
            lambda logger, method_name, event_dict: {
                **event_dict, 
                "processed1": True
            },
            lambda logger, method_name, event_dict: {
                **event_dict, 
                "processed2": True
            }
        ]
        
        # 创建异常处理器
        handlers = [NullPointerExceptionHandler()]
        
        # 包装处理器链
        wrapped_processors = wrap_processors_with_exception_handling(
            processors, 
            handlers
        )
        
        # 测试处理正常事件
        event_dict = {"event": "test"}
        result = event_dict
        for processor in wrapped_processors:
            result = processor(self.mock_logger, "info", result)
        
        self.assertTrue(result["processed1"])
        self.assertTrue(result["processed2"])
        
    def test_create_default_exception_handlers(self):
        """测试创建默认异常处理器"""
        handlers = create_default_exception_handlers()
        
        # 验证默认处理器数量
        self.assertEqual(len(handlers), 3)
        
        # 验证处理器类型
        self.assertIsInstance(handlers[0], NullPointerExceptionHandler)
        self.assertIsInstance(handlers[1], NetworkTimeoutHandler)
        self.assertIsInstance(handlers[2], CircularReferenceHandler)
        
    def test_configure_with_exception_handling(self):
        """测试通过configure启用异常处理"""
        # 配置日志
        configure(
            processors=[
                structlog.stdlib.add_log_level,
                structlog.stdlib.PositionalArgumentsFormatter(),
                structlog.processors.TimeStamper(fmt="iso"),
                structlog.processors.JSONRenderer()
            ],
            logger_factory=structlog.stdlib.LoggerFactory(),
            enable_exception_handling=True
        )
        
        # 获取日志器并测试
        logger = get_logger()
        
        # 测试正常日志
        logger.info("test message", key="value")
        
        # 测试会导致异常的日志
        try:
            # 这应该触发空指针异常处理器
            logger.info("test null pointer", null_value=None)
        except Exception:
            self.fail("日志处理不应该抛出异常")

if __name__ == '__main__':
    unittest.main()