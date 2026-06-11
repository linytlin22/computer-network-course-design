"""
【应用层报文封装与解析模块】
本模块定义了应用层协议的报文格式，并提供了封装和解析各类报文的函数。

struct是python标准库，用于将python数据打包成二进制的字节流，或者从二进制字节流解析出数据。网络编程需要使用，因为网络传输是字节流。TCP是面向字节流的，只知道0101010......

本模块的作用是定义应用层协议，让C与S可以通信对话。项目基础模块。
"""

import struct

# 报文类型常量
'''
任务书图2给定的
'''
TYPE_INIT = 1       # Initialization：告知服务端待反转的块数N
TYPE_AGREE = 2      # agree：服务端确认就绪
TYPE_REQUEST = 3    # reverseRequest：请求反转一段文本
TYPE_ANSWER = 4     # reverseAnswer：返回反转后的文本

# 固定长度
'''
图2 里面就只有两种长度是固定长度的，这样，在TCP socket中读取字节的时候，就可以精准读到要求的字节，不会出现“粘包”问题，保证拿到完整的报文头部
'''
_HEADER_TYPE_SIZE = 2    # Type字段占2字节
_HEADER_LEN_SIZE = 4    # Length或者N字段占4字节

# struct格式字符串（网络字节序）
'''
FMT=format 表示格式字符串，这是struct模块的术语：_FMT_XXX指“预定义的格式字符串常量”
! 表示网络字节序（大端序）。网络传输统一用大端序，这样不同架构的计算机能正确解析。
H 表示 unsigned short，占2字节，对应 Type 字段。
I 表示 unsigned int，占4字节，对应 Length 或 N 字段。
'''

#其实这两个没有必要，因为没有用。
_FMT_TYPE = '!H'            # unsigned short，2字节   大端序+2字节无符号整数   
_FMT_TYPE_N = '!HI'         # Type(2) + N/Length(4)   大端序+2字节无符号整数+4字节无符号整数  


_FMT_INIT = '!HI'           # Initialization报文格式    Initialization报文
_FMT_AGREE = '!H'           # agree报文格式     只有TYPE agree报文
_FMT_HEADER = '!HI'         # reverseRequest/reverseAnswer头部格式


# 每个报文提供两个函数，一对操作，封装和解封

# Initialization报文（Type=1）：Type(2)+N(4)

def build_init_packet(n: int) -> bytes:
    """
    构造Initialization报文：
    传参:n是待反转的数据块总数
    返回值:打包后的二进制报文数据
    """
    #struct.pack根据_FMT_INIT格式将TYPE_INIT和n打包成二进制数据，返回这个二进制数据
    return struct.pack(_FMT_INIT, TYPE_INIT, n)

def parse_init_packet(data: bytes) -> int:
    """
    解析Initialization报文，提取块数N。
    传参:data是完整的Initialization报文二进制数据
    返回值:块数N
    异常:ValueError:报文长度不足或类型不匹配
    """
    #先计算期待的报文长度，Initialization报文应该包含Type(2字节)和N(4字节)，所以期待的长度是6字节
    expected_size = _HEADER_TYPE_SIZE + _HEADER_LEN_SIZE
    #判断一下获取的报文长度是否符合要求，如果不足则抛出异常
    if len(data) < expected_size:
        raise ValueError(f'Initialization报文长度不足，期望{expected_size}字节，实际{len(data)}字节')
    #解析，应该得到两个值：报文类型（TYPE_INIT）和块数（n），注意，只要前6个字节就行
    msg_type, n = struct.unpack(_FMT_INIT, data[:expected_size])
    if msg_type != TYPE_INIT:
        raise ValueError(f'报文类型错误，期望TYPE_INIT={TYPE_INIT}，实际{msg_type}')

    return n



# agree报文（Type=2）：Type(2)

def build_agree_packet() -> bytes:
    """
    构造agree报文，表示服务端已准备好接收数据块。
    返回值:打包后的二进制报文
    """
    return struct.pack(_FMT_AGREE, TYPE_AGREE)


def parse_agree_packet(data: bytes) -> bool:
    """
    解析agree报文，验证类型是否正确。
    传参:data是完整的agree报文二进制数据
    返回值:解析成功返回True
    异常:ValueError:报文长度不足或类型不匹配
    """
    if len(data) < _HEADER_TYPE_SIZE:
        raise ValueError(f'agree报文长度不足，期望{_HEADER_TYPE_SIZE}字节，实际{len(data)}字节')

    msg_type = struct.unpack(_FMT_AGREE, data[:_HEADER_TYPE_SIZE])[0]
    if msg_type != TYPE_AGREE:
        raise ValueError(f'报文类型错误，期望TYPE_AGREE={TYPE_AGREE}，实际{msg_type}')

    return True



# reverseRequest报文（Type=3）：Type(2) + Length(4) + Data(不定长)

def build_request_packet(text: str) -> bytes:
    """
    构造reverseRequest报文。
    传参:text是待反转的文本字符串
    返回值:打包后的二进制报文（头部+UTF-8 编码的数据体）
    """
    # 字符串在Python内部是Unicode，网络传输必须转成字节。用UTF-8编码，得到字节数组和长度。
    data_bytes = text.encode('utf-8')
    data_len = len(data_bytes)

    # 先打包头部，再拼接数据体
    header = struct.pack(_FMT_HEADER, TYPE_REQUEST, data_len)
    return header+data_bytes


def parse_request_packet(data: bytes) -> str:
    """
    解析reverseRequest报文，提取待反转文本。
    传参:data: 完整的reverseRequest报文二进制数据
    返回值:待反转的文本字符串
    异常:ValueError: 报文长度不足或类型不匹配
    """
    header_size = _HEADER_TYPE_SIZE + _HEADER_LEN_SIZE
    if len(data) < header_size:
        raise ValueError(f'reverseRequest报文长度不足，期望至少{header_size}字节')

    msg_type, data_len = struct.unpack(_FMT_HEADER, data[:header_size])
    if msg_type != TYPE_REQUEST:
        raise ValueError(f'报文类型错误，期望 TYPE_REQUEST={TYPE_REQUEST}，实际 {msg_type}')

    # 检查数据体是否完整
    if len(data) < header_size + data_len:
        raise ValueError(
            f'reverseRequest 数据体不完整，期望 {header_size + data_len} 字节，实际 {len(data)} 字节'
        )

    # 解码 UTF-8 数据体
    text = data[header_size: header_size + data_len].decode('utf-8')
    return text



# reverseAnswer 报文（Type=4）：Type(2) + Length(4) + reverseData

def build_answer_packet(text: str) -> bytes:
    """
    构造reverseAnswer报文。
    传参:text是反转后的文本字符串
    返回值:打包后的二进制报文（头部 + UTF-8 编码的数据体）
    """
    data_bytes = text.encode('utf-8')
    data_len = len(data_bytes)

    header = struct.pack(_FMT_HEADER, TYPE_ANSWER, data_len)
    return header + data_bytes


def parse_answer_packet(data: bytes) -> str:
    """
    解析reverseAnswer报文，提取反转后的文本。
    传参:data: 完整的reverseAnswer报文二进制数据
    返回值:反转后的文本字符串
    异常:ValueError: 报文长度不足或类型不匹配
    """
    header_size = _HEADER_TYPE_SIZE + _HEADER_LEN_SIZE
    if len(data) < header_size:
        raise ValueError(f'reverseAnswer报文长度不足，期望至少{header_size}字节')

    msg_type, data_len = struct.unpack(_FMT_HEADER, data[:header_size])
    if msg_type != TYPE_ANSWER:
        raise ValueError(f'报文类型错误，期望 TYPE_ANSWER={TYPE_ANSWER}，实际 {msg_type}')

    if len(data) < header_size + data_len:
        raise ValueError(
            f'reverseAnswer 数据体不完整，期望 {header_size + data_len} 字节，实际 {len(data)} 字节'
        )

    text = data[header_size: header_size + data_len].decode('utf-8')
    return text

#TCP是流式协议，是面向字节流的，一次recv不一定能够读完所有数据，需要保证每次都精准的读到固定长度的数据
# 辅助函数：从Socket精确读取指定字节数（供Client/Server调用）
def recv_exact(sock, size: int) -> bytes:
    """
    从TCP连接中精确读取size字节，处理粘包/半包问题。
    传参:
        sock: 已连接的socket对象
        size: 需要读取的字节数
    返回值:
        读取到的完整字节数据
    异常:
        ConnectionError: 连接意外关闭
    """
    chunks = []  #存储接收到的字节块
    received = 0   #已经接收的字节数
    while received < size:  #循环直到读满size字节
        chunk = sock.recv(size - received)
        if not chunk:
            raise ConnectionError('连接已关闭，无法继续读取数据')
        chunks.append(chunk)
        received += len(chunk)
    return b''.join(chunks)

def recv_init_from_sock(sock) -> int:
    """从Socket接收并解析Initialization报文，返回块数N。"""
    data = recv_exact(sock, _HEADER_TYPE_SIZE + _HEADER_LEN_SIZE)
    return parse_init_packet(data)


def recv_agree_from_sock(sock) -> bool:
    """从Socket接收并解析agree报文。"""
    data = recv_exact(sock, _HEADER_TYPE_SIZE)
    return parse_agree_packet(data)


def recv_request_from_sock(sock) -> str:
    """从Socket接收并解析reverseRequest报文，返回待反转文本。"""
    header = recv_exact(sock, _HEADER_TYPE_SIZE + _HEADER_LEN_SIZE)
    msg_type, data_len = struct.unpack(_FMT_HEADER, header)
    if msg_type != TYPE_REQUEST:
        raise ValueError(f'报文类型错误，期望 TYPE_REQUEST={TYPE_REQUEST}，实际 {msg_type}')
    data_body = recv_exact(sock, data_len)
    return data_body.decode('utf-8')


def recv_answer_from_sock(sock) -> str:
    """从Socket接收并解析reverseAnswer报文，返回反转后的文本。"""
    header = recv_exact(sock, _HEADER_TYPE_SIZE + _HEADER_LEN_SIZE)
    msg_type, data_len = struct.unpack(_FMT_HEADER, header)
    if msg_type != TYPE_ANSWER:
        raise ValueError(f'报文类型错误，期望 TYPE_ANSWER={TYPE_ANSWER}，实际 {msg_type}')
    data_body = recv_exact(sock, data_len)
    return data_body.decode('utf-8')
