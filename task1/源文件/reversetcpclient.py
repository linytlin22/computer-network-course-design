"""
客户端
功能：
    1. 读取data/source.txt文件
    2. 按随机分块算法切分文件
    3. 发送Initialization→接收agree→逐块发送reverseRequest→接收reverseAnswer
    4. 控制台打印每块反转结果，最终写入data/reverse_result.txt

启动：
    python reversetcpclient.py <serverIP> <serverPort> <Lmin> <Lmax> <seed>
"""

import os
import random
import socket
import sys

import logger
import packet

# 项目根目录
_BASE_DIR = os.path.dirname(os.path.abspath(__file__))
_SOURCE_FILE = os.path.join(_BASE_DIR, 'data', 'source.txt')
_RESULT_FILE = os.path.join(_BASE_DIR, 'data', 'reverse_result.txt')


def split_file(content: str, lmin: int, lmax: int, seed: int) -> list:
    """
    按随机分块算法将文件内容切分为多个块。
    算法规则：
        - 使用random.seed(seed)固定随机序列，保证可复现
        - 每块长度在[Lmin, Lmax]范围内随机生成
        - 最后一块若剩余长度不足Lmax，则取剩余全部内容
        - 直到整个文件被分完
    传参:
        content: 文件完整文本内容
        lmin:    块长度下限（字符数）
        lmax:    块长度上限（字符数）
        seed:    随机数种子
    返回值:
        分块列表，每个元素为一块文本字符串
    """
    random.seed(seed)   #设置随机数种子
    chunks = []  #存放每一块文本
    pos = 0    #当前位置，读到哪里了。
    total_len = len(content)     #文件总长度

    while pos < total_len:   #循环读，直到读完
        remaining = total_len - pos

        if remaining <= lmax:
            # 剩余内容不足一块最大长度，全部作为最后一块
            chunk_len = remaining
        else:
            # 在[Lmin, Lmax]范围内随机生成本块长度
            chunk_len = random.randint(lmin, lmax)

        chunks.append(content[pos: pos + chunk_len])
        pos += chunk_len

    return chunks


def run_client(server_ip: str, server_port: int, lmin: int, lmax: int, seed: int) -> None:
    """
    执行客户端完整通信流程。
    传参:
        server_ip:   服务端IP地址
        server_port: 服务端端口号
        lmin:        随机分块长度下限
        lmax:        随机分块长度上限
        seed:        随机数种子
    """
    # ---- 读取源文件 ----
    if not os.path.exists(_SOURCE_FILE):
        print(f'错误: 源文件不存在 {_SOURCE_FILE}')
        sys.exit(1)

    with open(_SOURCE_FILE, 'r', encoding='utf-8') as f:
        content = f.read()

    logger.log_info(f'读取源文件 {_SOURCE_FILE}，共 {len(content)} 字符')

    # ---- 随机分块 ----
    chunks = split_file(content, lmin, lmax, seed)
    n = len(chunks)
    logger.log_info(f'随机分块完成，seed={seed}，Lmin={lmin}，Lmax={lmax}，共 {n} 块')

    # ---- 建立TCP连接 ----
    client_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        client_sock.connect((server_ip, server_port))
        logger.log_info(f'已连接服务端 {server_ip}:{server_port}')

        # ---- 步骤1：发送Initialization报文 ----
        init_data = packet.build_init_packet(n)
        client_sock.sendall(init_data)
        logger.log_send(f'Type={packet.TYPE_INIT} N={n}')

        # ---- 步骤2：接收agree报文 ----
        packet.recv_agree_from_sock(client_sock)
        logger.log_recv(f'Type={packet.TYPE_AGREE}')

        # ---- 步骤3 & 4：逐块发送reverseRequest，接收reverseAnswer ----
        reversed_results = []

        for i, chunk in enumerate(chunks, start=1):
            # 发送reverseRequest
            request_data = packet.build_request_packet(chunk)
            client_sock.sendall(request_data)
            chunk_len = len(chunk.encode('utf-8'))
            logger.log_send(f'Type={packet.TYPE_REQUEST} Length={chunk_len} Block={i}/{n}')

            # 接收reverseAnswer
            reversed_text = packet.recv_answer_from_sock(client_sock)
            rev_len = len(reversed_text.encode('utf-8'))
            logger.log_recv(f'Type={packet.TYPE_ANSWER} Length={rev_len} Block={i}/{n}')

            # 控制台输出
            print(f'第{i}块：{reversed_text}')

            reversed_results.append(reversed_text)

        # ---- 步骤5：汇总结果并写入文件 ----
        result_content = ''.join(reversed_results)

        # 确保data目录存在
        os.makedirs(os.path.dirname(_RESULT_FILE), exist_ok=True)
        with open(_RESULT_FILE, 'w', encoding='utf-8') as f:
            f.write(result_content)

        logger.log_info(f'反转结果已保存至 {_RESULT_FILE}，共 {len(result_content)} 字符')
        print(f'\n全部 {n} 块处理完毕，结果已保存至 data/reverse_result.txt')

    except ConnectionError as e:
        print(f'连接错误: {e}')
        logger.log_info(f'连接错误: {e}')
        sys.exit(1)
    except Exception as e:
        print(f'通信出错: {e}')
        logger.log_info(f'通信出错: {e}')
        sys.exit(1)
    finally:
        client_sock.close()


def main() -> None:
    """解析命令行参数并启动客户端。"""
    if len(sys.argv) != 6:
        print('用法: python reversetcpclient.py <serverIP> <serverPort> <Lmin> <Lmax> <seed>')
        sys.exit(1)

    server_ip = sys.argv[1]

    try:
        server_port = int(sys.argv[2])
        lmin = int(sys.argv[3])
        lmax = int(sys.argv[4])
        seed = int(sys.argv[5])
    except ValueError:
        print('错误: serverPort、Lmin、Lmax、seed 必须为整数')
        sys.exit(1)

    if lmin <= 0 or lmax <= 0 or lmin > lmax:
        print('错误: Lmin 和 Lmax 必须为正整数，且 Lmin <= Lmax')
        sys.exit(1)

    run_client(server_ip, server_port, lmin, lmax, seed)


if __name__ == '__main__':
    main()
