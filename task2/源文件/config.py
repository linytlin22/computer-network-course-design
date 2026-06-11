"""
配置文件：包含所有参数和常量定义
"""

from typing import Tuple     #导入Tuple类型用于函数返回值类型注解

# ==================== 协议常量 ====================
# 报文类型 (MsgType)
#5种自己定义的报文类型，每种报文在在protocol.py中封装的时候，第一个字节就是这些值
MSG_TYPE_SYN      = 1   # 连接请求
MSG_TYPE_SYN_ACK  = 2   # 连接响应
MSG_TYPE_ACK_CONN = 3   # 连接确认（三次握手第三阶段）
MSG_TYPE_DATA     = 4   # 数据报文
MSG_TYPE_ACK_DATA = 5   # 数据确认报文

# ==================== SYN_ACK Status常量 ====================
#这个是我设计的报文与TCP标准不同的地方，因为连接要验证学生IP是否正确，所以回复的报文里加了一个Status字段，表示验证结果
STATUS_OK         = 1   # StudentID验证通过
STATUS_INVALID_ID = 0   # StudentID验证失败

# ==================== 协议头大小（字节） ====================
# 每种报文头部要占多少字节，用于在protocol.py解析时，知道到底要读多少字节。先判断类型，然后再根据类型读对应长度的头部字节
SYN_HEADER_SIZE      = 7    # Type(1) + StudentID(2) + Seq(4)
SYN_ACK_HEADER_SIZE  = 10   # Type(1) + Status(1) + Seq(4) + Ack(4)
ACK_CONN_HEADER_SIZE = 9    # Type(1) + Seq(4) + Ack(4)
DATA_HEADER_SIZE     = 7    # Type(1) + Seq(4) + Length(2)
ACK_DATA_HEADER_SIZE = 8    # Type(1) + AckNum(4) + Hour(1) + Min(1) + Sec(1)

# ==================== StudentID 相关 ====================
#其实一开始是直接写的计算结果SUDENT_ID = 0x5A3C ^ 2621，但后来觉得这样不够清晰，所以写了一个函数来计算，并且在这里定义了学号后四位和XOR掩码的常量，方便修改和理解
STUDENT_ID_LAST4 = 2621       # 学号后四位  241002621张钰婷
STUDENT_ID_XOR   = 0x5A3C     # XOR 掩码

# ==================== GBN参数 ====================
WINDOW_SIZE_BYTES = 400        # 发送窗口大小（字节） 任务书要求固定400字节
MIN_PACKET_SIZE   = 40         # 每个数据包最小长度（字节）
MAX_PACKET_SIZE   = 80         # 每个数据包最大长度（字节）
TOTAL_PACKETS     = 30         # 总共要发送的数据包数量（可自行定义，但是就直接用任务书里写的30）

# ==================== 超时与重传 ====================
INITIAL_TIMEOUT_MS = 0.300     # 初始超时时间（秒），默认300ms
ALPHA = 0.125                  # RTT 平滑因子 (RFC 6298) 标准公式的系数
BETA  = 0.25                   # RTT 偏差因子

# ==================== 丢包模拟 ====================
LOSS_RATE = 0.3                # 服务端丢包概率（0.0 ~ 1.0）这里不是实际的丢包率，要注意区别，实际丢包率是要计算的，这里是在模拟丢包环境，设定服务器以30%的概率随机丢弃，就是刻意不回复ACK

# ==================== 缓冲区大小 ====================
RECV_BUFFER_SIZE = 2048        # UDP 接收缓冲区（字节）

# ==================== 三次握手重试 ====================
MAX_HANDSHAKE_RETRIES = 10     # SYN 最大重试次数 如果服务器端没有响应，客户端最多就重复10次SYN


def calculate_student_id(last4: int) -> int:
    """
    根据学号后四位计算 StudentID
    StudentID = last4 XOR 0x5A3C
    传参:last4: 学号后四位（0~9999）
    返回值:计算后的 StudentID
    """
    return last4 ^ STUDENT_ID_XOR


def verify_student_id(student_id: int) -> Tuple[bool, int]:
    """
    验证 StudentID 并还原学号后四位
    传参:student_id: 客户端发来的 StudentID
    返回值：是否有效, 还原后的学号后四位
    """
    last4 = student_id ^ STUDENT_ID_XOR
    is_valid = 0 <= last4 <= 9999
    return is_valid, last4
