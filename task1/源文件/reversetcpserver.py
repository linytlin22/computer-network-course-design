"""
服务端
功能：
    1. 监听指定端口，接受多个客户端并发连接（每连接一个独立线程）
    2. 接收Initialization报文，回复agree报文
    3. 循环接收reverseRequest，执行字符串反转，回复reverseAnswer
启动：
    python reversetcpserver.py <port>
"""

import socket    #提供网络编程接口 通信用
import sys       #提供sys.argv来读取命令行参数  要读端口号
import threading #提供多线程支持  每个客户端一个线程

import logger    #调用logger写日志
import packet    #通信协议 通信用



def handle_client(client_sock: socket.socket, client_addr: tuple) -> None:
    """
    核心部分：客户端连接上之后就要开始处理，这里实现业务逻辑
    处理流程：
        1. 接收Initialization，获取块数N
        2. 回复agree
        3. 循环N次：接收reverseRequest→反转→发送reverseAnswer
    传参:
        client_sock:与客户端建立的TCP连接socket
        client_addr:客户端IP和端口
    """
    addr_str = f'{client_addr[0]}:{client_addr[1]}'
    logger.log_info(f'客户端连接 {addr_str}')  #写日志

    try:
        # ---- 步骤1：接收Initialization报文 ----
        n = packet.recv_init_from_sock(client_sock)
        logger.log_recv(f'Type={packet.TYPE_INIT} N={n} from {addr_str}')

        # ---- 步骤2：回复agree报文 ----
        agree_data = packet.build_agree_packet()
        client_sock.sendall(agree_data)   #发送完全完整报文
        logger.log_send(f'Type={packet.TYPE_AGREE} to {addr_str}')

        # ---- 步骤3：循环处理N个reverseRequest ----
        for i in range(1, n + 1):
            # 接收reverseRequest
            text = packet.recv_request_from_sock(client_sock)
            text_len = len(text.encode('utf-8'))   #把字符串转成字节，取长度（和报文里的Length字段一致）
            logger.log_recv(f'Type={packet.TYPE_REQUEST} Length={text_len} Block={i}/{n} from {addr_str}')

            # 执行字符串反转
            reversed_text = text[::-1]

            # 发送reverseAnswer
            answer_data = packet.build_answer_packet(reversed_text)
            client_sock.sendall(answer_data)
            rev_len = len(reversed_text.encode('utf-8'))
            logger.log_send(f'Type={packet.TYPE_ANSWER} Length={rev_len} Block={i}/{n} to {addr_str}')

        logger.log_info(f'客户端 {addr_str} 全部 {n} 块处理完毕')

    except ConnectionError as e:
        logger.log_info(f'客户端 {addr_str} 连接异常断开: {e}')
    except Exception as e:
        logger.log_info(f'客户端 {addr_str} 处理出错: {e}')
    finally:
        client_sock.close()
        logger.log_info(f'客户端 {addr_str} 连接已关闭')

def start_server(port: int) -> None:
    """
    启动TCP服务端，持续监听并接受客户端连接。
    传参:
        port: 监听端口号
    """
    # 创建TCP Socket
    server_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    # 允许端口快速重用，避免服务端重启时"Address already in use"
    server_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)

    server_sock.bind(('', port))
    server_sock.listen(5)  # 最多允许5个连接在排队等待accept

    logger.log_info(f'服务端启动，监听端口 {port}')

    try:
        while True:
            # 阻塞等待客户端连接
            client_sock, client_addr = server_sock.accept()
            # 为每个客户端创建独立线程，实现并发处理
            client_thread = threading.Thread(
                target=handle_client,
                args=(client_sock, client_addr),
                daemon=True  # 守护线程，主进程退出时自动结束
            )
            client_thread.start()
            logger.log_info(f'已为 {client_addr[0]}:{client_addr[1]} 创建处理线程')

    except KeyboardInterrupt:
        logger.log_info('服务端收到中断信号，正在关闭...')
    finally:
        server_sock.close()
        logger.log_info('服务端已关闭')




def main() -> None:
    """解析命令行参数并启动服务端。"""
    if len(sys.argv) != 2:
        print('用法: python reversetcpserver.py <port>')
        sys.exit(1)

    try:
        port = int(sys.argv[1])
        if not (1 <= port <= 65535):
            raise ValueError
    except ValueError:
        print('错误: 端口号必须是 1~65535 之间的整数')
        sys.exit(1)

    start_server(port)


if __name__ == '__main__':
    main()
