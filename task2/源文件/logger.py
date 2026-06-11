"""
日志模块
提供带时间戳的日志记录功能，同时输出到控制台和run_log.txt文件
"""

import datetime    #获取当前时间，用于生成时间戳
import os
import threading   #线程锁 保证多线程安全写入


class Logger:
    """
    线程安全的日志记录器
    时间格式精确到毫秒：[2026-06-03 15:23:18.123]   方便和wireshark对照时间戳
    """

    def __init__(self, log_file: str = "run_log.txt"):
        """
        初始化日志记录器
        传参:log_file: 日志文件名
        """
        self.log_file = log_file
        self.lock = threading.Lock()  # 线程安全锁

        # 清空已有日志文件，写入文件头，每次运行程序日志文件全部清空重写，避免混乱
        with open(self.log_file, 'w', encoding='utf-8') as f:
            f.write("=" * 60 + "\n")
            f.write(f"UDP GBN 可靠传输系统 - 运行日志\n")
            f.write(f"启动时间: {self._now_str()}\n")
            f.write("=" * 60 + "\n\n")

    def _now_str(self) -> str:
        """获取当前时间字符串，精确到毫秒"""
        now = datetime.datetime.now()
        return now.strftime("%Y-%m-%d %H:%M:%S") + f".{now.microsecond // 1000:03d}"

    def log(self, message: str):
        """
        记录一条日志（线程安全）
        传参:message: 日志内容
        """
        timestamp = self._now_str()
        formatted = f"[{timestamp}] {message}"

        with self.lock:
            # 输出到控制台
            print(formatted)
            # 追加到日志文件
            with open(self.log_file, 'a', encoding='utf-8') as f:
                f.write(formatted + "\n")

    def info(self, message: str):
        """记录一条信息日志"""
        self.log(f"INFO     {message}")

    def send(self, message: str):
        """记录发送事件"""
        self.log(f"SEND     {message}")

    def recv(self, message: str):
        """记录接收事件"""
        self.log(f"RECV     {message}")

    def timeout(self, message: str):
        """记录超时事件"""
        self.log(f"TIMEOUT  {message}")

    def retransmit(self, message: str):
        """记录重传事件"""
        self.log(f"RETRANSMIT {message}")

    def drop(self, message: str):
        """记录丢包事件"""
        self.log(f"DROP     {message}")

    def conn(self, message: str):
        """记录连接事件"""
        self.log(f"CONN     {message}")

    def warn(self, message: str):
        """记录警告事件"""
        self.log(f"WARNING  {message}")

    def section(self, title: str):
        """记录一个分节标题"""
        self.log("=" * 40)
        self.log(f"  {title}")
        self.log("=" * 40)

    def close(self):
        """关闭日志，写入结束标记"""
        with self.lock:
            end_msg = f"\n{'=' * 60}\n日志结束: {self._now_str()}\n{'=' * 60}\n"
            with open(self.log_file, 'a', encoding='utf-8') as f:
                f.write(end_msg)


# 全局日志实例（按需创建）
_global_logger: Logger = None


def get_logger(log_file: str = "run_log.txt") -> Logger:
    """获取全局日志实例（单例模式）"""
    global _global_logger
    if _global_logger is None:
        _global_logger = Logger(log_file)
    return _global_logger
