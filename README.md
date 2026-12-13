# Linux 服务器性能监控系统

本仓库基于 [cpp-agan-team/monitor_system](https://github.com/cpp-agan-team/monitor_system) 的 `ccd4f05` 版本，保留原项目的 MIT 许可证。当前版本支持使用 procfs 采集和本机 gRPC 查询验证。

[![License](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![C++](https://img.shields.io/badge/C%2B%2B-17-blue.svg)](https://isocpp.org/)
[![gRPC](https://img.shields.io/badge/gRPC-1.50+-green.svg)](https://grpc.io/)
[![Platform](https://img.shields.io/badge/platform-Linux-lightgrey.svg)](https://www.linux.org/)

分布式服务器性能监控系统，采用 Push 模式架构，支持多服务器性能数据采集、存储和查询。基于内核模块和 eBPF 技术实现高效的系统指标采集。

## 测试报告与原始数据

[2026-12-13 CPU 计数回绕修复与 Worker 映射复用验证](reports/2026-12-13-worker-mmap/report.md)包含六核虚拟机上的计数边界、正式 Worker 上报、系统调用和 1/2/10 秒采集对照数据。

[2026-12-12 单机 procfs 基线报告](reports/2026-12-12-procfs/report.md)记录了同一台 Ubuntu 虚拟机上的一个 Worker、一个 Manager 和 MySQL。预热后采样 132 秒，正式窗口的 13 条上报均已入库并通过查询核对。报告注明了采样时的源码状态与适用范围。

[进程资源 CSV](reports/2026-12-12-procfs/resources.csv) · [上报间隔 CSV](reports/2026-12-12-procfs/intervals.csv) · [离线统计脚本](reports/2026-12-12-procfs/scripts/analyze.py) · [汇总 JSON](reports/2026-12-12-procfs/summary.json)

## ✨ 特性

- 🚀 **高效采集** - 基于内核模块和 eBPF 的低开销数据采集
- 📊 **全面监控** - CPU、内存、磁盘、网络、软中断等全方位指标
- 🔄 **Push 模式** - Worker 主动推送，降低 Manager 负载
- 📈 **健康评分** - 多维度加权评分算法，快速评估服务器状态
- 🔍 **丰富查询** - 9 个 gRPC 查询接口，支持历史数据、趋势分析、异常检测
- 💾 **数据持久化** - MySQL 存储历史数据

## 📐 系统架构

```
┌─────────────────┐     gRPC Push      ┌─────────────────┐
│     Worker      │ ─────────────────► │     Manager     │
│  (被监控服务器)  │   MonitorInfo      │   (管理服务器)   │
│                 │   每10秒推送        │                 │
│  - CPU 采集     │                    │  - 数据接收     │
│  - 内存采集     │                    │  - 评分计算     │
│  - 磁盘采集     │                    │  - MySQL 存储   │
│  - 网络采集     │                    │  - 查询服务     │
└─────────────────┘                    └─────────────────┘
        │                                      │
        │ 内核模块/eBPF                         │ QueryService
        ▼                                      ▼
   /dev/cpu_stat_monitor                  9个查询接口
   /dev/cpu_softirq_monitor
```

## 📁 项目结构

```
monitor_system/
├── worker/                    # 工作者服务器（部署在被监控机器）
│   ├── include/               # 头文件
│   │   ├── monitor/           # 监控器接口
│   │   ├── rpc/               # RPC 相关
│   │   └── utils/             # 工具类
│   ├── src/
│   │   ├── monitor/           # 各类监控器实现
│   │   ├── rpc/               # 数据推送
│   │   ├── kmod/              # 内核模块源码
│   │   └── ebpf/              # eBPF 程序源码
│   └── scripts/               # 辅助脚本
│
├── manager/                   # 管理者服务器（部署在管理端）
│   ├── include/               # 头文件
│   ├── src/                   # 源码实现
│   └── sql/                   # 数据库初始化脚本
│
├── proto/                     # Protobuf/gRPC 定义
└── CMakeLists.txt             # 构建配置
```

## 🔧 环境要求

- **操作系统**: Linux (Ubuntu 20.04+, CentOS 8+ 推荐)
- **编译器**: GCC 9+ 或 Clang 10+ (支持 C++17)
- **CMake**: 3.10+
- **内核版本**: 5.4+ (eBPF 功能需要)
- **MySQL**: 8.0+ (必须)

## 📦 安装

### 依赖安装

```bash
# Ubuntu/Debian
sudo apt update
sudo apt install -y \
    build-essential cmake \
    libprotobuf-dev protobuf-compiler \
    libgrpc++-dev protobuf-compiler-grpc \
    linux-headers-$(uname -r) \
    mysql-server mysql-client libmysqlclient-dev
```

```bash
# CentOS/RHEL
sudo yum install -y \
    gcc-c++ cmake \
    protobuf-devel protobuf-compiler \
    grpc-devel grpc-plugins \
    kernel-devel \
    mysql-server mysql-devel
```

### eBPF/libbpf 配置

libbpf 相关依赖的安装和配置请参考 **AI智能网络检测知识库** 中的 libbpf 配置文档。

## 💾 数据库配置

### 1. 安装并启动 MySQL

```bash
sudo systemctl start mysql
sudo systemctl enable mysql
```

### 2. 创建数据库和用户

已有测试库和表时跳过第 2、3 步。新建用户时请先替换下方的密码占位符。

```bash
sudo mysql -u root -p
```

```sql
-- 创建数据库
CREATE DATABASE monitor_db;

-- 创建用户并授权
CREATE USER 'monitor'@'localhost' IDENTIFIED BY '<请替换为新生成的数据库密码>';
GRANT ALL PRIVILEGES ON monitor_db.* TO 'monitor'@'localhost';
FLUSH PRIVILEGES;
EXIT;
```

### 3. 导入表结构

```bash
mysql -u monitor -p monitor_db < manager/sql/init_server_performance.sql
```

### 4. Manager 连接配置

写入和查询均使用 `manager/include/mysql_config.h` 中的本机连接配置，默认连接 `127.0.0.1` 的 `monitor_db`，用户名为 `monitor`。启用 MySQL 时，启动 Manager 前需设置环境变量 `MONITOR_MYSQL_PASSWORD`。请勿将真实密码提交到仓库。

### 数据库表说明

| 表名 | 说明 |
|------|------|
| `server_performance` | 主性能汇总表 |
| `server_net_detail` | 网络接口详细数据 |
| `server_disk_detail` | 磁盘设备详细数据 |
| `server_mem_detail` | 内存分布详细数据 |
| `server_softirq_detail` | 软中断详细数据 |

## 🔨 编译

```bash
# 克隆项目
git clone https://github.com/xubenshan/Linux-Monitor.git
cd Linux-Monitor

# 创建构建目录
cmake -S . -B build
cmake --build build --parallel "$(nproc)"
```

### 本机 procfs 模式

已配好本机 MySQL 时，可在项目根目录使用以下命令进行测试，无需挂载 TC eBPF 或加载项目内核模块。两个终端分别运行 Manager 和 Worker。

```bash
# 终端 1，使用 Bash 输入数据库密码
cmake -S . -B build-procfs -DCMAKE_BUILD_TYPE=Release -DENABLE_EBPF=OFF -DENABLE_MYSQL=ON
cmake --build build-procfs --parallel "$(nproc)"
(
  read -rsp 'MySQL password: ' MONITOR_MYSQL_PASSWORD && echo
  export MONITOR_MYSQL_PASSWORD
  ./build-procfs/manager/manager 127.0.0.1:50051
)
```

```bash
# 终端 2
MONITOR_PROCFS=1 ./build-procfs/worker/worker 127.0.0.1:50051 10
```

CPU 用量按相邻帧差分计算，从第二次上报开始查看。使用下文的历史查询示例时，客户端路径改用 `./build-procfs/manager/query_client`。

### 内核模块编译

CPU 模块 1.1 修复了累计 idle 和 iowait 时间转换时的 32 位截断。升级时请同时重新编译 Worker 和当前内核对应的模块。模块模式下，Worker 为 CPU 和软中断各保留一个只读映射，更新或卸载模块前需先停止使用它们的 Worker。启动时设置 `MONITOR_PROCFS=1` 可让这两个采集器直接走 procfs，切换模式需要重启 Worker。

```bash
cd worker/src/kmod
make
```

## 🚀 内核模块和 eBPF 模式

### 1. 启动 Manager（管理端服务器）

```bash
(
  read -rsp 'MySQL password: ' MONITOR_MYSQL_PASSWORD && echo
  export MONITOR_MYSQL_PASSWORD
  ./build/manager/manager
)
```

输出：
```
Starting Monitor Client (Manager Mode)...
Monitor Client listening on 0.0.0.0:50051
Query service available for performance data queries
```

### 2. 加载内核模块

```bash
sudo insmod worker/src/kmod/cpu_stat_collector.ko
sudo insmod worker/src/kmod/softirq_collector.ko

# 验证加载
ls /dev/cpu_stat_monitor /dev/cpu_softirq_monitor
```

### 3. 启动 Worker（被监控机器）

```bash
# 需要 sudo 权限以加载 eBPF 程序
sudo ./build/worker/worker <manager_ip>:50051

# 示例
sudo ./build/worker/worker 192.168.1.100:50051
```

### 4. 验证运行

Manager 端显示：
```
Received monitor data from: server1
Processed data from server1_192.168.1.101, score: 75.32
```

### 5. 查询历史记录

默认编译会同时生成 `build/manager/query_client`，它复用 `RpcClient` 调用
Manager 的 `QueryService.QueryPerformance`。也可以在配置完成后单独编译：

```bash
cmake --build build --target query_client
```

Manager 需要启用 MySQL 支持、成功连接数据库，并已有 Worker 上报入库的数据。
在项目根目录执行：

```bash
# 参数：Manager 地址、主机标识、起始时间、结束时间、页码、每页条数
./build/manager/query_client 127.0.0.1:50051 server1_192.168.1.101 \
  '2026-09-17T00:00:00+08:00' '2026-09-17T23:59:59+08:00' 1 20
```

将主机标识替换为 Manager 日志中的 `hostname_ip`，时间范围替换为实际采集时间。
时间使用带时区的 RFC3339 格式，支持 `Z`（UTC）或 `+08:00` 等偏移；服务端按秒查询。
页码和每页条数可省略，默认分别为 `1` 和 `100`。
客户端显示总记录数、分页信息，以及每条记录的 UTC 时间、主机、CPU/内存/磁盘使用率、
一分钟负载和评分。查询超时为 10 秒；参数错误退出码为 2，RPC 失败为 1，成功为 0。
使用 `./build/manager/query_client --help` 查看参数说明。

### 6. 停止服务和卸载内核模块

```bash
# 停止 Worker 和 Manager（Ctrl+C）

# 卸载内核模块
sudo rmmod softirq_collector
sudo rmmod cpu_stat_collector

# 验证卸载
lsmod | grep -E "cpu_stat|softirq"
```

## 📊 监控指标

### Worker 采集项

| 监控项 | 数据来源 | 采集内容 |
|--------|----------|----------|
| CPU 状态 | 内核模块 / procfs | 各核心使用率、用户态/内核态/空闲占比 |
| CPU 负载 | `/proc/loadavg` | 1/3/15 分钟平均负载 |
| 软中断 | 内核模块 / procfs | 各 CPU 核心软中断统计 |
| 内存 | `/proc/meminfo` | 总量、可用、缓存、Swap 等 |
| 磁盘 | `/proc/diskstats` | 读写速率、IOPS、延迟、利用率 |
| 网络 | eBPF / procfs | 收发速率、包数、错误/丢包统计 |

### Manager 查询接口

| 接口 | 功能 | 用途 |
|------|------|------|
| `QueryPerformance` | 时间段性能数据 | 历史数据分析 |
| `QueryTrend` | 变化率趋势 | 性能趋势预测 |
| `QueryAnomaly` | 异常数据检测 | 告警和问题定位 |
| `QueryScoreRank` | 评分排序 | 服务器选择/调度 |
| `QueryLatestScore` | 最新评分 | 实时状态概览 |
| `QueryNetDetail` | 网络详细数据 | 网络问题排查 |
| `QueryDiskDetail` | 磁盘详细数据 | IO 性能分析 |
| `QueryMemDetail` | 内存详细数据 | 内存使用分析 |
| `QuerySoftIrqDetail` | 软中断详细数据 | 中断负载分析 |

### 健康评分算法

```
Score = CPU_Score × 35% + Mem_Score × 30% + Load_Score × 15% 
      + Disk_Score × 15% + Net_Score × 5%

其中：
- CPU_Score = 1 - cpu_percent / 100
- Mem_Score = 1 - mem_used_percent / 100
- Load_Score = 1 - load_avg_1 / (cpu_cores × 1.5)
- Disk_Score = 1 - disk_util_percent / 100
- Net_Score = 1 - bandwidth_usage / max_bandwidth
```

## ⚙️ 配置说明

### 服务器标识

服务器使用 `hostname_ip` 格式标识：
```
server1_192.168.1.100
web-server_10.0.0.5
```

### 关键参数

| 参数 | 默认值 | 说明 |
|------|--------|------|
| 推送间隔 | 10 秒 | Worker 向 Manager 推送数据的间隔 |
| 离线阈值 | 60 秒 | 超过此时间无数据视为离线 |
| gRPC 端口 | 50051 | Manager 监听端口 |

## 🛠️ 技术栈

- **语言**: C++
- **RPC 框架**: gRPC + Protocol Buffers
- **数据采集**: Linux 内核模块 + eBPF + procfs
- **数据库**: MySQL
- **构建系统**: CMake




## 📄 许可证

本项目采用 MIT 许可证 - 详见 [LICENSE](LICENSE) 文件

## 作者
cpp辅导的阿甘，“奔跑中的cpp / c++”知识星球的创始人，垂直cpp相关领域的辅导 

vx： LLqueww 

里面服务也不会变，四个坚守目前:

1.每天都会看大家打卡内容，给出合理性建议。

2.大家如果需要简历指导，心里迷茫需要疏导都可以进行预约周六一对一辅导。

3.每周五晚上九点答疑聊天不会变。

4.进去星球了，后续如果有什么其他活动，服务，不收费不收费(可以合理赚钱就收取下星球费用，但是不割韭菜，保持初心)

（还有经历时间考验的独家私密资料）

加入星球的同学都可以提问预约，一对一帮做简历，一对一 职业规划辅导 ，解惑。同时有高质量的项目以及学习资料

学cpp基础，可以把最近开发的这个编程练习平台利用起来 

cppagancoding.top

