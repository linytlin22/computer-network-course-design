"""
服务端
功能：
  1. 接收三次握手请求并响应（含StudentID 验证）
  2. SYN_ACK带Status字段，验证失败返回Status=0
  3. 模拟随机丢包（LOSS_RATE可配置）
  4. 只为按序到达的包发送累积ACK
  5. ACK_DATA 携带服务端时间 (Hour:Min:Sec)

启动：python udpserver.py <port>

"""

import socket  #UDP网络通信
import random  #随机丢包
import sys  #命令行

import config  #配置文件
import protocol  #协议
from logger import get_logger

# 全局日志实例
logger = get_logger()


#按照草稿写的状态机的逻辑来写代码

class UDPServer:
    """UDP服务端类，实现GBN接收逻辑"""

    def __init__(self, port: int):
        """
        初始化UDP服务端
        传参:port: 监听端口号
        """
        self.port = port
        self.socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.socket.bind(('0.0.0.0', self.port))
        self.socket.settimeout(None)  # 阻塞模式

        # 连接状态
        self.client_addr = None       # 客户端地址 (ip, port)
        self.connected = False        # 是否已建立连接
        self.expected_seq = 0         # 期望的下一个字节偏移（GBN接收窗口）
        self.received_data = bytearray()  # 已接收的按序数据

        # 丢包统计
        self.drop_count = 0
        self.total_recv = 0

        logger.info(f"UDP 服务端启动在 0.0.0.0:{self.port}")
        logger.info(f"丢包率: {config.LOSS_RATE * 100:.0f}%")

    def run(self):
        """服务端主循环"""
        try:
            while True:     #无限循环接收数据
                try:
                    raw_data, addr = self.socket.recvfrom(config.RECV_BUFFER_SIZE)
                except socket.timeout:   #超时继续循环
                    continue
                except OSError:
                    break

                if not raw_data:
                    continue
                    #收到数据后调用 处理数据
                self._handle_packet(raw_data, addr)
        #按ctrl+c 关闭
        except KeyboardInterrupt:
            logger.warn("服务端收到中断信号，正在关闭...")
        finally:
            self._cleanup()

    def _handle_packet(self, raw_data: bytes, addr: tuple):
        """
        处理收到的数据包
        传参:raw_data: 原始字节数据
            addr: 发送方地址
        """
        #调用protocol.parse_packet_type()读第一个字节判断报文类型，无法识别则记录警告并返回。
        msg_type = protocol.parse_packet_type(raw_data)
        if msg_type is None:
            logger.warn(f"收到无法解析的报文，来自 {addr}")
            return

        # ---- 处理三次握手 SYN ----
        if msg_type == config.MSG_TYPE_SYN:
            self._handle_syn(raw_data, addr)

        # ---- 处理三次握手 ACK_CONN ----
        elif msg_type == config.MSG_TYPE_ACK_CONN:
            self._handle_ack_conn(raw_data, addr)

        # ---- 处理数据报文 ----
        elif msg_type == config.MSG_TYPE_DATA:
            self._handle_data(raw_data, addr)

        # ---- 其他报文类型 ----
        else:
            logger.warn(f"收到意外的报文类型: {msg_type}，来自 {addr}")

    # ==================== 三次握手处理 ====================

    def _handle_syn(self, raw_data: bytes, addr: tuple):
        """
        处理客户端SYN请求
        传参:
            raw_data: SYN 原始字节
            addr: 客户端地址
        """
        student_id, client_seq = protocol.parse_syn_packet(raw_data)
        # 验证 StudentID
        is_valid, last4 = config.verify_student_id(student_id)

        logger.conn(f"收到 SYN 请求: StudentID={student_id}, "
                     f"还原学号后四位={last4}, 有效={is_valid}")

        if not is_valid:
            # StudentID 验证失败，发送 Status=0 的 SYN_ACK
            logger.warn(f"StudentID 验证失败！连接拒绝。")
            syn_ack = protocol.build_syn_ack_packet(
                status=config.STATUS_INVALID_ID,
                seq=0,
                ack=0
            )
            self.socket.sendto(syn_ack, addr)
            logger.send(f"SYN_ACK (Status=INVALID_ID), Seq=0, Ack=0")
            return

        # StudentID 验证通过
        self.client_addr = addr
        server_seq = random.randint(1000, 9999)  # Server 初始序列号
        ack = client_seq + 1

        syn_ack = protocol.build_syn_ack_packet(
            status=config.STATUS_OK,
            seq=server_seq,
            ack=ack
        )
        self.socket.sendto(syn_ack, addr)
        logger.conn(f"发送 SYN_ACK: Status=OK, Seq={server_seq}, Ack={ack}")

        # 存储 server_seq 以便后续验证 ACK_CONN
        self._server_seq = server_seq

    def _handle_ack_conn(self, raw_data: bytes, addr: tuple):
        """
        处理客户端 ACK_CONN（三次握手第三阶段）
        传参:
            raw_data: ACK_CONN 原始字节
            addr: 客户端地址
        """
        seq, ack = protocol.parse_ack_conn_packet(raw_data)
        logger.conn(f"收到 ACK_CONN: Seq={seq}, Ack={ack}")

        # 验证 ACK_CONN
        expected_seq = getattr(self, '_server_seq', 0) + 1
        if seq == expected_seq:
            self.connected = True
            self.client_addr = addr
            logger.conn("连接建立成功 (三次握手完成)")
        else:
            logger.warn(f"ACK_CONN Seq 不匹配: 期望 {expected_seq}, 实际 {seq}")

    # ==================== 数据处理 ====================

    def _handle_data(self, raw_data: bytes, addr: tuple):
        """
        处理数据报文（GBN 接收端逻辑）
        传参:
            raw_data: DATA 原始字节
            addr: 发送方地址
        """
        # 如果还没建立连接，记录客户端地址
        if not self.connected:
            if self.client_addr is None:
                self.client_addr = addr
            self.connected = True
            logger.conn("连接建立 (服务端)")

        self.total_recv += 1

        seq, payload = protocol.parse_data_packet(raw_data)
        length = len(payload)

        # ---- 模拟随机丢包 ----
        if random.random() < config.LOSS_RATE:
            self.drop_count += 1
            logger.drop(f"Packet (seq={seq}, len={length}) 故意丢弃")
            return  # 直接丢弃，不回复ACK

        # ---- GBN接收逻辑：只接受按序到达的包 ----
        if seq == self.expected_seq:
            # 按序到达，接收数据
            self.received_data.extend(payload)
            self.expected_seq += length
            logger.recv(f"Packet (seq={seq}, len={length}) 按序接收, "
                        f"累计已收={self.expected_seq} 字节")

        elif seq < self.expected_seq:
            # 重复包（可能是重传的），忽略数据但仍发送 ACK
            logger.recv(f"重复包 (seq={seq}), 当前期望={self.expected_seq}")

        else:
            # 乱序到达，GBN 丢弃
            logger.recv(f"乱序包 (seq={seq}), 期望={self.expected_seq}, GBN丢弃")

        # ---- 发送累积ACK ----
        hour, minute, second = protocol.get_current_time()
        ack_pkt = protocol.build_ack_data_packet(
            ack_num=self.expected_seq,
            hour=hour,
            minute=minute,
            second=second
        )
        self.socket.sendto(ack_pkt, addr)
        logger.send(f"ACK {self.expected_seq} (服务端时间 {hour:02d}:{minute:02d}:{second:02d})")

    def _cleanup(self):
        """清理资源"""
        logger.section("服务端关闭")
        logger.info(f"总共接收数据字节: {len(self.received_data)}")
        logger.info(f"总收到包数: {self.total_recv}")
        logger.info(f"模拟丢包数: {self.drop_count}")
        if self.total_recv > 0:
            logger.info(f"实际丢包率: {self.drop_count / self.total_recv * 100:.1f}%")
        self.socket.close()
        logger.close()
        print("\n服务端已关闭。")


def main():
    """服务端入口"""
    if len(sys.argv) < 2:
        print("启动: python udpserver.py <port>")
        print("示例: python udpserver.py 12345")
        sys.exit(1)

    try:
        port = int(sys.argv[1])
    except ValueError:
        print(f"错误: 端口号必须是整数，收到: {sys.argv[1]}")
        sys.exit(1)

    server = UDPServer(port)
    server.run()


if __name__ == "__main__":
    main()
