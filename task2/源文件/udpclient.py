"""
客户端
功能：
  1. 命令行指定server IP和Port
  2. 发起三次握手建立连接（含 StudentID 验证）
  3. 生成30个随机大小的数据包（40~80字节）
  4. 实现 GBN 滑动窗口协议（窗口400字节）
  5. 超时重传（动态RTT估计）
  6. 统计传输性能指标（使用pandas）

启动：python udpclient.py <server_ip> <server_port>
示例：python udpclient.py 127.0.0.1 12345
"""

import socket
import threading
import time
import random
import sys
import os
from typing import List, Tuple, Optional

import pandas as pd

import config
import protocol
from logger import get_logger

# 全局日志实例
logger = get_logger()


class GBNSender:
    """
    GBN发送端核心逻辑
    维护发送窗口、超时计时器、RTT统计等
    """

    def __init__(self):
        """初始化GBN发送窗口状态"""
        self.base = 0                # 窗口基序号（最早未确认的字节偏移）
        self.next_seq = 0            # 下一个可发送的字节偏移
        self.window_size = config.WINDOW_SIZE_BYTES  # 窗口大小（字节）

        # 已发送但未确认的包信息 {seq: {"send_time": float, "length": int, "data": bytes}}
        self.unacked: dict = {}

        # 超时与RTT
        self.estimated_rtt = config.INITIAL_TIMEOUT_MS    #estimated_rtt：估计的 RTT（平滑值）
        self.dev_rtt = 0.0    #RTT偏差
        self.timeout_interval = config.INITIAL_TIMEOUT_MS   #当前超时时间（动态调整）

        # RTT 样本记录 (用于最终统计)
        self.rtt_samples: List[float] = []   # 每个被确认包的RTT（秒），记录所有 RTT 样本，最后用 pandas 统计。

        # 性能统计
        self.total_original_packets = 0   # 原始数据包数
        self.total_sent_packets = 0       # 实际发送包数（含重传）
        self.total_retransmissions = 0    # 重传次数
        self.total_drops = 0              # 丢包次数（超时次数）

        # 线程同步
        self.lock = threading.Lock()
        self.ack_event = threading.Event()

        # 连接状态
        self.connected = False

#GBN 核心条件。窗口已用大小 = next_seq - base，如果小于 400 字节，可以发新包。
    def can_send(self) -> bool:
        """检查窗口是否还有空间发送新包"""
        with self.lock:
            return (self.next_seq - self.base) < self.window_size

    def has_unacked(self) -> bool:
        """检查是否有未确认的包"""
        with self.lock:
            return len(self.unacked) > 0

#用于超时检测——最早未确认包等待时间超过timeout则触发重传。
    def get_oldest_unacked_time(self) -> Optional[float]:
        """获取最早未确认包的发送时间"""
        with self.lock:
            if not self.unacked:
                return None
            min_seq = min(self.unacked.keys())
            return self.unacked[min_seq]["send_time"]

    def add_sent(self, seq: int, length: int, data: bytes, send_time: float):
        """记录一个已发送的包"""
        with self.lock:
            self.unacked[seq] = {
                "send_time": send_time,
                "length": length,
                "data": data
            }
            self.next_seq = max(self.next_seq, seq + length)

    def update_send_time(self, seq: int, send_time: float):
        """更新某个包的发送时间（重传时使用）"""
        with self.lock:
            if seq in self.unacked:
                self.unacked[seq]["send_time"] = send_time

    def process_ack(self, ack_num: int, now: float) -> List[Tuple[int, int, int, float]]:
        """
        处理累积ACK，滑动窗口
        返回被确认的包列表 [(seq, start_byte, end_byte, rtt_seconds), ...]
        传参:
            ack_num:累积确认号
            now: 当前时间
        """
        with self.lock:
            acked_packets = []
            to_remove = []

            for seq in sorted(self.unacked.keys()):
                info = self.unacked[seq]
                length = info["length"]
                # 累积ACK：seq + length <= ack_num 表示该包已完全被确认
                if seq + length <= ack_num:
                    rtt = now - info["send_time"]
                    if rtt > 0:
                        acked_packets.append((seq, seq, seq + length - 1, rtt))
                    to_remove.append(seq)

            for seq in to_remove:
                del self.unacked[seq]

            # 滑动窗口基序号
            if ack_num > self.base:
                self.base = ack_num

            return acked_packets

    def update_rtt(self, sample_rtt: float):
        """
        根据 SampleRTT 动态更新超时时间
        公式：
          EstimatedRTT = 0.875 * EstimatedRTT + 0.125 * SampleRTT
          DevRTT = 0.75 * DevRTT + 0.25 * |SampleRTT - EstimatedRTT|
          Timeout = EstimatedRTT + 4 * DevRTT
        """
        with self.lock:
            self.rtt_samples.append(sample_rtt)
            self.estimated_rtt = (1 - config.ALPHA) * self.estimated_rtt + config.ALPHA * sample_rtt
            self.dev_rtt = (1 - config.BETA) * self.dev_rtt + config.BETA * abs(sample_rtt - self.estimated_rtt)
            self.timeout_interval = self.estimated_rtt + 4 * self.dev_rtt
            # 设置最小超时 100ms，最大 2000ms
            if self.timeout_interval < 0.1:
                self.timeout_interval = 0.1
            if self.timeout_interval > 2.0:
                self.timeout_interval = 2.0

    def get_retransmit_packets(self) -> List[Tuple[int, bytes, int]]:
        """
        获取所有需要重传的包（从 base 开始所有未确认的包）
        Returns: [(seq, data, length), ...]
        """
        with self.lock:
            result = []
            for seq in sorted(self.unacked.keys()):
                info = self.unacked[seq]
                result.append((seq, info["data"], info["length"]))
            return result

    def get_window_state(self) -> Tuple[int, int, int]:
        """获取当前窗口状态 (base, next_seq, unacked_count)"""
        with self.lock:
            return self.base, self.next_seq, len(self.unacked)

#使用pandas计算RTT的最大值、最小值、平均值、标准差。
    def get_stats(self) -> dict:
        """
        获取传输统计（使用 pandas 进行 RTT 统计分析）
        返回值:
            包含所有统计指标的字典
        """
        with self.lock:
            rtts = self.rtt_samples
            if rtts:
                rtt_series = pd.Series([r * 1000 for r in rtts])  # 转换为毫秒
                return {
                    "total_original": self.total_original_packets,
                    "total_sent": self.total_sent_packets,
                    "total_retrans": self.total_retransmissions,
                    "total_drops": self.total_drops,
                    "max_rtt_ms": rtt_series.max(),
                    "min_rtt_ms": rtt_series.min(),
                    "avg_rtt_ms": rtt_series.mean(),
                    "rtt_std_ms": rtt_series.std(),
                }
            else:
                return {
                    "total_original": self.total_original_packets,
                    "total_sent": self.total_sent_packets,
                    "total_retrans": self.total_retransmissions,
                    "total_drops": self.total_drops,
                    "max_rtt_ms": 0.0,
                    "min_rtt_ms": 0.0,
                    "avg_rtt_ms": 0.0,
                    "rtt_std_ms": 0.0,
                }


class UDPClient:
    """UDP客户端类，管理连接和传输过程"""

    def __init__(self, server_ip: str, server_port: int, data_file: str = "sample_data.txt"):
        """
        初始化客户端
        传参:
            server_ip: 服务器IP地址
            server_port: 服务器端口号
            data_file: 要发送的数据文件名
        """
        self.server_ip = server_ip
        self.server_port = server_port
        self.server_addr = (server_ip, server_port)
        self.data_file = data_file

        self.socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        # 绑定到随机可用端口
        self.socket.bind(('0.0.0.0', 0))
        self.socket.settimeout(0.05)  # 50ms超时用于非阻塞接收

        client_port = self.socket.getsockname()[1]
        logger.info(f"UDP客户端启动在端口 {client_port}")
        logger.info(f"目标服务器: {server_ip}:{server_port}")

        self.gbn = GBNSender()

        # 数据包列表: [(seq, data), ...]
        self.packets: List[Tuple[int, bytes]] = []
        # seq → 包编号 (1-based) 的映射
        self.seq_to_pkt_num: dict = {}
        # 每个包的首次发送时间 {seq: timestamp}
        self.packet_first_send: dict = {}

        # 控制标志
        self.running = True
        self.all_acked = False

    def run(self):
        """客户端主流程"""
        # 第一步：三次握手
        if not self._handshake():
            logger.warn("三次握手失败，程序退出")
            self._cleanup()
            return

        # 第二步：准备30个数据包
        self._prepare_data()

        # 第三步：启动接收线程
        recv_thread = threading.Thread(target=self._recv_loop, daemon=True)
        recv_thread.start()

        # 第四步：发送线程（在主线程中运行）
        self._send_loop()

        # 第五步：等待接收线程结束
        recv_thread.join(timeout=5.0)

        # 第六步：输出统计
        self._print_summary()
        self._cleanup()

    # ==================== 三次握手 ====================

    def _handshake(self) -> bool:
        """
        UDP三次握手建立连接
        Client -> SYN -> Server
        Client <- SYN_ACK <- Server
        Client -> ACK_CONN -> Server

        返回值:
            是否成功建立连接
        """
        logger.section("三次握手开始")
        # 计算 StudentID
        student_id = config.calculate_student_id(config.STUDENT_ID_LAST4)
        logger.info(f"学号后四位: {config.STUDENT_ID_LAST4}, "
                     f"计算后 StudentID: {student_id} (XOR 0x{config.STUDENT_ID_XOR:04X})")

        client_seq = random.randint(1000, 9999)  # 客户端随机初始序列号

        # ---- 第一阶段：发送SYN ----
        syn_pkt = protocol.build_syn_packet(student_id=student_id, seq=client_seq)
        self.socket.sendto(syn_pkt, self.server_addr)
        logger.send(f"SYN, StudentID={student_id}, Seq={client_seq}")

        # ---- 第二阶段：等待SYN_ACK ----
        syn_ack_received = False
        server_seq = 0
        server_ack = 0
        retry_count = 0
        max_retries = config.MAX_HANDSHAKE_RETRIES

        while not syn_ack_received and retry_count < max_retries:
            try:
                raw_data, addr = self.socket.recvfrom(config.RECV_BUFFER_SIZE)
                msg_type = protocol.parse_packet_type(raw_data)

                if msg_type == config.MSG_TYPE_SYN_ACK:
                    status, server_seq, server_ack = protocol.parse_syn_ack_packet(raw_data)
                    syn_ack_received = True
                    logger.recv(f"SYN_ACK: Status={status}, Seq={server_seq}, Ack={server_ack}")

                    # 检查Status
                    if status == config.STATUS_INVALID_ID:
                        print("\n" + "=" * 50)
                        print("  StudentID验证失败")
                        print("=" * 50)
                        logger.warn("StudentID验证失败，连接被拒绝")
                        return False

                    break

            except socket.timeout:
                retry_count += 1
                # 重传 SYN
                self.socket.sendto(syn_pkt, self.server_addr)
                logger.retransmit(f"SYN (重试 {retry_count}/{max_retries})")

        if not syn_ack_received:
            logger.warn("无法收到 SYN_ACK，握手超时")
            return False

        # ---- 第三阶段：发送ACK_CONN ----
        # Client Seq = client_seq + 1, Ack = server_seq + 1
        conn_seq = client_seq + 1
        conn_ack = server_seq + 1
        ack_conn_pkt = protocol.build_ack_conn_packet(seq=conn_seq, ack=conn_ack)
        self.socket.sendto(ack_conn_pkt, self.server_addr)
        logger.send(f"ACK_CONN, Seq={conn_seq}, Ack={conn_ack}")

        self.gbn.connected = True
        logger.conn("连接建立成功 (三次握手完成)")
        logger.section("三次握手完成，开始传输数据")
        return True

    # ==================== 数据准备 ====================

    def _prepare_data(self):
        """准备30个随机大小的数据包"""
        total_packets = config.TOTAL_PACKETS

        # 读取数据文件
        if not os.path.exists(self.data_file):
            logger.warn(f"数据文件 {self.data_file} 不存在，使用默认数据")
            file_data = b"The quick brown fox jumps over the lazy dog. " * 100
        else:
            with open(self.data_file, 'rb') as f:
                file_data = f.read()

        logger.info(f"读取数据文件: {self.data_file}, 大小: {len(file_data)} 字节")

        # 确保有足够的数据（30个包 × 平均60字节 ≈ 1800字节）
        # 如果数据不够，循环重复
        total_needed = total_packets * config.MAX_PACKET_SIZE
        while len(file_data) < total_needed:
            file_data = file_data + file_data
        file_data = file_data[:total_needed]

        # 切分为30个随机大小的包（40~80字节）
        offset = 0
        for i in range(total_packets):
            if i == total_packets - 1:
                # 最后一个包：使用剩余数据，确保在40~80之间
                pkt_size = random.randint(config.MIN_PACKET_SIZE, config.MAX_PACKET_SIZE)
                pkt_size = min(pkt_size, len(file_data) - offset)
            else:
                # 随机包大小
                max_possible = min(config.MAX_PACKET_SIZE, len(file_data) - offset -
                                   (total_packets - i - 1) * config.MIN_PACKET_SIZE)
                min_possible = max(config.MIN_PACKET_SIZE,
                                   len(file_data) - offset - (total_packets - i - 1) * config.MAX_PACKET_SIZE)
                pkt_size = random.randint(min_possible, max_possible)

            chunk = file_data[offset:offset + pkt_size]
            self.packets.append((offset, chunk))
            self.packet_first_send[offset] = None
            # 建立 seq(字节偏移量) → 包编号(1-based) 的映射
            self.seq_to_pkt_num[offset] = i + 1

            offset += pkt_size

        self.gbn.total_original_packets = len(self.packets)
        logger.info(f"数据切分完成: 共 {len(self.packets)} 个数据包")
        logger.info(f"总数据量: {offset} 字节, 大小范围 "
                     f"{config.MIN_PACKET_SIZE}~{config.MAX_PACKET_SIZE} 字节")

        # 打印每个包的字节范围
        for seq, data in self.packets:
            end_byte = seq + len(data) - 1
            logger.info(f"  Packet (seq={seq:4d}), Bytes {seq:4d}~{end_byte:4d}, "
                         f"Length={len(data):2d}")

    # ==================== 发送循环 ====================

    def _send_loop(self):
        """
        GBN发送主循环（在主线程中运行）
        """
        logger.section("GBN 数据发送开始")
        logger.info(f"窗口大小: {config.WINDOW_SIZE_BYTES} 字节")
        logger.info(f"初始超时: {config.INITIAL_TIMEOUT_MS * 1000:.0f}ms")
        logger.info(f"总数据包数: {len(self.packets)}")

        packet_idx = 0  # 指向下一个待加入窗口的原始包索引
        last_timeout_check = time.time()

        while self.running:
            # ---- 发送窗口内的新包 ----
            while packet_idx < len(self.packets) and self.gbn.can_send():
                seq, data = self.packets[packet_idx]
                self._send_packet(seq, data)
                packet_idx += 1

            # ---- 超时检测与重传 ----
            now = time.time()
            if now - last_timeout_check >= 0.01:  # 每 10ms 检查一次
                last_timeout_check = now
                oldest_time = self.gbn.get_oldest_unacked_time()
                if oldest_time is not None:
                    elapsed = now - oldest_time
                    if elapsed > self.gbn.timeout_interval:
                        self._handle_timeout()

            # ---- 检查传输是否完成 ----
            if packet_idx >= len(self.packets) and not self.gbn.has_unacked():
                logger.info("所有数据包已发送并确认，等待收尾...")
                time.sleep(0.5)
                if not self.gbn.has_unacked():
                    break

            # 短暂休眠避免忙等
            time.sleep(0.001)

        self.running = False
        logger.section("GBN数据发送完成")

    def _send_packet(self, seq: int, data: bytes):
        """
        发送一个数据报文
        传参:
            seq: 序列号（字节偏移量）
            data: 数据内容
        """
        now = time.time()
        data_pkt = protocol.build_data_packet(seq=seq, data=data)
        self.socket.sendto(data_pkt, self.server_addr)
        self.gbn.add_sent(seq, len(data), data, now)
        self.gbn.total_sent_packets += 1
        # 记录首次发送时间
        if self.packet_first_send.get(seq) is None:
            self.packet_first_send[seq] = now

        pkt_num = self.seq_to_pkt_num.get(seq, seq)
        end_byte = seq + len(data) - 1
        # 打印：第n个（第x~y字节）client端已经发送
        # n是数据包编号（第几个包）
        msg = f"第{pkt_num}个（第{seq}~{end_byte}字节）client端已经发送"
        print(msg)
        logger.send(msg)

#超时后重传所有未确认的包（Go-Back-N）。
    def _handle_timeout(self):
        """处理超时事件：GBN重传"""
        retrans_packets = self.gbn.get_retransmit_packets()
        if not retrans_packets:
            return

        self.gbn.total_drops += 1
        logger.timeout(f"超时触发！当前超时间隔={self.gbn.timeout_interval * 1000:.1f}ms")
        logger.retransmit(f"Go-Back-N 重传 {len(retrans_packets)} 个包")

        now = time.time()
        for seq, data, length in retrans_packets:
            data_pkt = protocol.build_data_packet(seq=seq, data=data)
            self.socket.sendto(data_pkt, self.server_addr)
            self.gbn.total_sent_packets += 1
            self.gbn.total_retransmissions += 1
            self.gbn.update_send_time(seq, now)  # 更新发送时间（重置计时器）

            pkt_num = self.seq_to_pkt_num.get(seq, seq)
            end_byte = seq + length - 1
            msg = f"重传第{pkt_num}个（第{seq}~{end_byte}字节）数据包"
            print(msg)
            logger.retransmit(msg)
            time.sleep(0.002)  # 2ms 间隔

    # ==================== 接收线程 ====================

    def _recv_loop(self):
        """接收ACK线程"""
        logger.info("接收ACK线程启动")

        while self.running or self.gbn.has_unacked():
            try:
                raw_data, addr = self.socket.recvfrom(config.RECV_BUFFER_SIZE)
                msg_type = protocol.parse_packet_type(raw_data)

                if msg_type == config.MSG_TYPE_ACK_DATA:
                    self._process_ack(raw_data)
                elif msg_type == config.MSG_TYPE_SYN_ACK:
                    # 可能是迟到的 SYN_ACK，忽略
                    pass

            except socket.timeout:
                continue
            except OSError:
                break

        logger.info("接收ACK线程退出")

    def _process_ack(self, raw_data: bytes):
        """
        处理收到的数据ACK_DATA报文
        传参:
            raw_data: ACK_DATA 原始字节
        """
        ack_num, hour, minute, second = protocol.parse_ack_data_packet(raw_data)

        now = time.time()

        # 处理累计ACK，获取被确认的包列表
        acked_packets = self.gbn.process_ack(ack_num, now)

        # 打印每个被确认的包
        for seq, start_byte, end_byte, rtt in acked_packets:
            rtt_ms = rtt * 1000
            # 更新RTT估计
            self.gbn.update_rtt(rtt)
            pkt_num = self.seq_to_pkt_num.get(seq, seq)
            msg = (f"第{pkt_num}个（第{start_byte}~{end_byte}字节）"
                   f"Server端已收到，RTT是{rtt_ms:.2f} ms")
            print(msg)
            logger.recv(f"ACK (ack_num={ack_num}) {msg} "
                        f"[服务端时间 {hour:02d}:{minute:02d}:{second:02d}]")

        if acked_packets:
            base, next_seq, unacked = self.gbn.get_window_state()
            logger.info(f"窗口状态: base={base}, next_seq={next_seq}, "
                         f"未确认包数={unacked}, "
                         f"EstRTT={self.gbn.estimated_rtt * 1000:.1f}ms, "
                         f"Timeout={self.gbn.timeout_interval * 1000:.1f}ms")

    # ==================== 统计与输出 ====================

    def _print_summary(self):
        """输出传输统计摘要"""
        stats = self.gbn.get_stats()

        # 丢包率 = (实际发送数 - 原始包数) / 实际发送数 × 100%
        if stats['total_sent'] > 0:
            loss_rate = (stats['total_sent'] - stats['total_original']) / stats['total_sent'] * 100
        else:
            loss_rate = 0.0

        print("\n" + "=" * 50)
        print("            【汇总】")
        print("=" * 50)
        print(f"  丢包率：{loss_rate:.2f}%")
        print(f"  最大RTT: {stats['max_rtt_ms']:.2f} ms")
        print(f"  最小RTT: {stats['min_rtt_ms']:.2f} ms")
        print(f"  平均RTT: {stats['avg_rtt_ms']:.2f} ms")
        print(f"  RTT标准差: {stats['rtt_std_ms']:.2f} ms")
        print("=" * 50)

        # 同时记录到日志
        logger.section("【汇总】")
        logger.log(f"  丢包率：{loss_rate:.2f}%")
        logger.log(f"  原始数据包数: {stats['total_original']}")
        logger.log(f"  实际发送包数: {stats['total_sent']}")
        logger.log(f"  重传次数: {stats['total_retrans']}")
        logger.log(f"  超时次数: {stats['total_drops']}")
        logger.log(f"  最大RTT: {stats['max_rtt_ms']:.2f} ms")
        logger.log(f"  最小RTT: {stats['min_rtt_ms']:.2f} ms")
        logger.log(f"  平均RTT: {stats['avg_rtt_ms']:.2f} ms")
        logger.log(f"  RTT标准差: {stats['rtt_std_ms']:.2f} ms")
        logger.log(f"  最终EstRTT: {self.gbn.estimated_rtt * 1000:.2f} ms")
        logger.log(f"  最终Timeout: {self.gbn.timeout_interval * 1000:.2f} ms")

    def _cleanup(self):
        """清理资源"""
        self.running = False
        self.socket.close()
        logger.info("客户端关闭")
        logger.close()


def main():
    """客户端入口"""
    # 解析命令行参数
    if len(sys.argv) < 3:
        print("启动: python udpclient.py <server_ip> <server_port>")
        print("示例: python udpclient.py 127.0.0.1 12345")
        sys.exit(1)

    server_ip = sys.argv[1]
    try:
        server_port = int(sys.argv[2])
    except ValueError:
        print(f"错误: 端口号必须是整数，收到: {sys.argv[2]}")
        sys.exit(1)

    print("=" * 50)
    print("  UDP GBN 可靠传输系统 - 客户端")
    print("=" * 50)
    print(f"  服务器地址: {server_ip}:{server_port}")
    print(f"  学号后四位: {config.STUDENT_ID_LAST4}")
    print(f"  发送窗口: {config.WINDOW_SIZE_BYTES} 字节")
    print(f"  数据包数: {config.TOTAL_PACKETS} 个")
    print(f"  初始超时: {config.INITIAL_TIMEOUT_MS * 1000:.0f}ms")
    print("=" * 50)
    print()

    client = UDPClient(server_ip=server_ip, server_port=server_port, data_file="sample_data.txt")
    client.run()


if __name__ == "__main__":
    main()
