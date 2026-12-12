# Linux-Monitor 本机运行基线

2026-12-12，Ubuntu 虚拟机，时间为 UTC+08:00，查询客户端输出 UTC。

**构建成功。一个 Worker 通过 procfs 采集并上报，Manager 接收后写入本机 MySQL。正式窗口共 13 次上报，13 次成功，查询接口一次返回 13 条，逐条核对一致。** 本轮未运行内核模块和 TC eBPF。采样结束后已停止本次启动的所有应用进程。

[原始进程 CSV](resources.csv) · [上报间隔 CSV](intervals.csv) · [统计脚本](scripts/analyze.py) · [汇总 JSON](summary.json) · [指标样例](metrics/sample.json)

> **数据来源**　采样使用上游 `ccd4f05` 加 15 个本地修改文件，早于本仓库首次公开提交 [c2a7826](https://github.com/xubenshan/Linux-Monitor/commit/c2a7826)。发布源码时调整了数据库密码的传入方式。本报告记录当时的测量，不能视为后续版本的测试结果。
>
> **公开范围**　`resources.csv` 和 `scripts/analyze.py` 与采样目录中的原件逐字节一致。其他文件中的主机名和内网地址统一替换为 `monitor-vm` 和示例地址 `192.0.2.10`，用户目录用 `$HOME` 表示。表格和日志保留采样时刻、测量数值和记录 ID。环境日志仅摘录与本次测试有关的行。

## 资源与上报

预热 24.001 秒，排除 3 帧。正式窗口为 15:10:23.870 至 15:12:35.872。每秒采样一次，两个进程各 133 个读数，形成 132 个有效区间，无缺样。CPU 按单个逻辑核 100% 计，RSS 单位为 MiB。

| 进程 | PID | 实测时长（秒） | 实际采样间隔范围（秒） | 平均 CPU | 最大 CPU | 平均 RSS | 最大 RSS |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Worker | 1374086 | 132.0003 | 0.9824–1.0141 | 0.1883% | 1.2469% | 14.399 | 14.406 |
| Manager | 1374071 | 132.0010 | 0.9815–1.0218 | 0.3266% | 5.8416% | 21.255 | 21.355 |

| 正式窗口内相邻事件 | 间隔数 | 平均（秒） | 最小（秒） | 最大（秒） |
| --- | ---: | ---: | ---: | ---: |
| Worker 采集快照 | 12 | 10.10665 | 10.09376 | 10.13180 |
| Manager 收到上报 | 12 | 10.10683 | 10.09203 | 10.12696 |
| Worker 收到成功回执 | 12 | 10.10891 | 10.07280 | 10.13531 |

Worker 的 `MonitorPusher::PushLoop` 在一次采集、打印和同步 RPC 返回后再等待 10 秒，因此相邻接收时间包含处理时间。13 帧均有整机与 6 核 CPU、内存、负载、1 个网卡、3 个磁盘设备或分区和 6 核软中断。没有发现漏报、失败回执或入库缺行。启动首帧无 CPU 差分，主表写入的 0 仅作初始化记录。

[正式窗口第一帧](metrics/sample.json) 采于 15:10:30.162，主机 `monitor-vm_192.0.2.10`，对应主表 ID 21320。虚拟机整机 CPU 2.28747%，内存使用率 36.08675%，1 分钟负载 0.17，enp0s1 接收 2,471.63 B/s、发送 31,615.16 B/s，主表最大磁盘利用率 0.851533%，评分 87.9616。整机 CPU 与上表的进程 CPU 口径不同。项目将 /proc/meminfo 的 kB 值除以 1,000,000 后打印为 MB，环境内存以系统 MemTotal 换算，进程 RSS 单独从 /proc 读取。

### 统计方法

从仓库根目录执行以下命令可离线复算。使用 Python 3.11 或更新版本的标准库，验证环境为 Python 3.12.3。请使用默认模式以启用断言。无需连接数据库或启动服务。

```bash
cd reports/2026-12-12-procfs
python3 -B scripts/analyze.py
sha256sum -c SHA256SUMS
```

脚本读取本目录保存的 CSV、JSONL、日志和数据库导出行，重建 `intervals.csv`、`metrics/sample.json` 和 `summary.json`。校验清单用于检查文件是否与发布版逐字节一致。建议在 Linux 和 Python 3.12 下执行字节校验，其他 Python 版本的浮点末位可能有差异。

- [resources.csv](resources.csv) 按进程保存 PID、进程启动刻度、墙钟和单调时钟纳秒、进程累计 CPU 纳秒、RSS、utime/stime、实际间隔和单核 CPU 百分比。每个进程第 0 行只作起点，保留零用量区间。逐个检查 PID、启动刻度、采样序号和时间连续性。
- 通过 libc 的 `clock_getcpuclockid(pid)` 取得全进程 CPU 时钟，`clock_gettime_ns` 读取各线程累计 CPU 时间。单核百分比为 `100 × Δcpu_ns / Δmono_ns`，单核满载为 100%，不除以 6。另存的 /proc 计时刻度仅供复查，CLK_TCK 为 100。
- RSS 读取 `/proc/<pid>/status` 中 VmRSS，区间末的 KiB 除以 1024 得 MiB。表中均值取各有效区间结果的算术平均，最大值取最大区间 CPU 百分比或最大 RSS 采样点。采样点之间的瞬时峰值未知。进程数据不含 MySQL、采样器及其他进程。
- [intervals.csv](intervals.csv) 按先后顺序配对 Worker 采集、Manager 接收、Worker 成功回执和数据库 ID。采集时间来自 Worker 在采集并序列化 JSON 后写出的 `wall_ns`。接收和回执时间来自采样脚本读到对应日志行时的单调时钟，含管道和调度误差。只对同在正式窗口内的相邻事件做差，不跨预热边界。数据库时间精度为秒，不用于计算间隔。
- [summary.json](summary.json) 含全精度汇总和按实际时长加权的 CPU 百分比。复算脚本还检查采集字段、RPC 状态、数据库新增行、查询返回时间和显示精度下的数值。

## 虚拟机与代码

| 项目 | 本轮记录 |
| --- | --- |
| 工作副本 | `$HOME/jianli/monitor_system`，README 标题为《Linux 服务器性能监控系统》 |
| 提交 | `main`，`ccd4f05261c7116058d0a479e3c7570825ae8580` |
| 系统 | Ubuntu 24.04.5 LTS，aarch64，内核 `7.0.0-44-generic` |
| 资源 | 6 vCPU 在线，MemTotal 12,205,708 KiB，约 11.64 GiB |
| 工具链 | GCC / G++ 13.3.0，CMake 3.28.3，GNU Make 4.3，C++17 |
| 依赖 | Protobuf 3.21.12，gRPC++ 1.51.1，MySQL 8.0.46，Python 3.12.3 |

构建使用当前工作区内容，包括 15 个已修改但未暂存的文件。暂存区为空。5 个未跟踪目录为 `benchmark/`、`build-ebpf/`、`load-validation/`、`verification-2026-11-22/`、`visual-run-2026-11-21/`，合计 557 个 Git 可见的未跟踪文件。详见[环境摘录](logs/environment.log)和[改动概况](logs/git-before.log)。

## 构建和启动

阅读了 README、根目录及 proto、manager、worker 的 CMakeLists.txt、两个 main.cpp、采集和写库实现、现有 systemd 单元与 `benchmark/run.py` 的 procfs 参数。原有 `build/CMakeCache.txt` 使用 Release、MySQL 开启、eBPF 关闭。本次在新目录采用相同选项。旧构建目录没有参与编译。完整输出见 [build.log](logs/build.log)，退出码 0，生成 `manager`、`worker`、`query_client`。

```bash
cd ~/jianli/monitor_system
R="$HOME/jianli/interview_baseline"
cmake -S . -B "$R/build" -DCMAKE_BUILD_TYPE=Release -DBUILD_MANAGER=ON -DENABLE_MYSQL=ON -DENABLE_EBPF=OFF
cmake --build "$R/build" --parallel "$(nproc)"
```

以普通用户从项目根目录先后启动以下两个进程。这里记录采样当时的命令。当前版本启动 Manager 需要另行设置数据库密码，详见[项目说明](../../README.md)。Manager 就绪且确认监听地址、PID 及 MySQL 连接后才启动 Worker。命令记录见 [run.log](logs/run.log)。

```bash
"$R/build/manager/manager" 127.0.0.1:50051
MONITOR_PROCFS=1 MONITOR_VALIDATION_FILE="$R/metrics/worker.jsonl" "$R/build/worker/worker" 127.0.0.1:50051 10
```

- CPU 和软中断由采样时工作副本的 `MONITOR_PROCFS` 分支读取 `/proc/stat` 和 `/proc/softirqs`。负载设备不存在，代码回退到 `/proc/loadavg`。内存、磁盘和网络分别读取 `/proc/meminfo`、`/proc/diskstats` 和 `/proc/net/dev`。网卡统计排除 lo。主机名和地址来自 gethostname / getifaddrs。
- `monitor-kmods` 未运行，未发现 cpu_stat_collector、softirq_collector 或对应的 `/dev/cpu_stat_monitor`、`/dev/cpu_softirq_monitor`。mmap 方式需要匹配内核的模块已加载且设备可读，本轮未验证。
- 现有 Worker 服务依赖加载模块的单元，eBPF 实现启动还会在网卡挂接 TC。即使已发现 libbpf、clang 和 bpftool，本轮也未执行 eBPF 构建和挂接，未验证相关权限和内核支持。未执行服务安装、模块脚本或基准测试脚本，未改变系统或网络配置。
- 原有 Worker 导出开关在采集结束、发 RPC 前将 Protobuf JSON 追加到独立文件。资源统计包含项目自身日志及这次 JSON 导出。未额外施压。只描述当前 VM 的这次运行。

## 本机测试数据库

应用读写配置均为 `127.0.0.1:3306/monitor_db`，使用项目原有 monitor 用户。该独立 schema 位于虚拟机已有的 MySQL 服务上，只有本项目的五张 InnoDB 表，未发现触发器。原主表只有本机一个主机标识，历史 ID 9117 的主机、时间、CPU、内存和评分与仓库 11 月 22 日的测试输出一致。另一个临时 MySQL 只提供 Unix socket，原项目账号探测返回 1045，未向该实例写入，也未改动账号或配置。

Manager 通过原有 INSERT 追加数据。辅助脚本只执行只读事务中的 SELECT / SHOW，未执行建库、导入表结构、清空、更新、覆盖或删除。以启动前各表 MAX(id) 划分新增行，再按主机、时间及指标核对。原始数据见 [运行前](logs/db-before.tsv)、[运行后](logs/db-after.tsv) 和 [新增主表行](metrics/server_performance.tsv)。

| 表 | 起始行数 | 结束行数 | 新增（含预热） | 正式窗口 |
| --- | ---: | ---: | ---: | ---: |
| server_performance | 21,316 | 21,332 | 16 | 13 |
| [server_mem_detail](metrics/server_mem_detail.tsv) | 21,316 | 21,332 | 16 | 13 |
| [server_net_detail](metrics/server_net_detail.tsv) | 32,777 | 32,793 | 16 | 13 |
| [server_disk_detail](metrics/server_disk_detail.tsv) | 63,942 | 63,990 | 48 | 39 |
| [server_softirq_detail](metrics/server_softirq_detail.tsv) | 127,896 | 127,992 | 96 | 78 |

### 查询验证和异常处理

正式采样已完成后，辅助脚本的只读磁盘明细 SELECT 首次报 MySQL 1064，原因是列名 `reads` 没有用反引号引用。该错误发生在导出阶段。[run.log](logs/run.log) 保留完整报错。仅修正结果目录中辅助脚本的标识符引用，见 [修正差异](logs/readback-fix.diff)。[补查流程](logs/finish.log)用相同起始 ID 补读磁盘和软中断两张表，未重跑 Worker。

原 Manager 已按脚本清理流程收到 SIGINT。为验证持久化数据，使用同一构建的 Manager 单独在原回环地址启动一次（PID 1375919），执行以下一条 QueryPerformance。查询进程和第二次 Manager 启动均在资源采样之外。

```bash
"$R/build/manager/query_client" 127.0.0.1:50051 monitor-vm_192.0.2.10 \
  2026-12-12T15:10:23+08:00 2026-12-12T15:12:35+08:00 1 100
```

客户端退出码 0。[返回值](logs/query.log) 共有 13 行记录，与 ID 21320–21332 的主机、时间、CPU、内存、磁盘、1 分钟负载和评分逐项吻合，客户端显示两位小数。查询前后五张表的行数、最大 ID 和最新时间均相同。见 [补查记录](logs/finish.log)、[查询时的 Manager 日志](logs/manager-query-only.log)、[最终表计数](logs/db-final.tsv)。

## 原始证据和收尾

- [Worker 日志](logs/worker.log)、[Manager 日志](logs/manager.log)、[逐帧原始 JSONL](metrics/worker.jsonl)、[Worker 事件](logs/worker-events.csv)、[Manager 事件](logs/manager-events.csv)、[运行时间与 PID](logs/run.json)。
- [资源 CSV](resources.csv)、[采集与上报间隔 CSV](intervals.csv)、[离线计算脚本](scripts/analyze.py)、[汇总](summary.json)。
- [收尾校验](logs/verification.log) 显示 50051 已释放，Worker 和 Manager 均已退出。原有两个 MySQL 进程保持运行。监控三项 systemd 单元仍为 inactive。
- Git 提交、状态、已暂存和未暂存改动概况与开始时一致。对 Git 已跟踪和非忽略的未跟踪文件比对执行前后的 SHA-256，629 个文件全部一致。该检查针对采样期间的工作区。完整工作区清单、旧版数据库连接脚本及编译目录仅保留在本机。
