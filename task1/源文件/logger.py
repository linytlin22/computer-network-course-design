"""
【日志记录模块】
基于Python logging模块，将所有收发事件写入logs/run_log.txt。
支持多线程并发写入，避免日志内容交错。
日志格式示例：
    2026-06-03 14:15:10.123   #时间戳
    SEND Type=1 N=25    #事件
"""

import logging      #Python标准日志库，提供分级日志、格式化、处理器等功能
import os           #操作系统接口，用于文件/目录操作
import threading    #线程模块，用于实现线程锁，保证多线程写日志时的安全性
import time         #用于time.sleep()实现短暂等待
from datetime import datetime  #获取带毫秒的时间戳，可以和wiresharck对照

# 日志文件路径
_LOG_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'logs')
_LOG_FILE = os.path.join(_LOG_DIR, 'run_log.txt')
_LOCK_FILE = os.path.join(_LOG_DIR, 'run_log.lock')

# 确保logs目录存在
os.makedirs(_LOG_DIR, exist_ok=True)

# 进程内线程锁
_thread_lock = threading.Lock()


class SafeFileHandler(logging.Handler):
    """
    线程/进程安全的文件Handler。
    通过lock文件（O_EXCL 创建）实现跨进程互斥，
    配合线程锁实现同一进程内多线程安全写入。
    """

    def __init__(self, filename: str, encoding: str = 'utf-8'):
        super().__init__()
        self.filename = filename
        self.encoding = encoding

    def emit(self, record: logging.LogRecord) -> None:
        """将日志记录追加写入文件。"""
        msg = self.format(record)
        content = msg + '\n'
        with _thread_lock:
            for _ in range(100):
                try:
                    fd = os.open(_LOCK_FILE, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                    os.close(fd)
                    try:
                        with open(self.filename, 'a', encoding=self.encoding) as f:
                            f.write(content)
                            f.flush()
                    finally:
                        os.remove(_LOCK_FILE)
                    return
                except FileExistsError:
                    time.sleep(0.005)
            # 降级写入
            with open(self.filename, 'a', encoding=self.encoding) as f:
                f.write(content)
                f.flush()



# 配置logging

_logger = logging.getLogger('tcp_reverse')
_logger.setLevel(logging.DEBUG)

if not _logger.handlers:
    _handler = SafeFileHandler(_LOG_FILE, encoding='utf-8')
    _handler.setFormatter(logging.Formatter('%(message)s'))
    _logger.addHandler(_handler)


def _write_log(direction: str, msg: str) -> None:
    """
    写入一条日志记录。

    Args:
        direction: 日志方向标识，如 SEND / RECV / INFO
        msg:       日志正文（不含方向前缀）
    """
    now = datetime.now()
    timestamp = now.strftime('%Y-%m-%d %H:%M:%S') + f'.{now.microsecond // 1000:03d}'
    log_entry = f'{timestamp}\n{direction} {msg}'
    _logger.info(log_entry)


def log_send(msg: str) -> None:
    """
    记录发送事件。

    Args:
        msg: 发送内容描述，例如 "Type=1 N=25"
    """
    _write_log('SEND', msg)


def log_recv(msg: str) -> None:
    """
    记录接收事件。

    Args:
        msg: 接收内容描述，例如 "Type=2"
    """
    _write_log('RECV', msg)


def log_info(msg: str) -> None:
    """
    记录一般信息事件。

    Args:
        msg: 信息描述，例如 "客户端连接 127.0.0.1:54321"
    """
    _write_log('INFO', msg)
