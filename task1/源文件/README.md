# Task1 TCP Socket programming

## 一、项目简介

本项目基于Python Socket编程实现了一个TCP Client/Server通信系统。
客户端读取指定英文ASCII文本文件，将文件随机划分为多个长度不等的数据块，通过TCP连接发送给服务器端；服务器端接收数据块后进行字符串反转处理，并将结果返回给客户端。客户端接收所有反转结果后进行拼接，生成最终结果文件。

项目实现了自定义应用层协议、日志记录、多客户端并发处理等功能。

---

## 二、功能描述

### Client端功能

* 读取源文本文件source.txt
* 按随机长度将文件划分为多个数据块
* 计算数据块总数N
* 向服务器发送Initialization报文
* 接收服务器Agree报文
* 逐块发送ReverseRequest报文
* 接收ReverseAnswer报文
* 实时打印每个数据块的反转结果
* 生成最终结果文件reverse_result.txt
* 记录发送与接收日志

### Server端功能

* 监听指定TCP端口
* 接收客户端连接请求
* 接收Initialization报文
* 返回Agree报文
* 接收ReverseRequest报文
* 对数据块执行反转操作
* 返回ReverseAnswer报文
* 支持多个客户端同时访问
* 记录发送与接收日志

---

## 三、目录结构

```text
task1/
│
├── reversetcpclient.py      # TCP客户端
├── reversetcpserver.py      # TCP服务器
├── packet.py                # 报文封装与解析
├── logger.py                # 日志模块
├── README.md                # 项目说明文档
│
├── data/
│   ├── source.txt           # 原始文本文件
│   └── reverse_result.txt   # 反转结果文件
│
├── logs/
│   └── run_log.txt          # 运行日志
│
└── __pycache__/
```

---

## 四、依赖环境

### 软件环境

* Windows 10 / Windows 11
* Python 3.8及以上版本

### Python库

仅使用Python标准库：

```python
socket
threading
struct
random
time
os
sys
```

无需安装第三方依赖。

---

## 五、报文协议

系统共定义4种报文类型（任务书给定，不是自己定义的）。

### 1. Initialization报文

Client → Server

用于通知服务器本次需要处理的数据块数量N。

报文格式：

```text
+--------+--------+
| Type=1 |   N    |
+--------+--------+
```

字段说明：

| 字段   | 说明    |
| ---- | ----- |
| Type | 报文类型  |
| N    | 数据块总数 |

---

### 2. Agree报文

Server → Client

用于响应Initialization请求。

报文格式：

```text
+--------+
| Type=2 |
+--------+
```

---

### 3. ReverseRequest报文

Client → Server

用于发送待反转的数据块。

报文格式：

```text
+--------+---------+------+
| Type=3 | Length  | Data |
+--------+---------+------+
```

字段说明：

| 字段     | 说明           |
| ------ | ------------ |
| Type   | 报文类型         |
| Length | Data长度(Byte) |
| Data   | 待反转文本        |

---

### 4. ReverseAnswer报文

Server → Client

用于返回反转后的文本。

报文格式：

```text
+--------+---------+-------------+
| Type=4 | Length  | reverseData |
+--------+---------+-------------+
```

字段说明：

| 字段          | 说明                  |
| ----------- | ------------------- |
| Type        | 报文类型                |
| Length      | reverseData长度(Byte) |
| ReverseData | 反转后的文本              |

---

## 六、运行说明

### 1. 启动服务器

进入项目目录：

```bash
cd task1
```

启动服务器：

```bash
python reversetcpserver.py 12345
```

其中：

```text
12345
```

表示服务器监听端口号。

---

### 2. 启动客户端

打开新的终端窗口：

```bash
cd task1
```

运行客户端：

```bash
python reversetcpclient.py 127.0.0.1 12345 5 15 42
```

参数说明：

| 参数        | 说明    |
| --------- | ----- |
| 127.0.0.1 | 服务器IP |
| 12345     | 服务器端口 |
| 5         | Lmin  |
| 15        | Lmax  |
| 42        | 随机种子  |

---

### 3. 程序运行结果

客户端终端显示：

```text
第1块：xxxxx
第2块：xxxxx
...
```

运行结束后生成：

```text
data/reverse_result.txt
```

日志记录在：

```text
logs/run_log.txt
```

---

## 七、测试说明

### 测试文件

编辑：

```text
data/source.txt
```

例如：

```text
abcdefghijklmnopqrstuvwxyz
```

### 测试步骤

1. 启动服务器
2. 启动客户端
3. 检查终端输出
4. 检查 reverse_result.txt
5. 检查 run_log.txt

### 测试结果

输入：

```text
abcdefghijklmnopqrstuvwxyz
```

输出：

```text
zyxwvutsrqponmlkjihgfedcba
```

验证服务器反转功能正确。

---

## 八、Wireshark抓包验证

### 抓包步骤

1. 启动Wireshark
2. 选择当前网络接口
3. 设置过滤器：

```text
tcp.port == 12345
```

4. 启动服务器和客户端
5. 观察TCP报文

### 验证内容

能够观察到：

```text
Initialization
Agree
ReverseRequest
ReverseAnswer
```

对应的数据交换过程。

### 时间戳验证

比较：

```text
logs/run_log.txt
```

与：

```text
Wireshark Capture Time
```

两者时间应基本一致。

证明程序日志记录正确。

---

## 九、并发验证

服务器采用线程模型处理客户端请求。

每当有客户端连接时：

```python
threading.Thread(...)
```

创建独立线程处理通信。

### 验证方法

同时打开多个终端：

```bash
python reversetcpclient.py ...
```

多个客户端同时运行。

观察服务器：

* 不会阻塞
* 能同时处理多个客户端请求

验证并发能力满足要求。

---

## 十、注意事项

1. source.txt必须为ASCII文本文件。
2. 服务端必须先启动。
3. 客户端端口必须与服务器一致。
4. Lmin不得大于Lmax。
5. 每次测试前建议清空日志文件。
6. Wireshark抓包时应选择正确网卡。
7. 防火墙可能影响本地TCP连接测试。

---

## 十一、常见问题

### Q1：服务器启动后一直无输出？

A：

服务器正在阻塞等待客户端连接，属于正常现象。

---

### Q2：客户端连接失败？

A：

检查：

* IP地址是否正确
* 端口是否一致
* 服务器是否已启动

---

### Q3：为什么结果文件不是正常英语文章？

A：

程序采用随机分块处理机制。

服务器反转的是每个数据块，而不是整个文件一次性反转。

因此全文已反转的文章再次处理后，不一定恢复为正常英语文本。

---

### Q4：run_log.txt为空？

A：

只有发生发送或接收事件时才会记录日志。

---

## 十二、作者

课程设计完成者：

北林信息学院计算机专业-241002621张钰婷

完成时间：

2026年6月10日

---

## 十三、许可

本项目仅用于《计算机网络课程设计》学习用途。

