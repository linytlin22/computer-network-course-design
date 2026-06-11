"""
协议模块
定义所有报文类型的封包/解包操作，使用struct进行二进制序列化
所有多字节整数使用网络字节序（大端序）!
写法和task1一致，都是变量-封装/解封 一对操作

报文格式:
自定义的报文
  1. SYN (Type=1):     7B  - Type(1B) + StudentID(2B) + Seq(4B)
  2. SYN_ACK (Type=2): 10B - Type(1B) + Status(1B) + Seq(4B) + Ack(4B)
  3. ACK_CONN (Type=3): 9B - Type(1B) + Seq(4B) + Ack(4B)
  4. DATA (Type=4):     7B头 + 变长数据 - Type(1B) + Seq(4B) + Length(2B) + Data
  5. ACK_DATA (Type=5): 8B - Type(1B) + AckNum(4B) + Hour(1B) + Min(1B) + Sec(1B)
"""

import struct
import datetime    #获取当前时间，为了用于ACK_DATA报文的时间字段（因为若是链接成功需要打印服务器端时间）
from typing import Optional, Tuple

import config


# ============================================================
# SYN 报文（Type=1）
# ============================================================

def build_syn_packet(student_id: int, seq: int) -> bytes:
    """
    构造 SYN 报文 (7 Bytes)
    +--------+-----------+-----------+
    | Type=1 | StudentID |    Seq    |
    | 1 byte |  2 bytes  |  4 bytes  |
    +--------+-----------+-----------+
    """
    return struct.pack('!BHI', config.MSG_TYPE_SYN, student_id, seq)


def parse_syn_packet(data: bytes) -> Tuple[int, int]:
    """
    解析 SYN 报文
    Returns: (student_id, seq)
    """
    msg_type, student_id, seq = struct.unpack('!BHI', data[:config.SYN_HEADER_SIZE])
    return student_id, seq


# ============================================================
# SYN_ACK 报文（Type=2）
# ============================================================

def build_syn_ack_packet(status: int, seq: int, ack: int) -> bytes:
    """
    构造 SYN_ACK 报文 (10 Bytes)
    +--------+--------+-----------+-----------+
    | Type=2 | Status |    Seq    |    Ack    |
    | 1 byte | 1 byte |  4 bytes  |  4 bytes  |
    +--------+--------+-----------+-----------+

    Status: STATUS_OK=1, STATUS_INVALID_ID=0
    若 Status=0，则 Seq=0, Ack=0
    """
    return struct.pack('!BBII', config.MSG_TYPE_SYN_ACK, status, seq, ack)


def parse_syn_ack_packet(data: bytes) -> Tuple[int, int, int]:
    """
    解析 SYN_ACK 报文
    Returns: (status, seq, ack)
    """
    msg_type, status, seq, ack = struct.unpack('!BBII', data[:config.SYN_ACK_HEADER_SIZE])
    return status, seq, ack


# ============================================================
# ACK_CONN 报文（Type=3）
# ============================================================

def build_ack_conn_packet(seq: int, ack: int) -> bytes:
    """
    构造 ACK_CONN 报文 (9 Bytes) - 三次握手最后一步
    +--------+-----------+-----------+
    | Type=3 |    Seq    |    Ack    |
    | 1 byte |  4 bytes  |  4 bytes  |
    +--------+-----------+-----------+
    """
    return struct.pack('!BII', config.MSG_TYPE_ACK_CONN, seq, ack)


def parse_ack_conn_packet(data: bytes) -> Tuple[int, int]:
    """
    解析 ACK_CONN 报文
    Returns: (seq, ack)
    """
    msg_type, seq, ack = struct.unpack('!BII', data[:config.ACK_CONN_HEADER_SIZE])
    return seq, ack


# ============================================================
# DATA 报文（Type=4）
# ============================================================

def build_data_packet(seq: int, data: bytes) -> bytes:
    """
    构造 DATA 报文（7B头 + 变长数据体）
    +--------+-----------+-----------+----------+
    | Type=4 |    Seq    |  Length   |   Data   |
    | 1 byte |  4 bytes  |  2 bytes  |   变长    |
    +--------+-----------+-----------+----------+

    Seq: 字节偏移量
    Length: 数据体长度 (40~80B)
    """
    header = struct.pack('!BIH', config.MSG_TYPE_DATA, seq, len(data))
    return header + data


def parse_data_packet(data: bytes) -> Tuple[int, bytes]:
    """
    解析 DATA 报文
    Returns: (seq, data_bytes)
    """
    msg_type, seq, length = struct.unpack('!BIH', data[:config.DATA_HEADER_SIZE])
    payload = data[config.DATA_HEADER_SIZE:config.DATA_HEADER_SIZE + length]
    return seq, payload


# ============================================================
# ACK_DATA 报文（Type=5）
# ============================================================

def build_ack_data_packet(ack_num: int, hour: int, minute: int, second: int) -> bytes:
    """
    构造 ACK_DATA 报文 (8 Bytes) - 累积确认 + 服务端时间
    +--------+-----------+------+------+------+
    | Type=5 |  AckNum   | Hour | Min  | Sec  |
    | 1 byte |  4 bytes  |  1B  |  1B  |  1B  |
    +--------+-----------+------+------+------+

    AckNum: 累积确认号（期望的下一个字节偏移）
    Hour/Min/Sec: 服务端当前时间
    """
    return struct.pack('!BIBBB', config.MSG_TYPE_ACK_DATA, ack_num, hour, minute, second)


def parse_ack_data_packet(data: bytes) -> Tuple[int, int, int, int]:
    """
    解析 ACK_DATA 报文
    Returns: (ack_num, hour, minute, second)
    """
    msg_type, ack_num, hour, minute, second = struct.unpack(
        '!BIBBB', data[:config.ACK_DATA_HEADER_SIZE]
    )
    return ack_num, hour, minute, second


# ============================================================
# 辅助函数
# ============================================================

def get_current_time() -> Tuple[int, int, int]:
    """
    获取当前系统时间（服务端用来填 ACK_DATA）
    Returns: (hour, minute, second)
    """
    now = datetime.datetime.now()
    return now.hour, now.minute, now.second


# ============================================================
# 报文分发器：根据接收到的字节自动判断类型并解析
# ============================================================

def parse_packet_type(raw_data: bytes) -> Optional[int]:
    """
    根据第一个字节返回报文类型，收到报文先调用这个函数判断类型，再调用对应解析函数
    传参:raw_data: 接收到的原始字节数据
    返回值:报文类型 (1~5)，如果无法识别则返回 None
    """
    if len(raw_data) < 1:
        return None
    msg_type = raw_data[0]
    if 1 <= msg_type <= 5:
        return msg_type
    return None

# 与task1不同，这里没有写racv 因为UDP不存在半包/粘包问题，TCP是面向字节流的协议，所以需要精准获取要求的字节大小，而UDP不同，它面向报文，所以我写一个判断报文类型的函数，再调用对应解析函数。
