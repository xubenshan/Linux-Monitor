# 12 月 12 日工具对照、受控负载及故障复测

**本批数据的 Worker 配置间隔为 2 秒。** 另外发布的 [10 秒 procfs 基线](../2026-12-12-procfs/report.md)使用不同目录、程序和时间窗口，两者分别存档。

## 来源和版本

2026-12-12，UTC+08:00。[环境摘录](raw/state/environment.log)为 Ubuntu 24.04.5 LTS、ARM64、6 vCPU、内核 7.0.0-44-generic，CLK_TCK 100，页大小 4096 B。原件为 VM 的 `$HOME/interview-audit-1212` 及 Mac 上同名目录的统计脚本与调度日志。[项目原目录状态](raw/state/workspace.txt)是上游 `ccd4f05261c7116058d0a479e3c7570825ae8580` 带 [15 个已修改文件](raw/state/changes.stat)。

实验在复制出的工作区里比较 `orig` 和 `fixed`，后者有[实验补丁](patches/monitor.patch)。Manager 链接了实验数据库连接包装，使用本机临时 MySQL。程序见[二进制 SHA-256](raw/state/binaries.sha256)和[构建命令摘录](historical/build-and-fallback.txt)。**没有包含这些实验修改的确定提交号**，也没有将实验补丁应用于当前主分支。本报告中的“修复后”仅指实验副本。

## 13:58:38–14:50:45 的 24 个窗口

原运行顺序见 [rounds.sh 摘录](historical/rounds.sh.txt)和[带时间的执行日志](raw/rounds.log)。每组空载、HTTP 各 3 轮，每轮预热 8 秒、正式 122 秒，每秒取系统和进程计数器。每个正式窗口都有 123 个读点、122 个区间和 `finished` 文件。业务命令是 `taskset -c 2 wrk -t1 -c8 -d122s --timeout 3s http://192.0.2.20:45222/block`，客户端在 VM，对端在宿主机。该轮 wrk 未启用 `--latency`，P99 **未找到运行记录**。

| 组别 | 当时执行的内容 | 指标范围及周期 |
| --- | --- | --- |
| A | 停用 Worker 和 Manager，保留实验 MySQL 及外部采样 | 关闭监控的业务基线 |
| B | `bin/manager-fixed 127.0.0.1:55051` 和 `MONITOR_PROCFS=1 MONITOR_VALIDATION_FILE=… bin/worker-fixed 127.0.0.1:55051 2` | 整机和逐核 CPU、内存、负载、磁盘、网络、软中断，含 JSON 导出、gRPC、评分和五表写入 |
| P | `python3 -u scripts/common.py P …/common.csv` | Python 间隔 1 秒读两次 /proc/stat，另取 /proc/meminfo 中 MemTotal、MemAvailable，每 2 秒调度一次 |
| T | `python3 -u scripts/common.py T …/common.csv` | 每 2 秒执行 `top -b -p <脚本PID> -d 1 -n 2` 取第二屏整机 CPU，再执行 `free -k` 取 total 和 available |

P 和 T 都只比较整机 CPU 忙碌占比（扣除 idle 和 iowait）及内存两项读数，详见[当时的采样代码](historical/common.py.txt)、[P 原始输出](raw/bench/r1-idle-P/common.log)、[T 原始输出](raw/bench/r1-idle-T/common.log)和[T 每次调用的结果](raw/bench/r1-idle-T/common.csv)。T 限制了进程列表，不能代表显示全部进程的交互式 top。没有独立拆开 top、free 两者的 CPU 或 RSS 记录。

| 工况 | 组别 | 有效样本总数 | 平均间隔 s | 含子进程 CPU，单核 % | Python 父进程平均 RSS MiB |
| --- | --- | ---: | ---: | ---: | ---: |
| 空载 | P | 183 | 2.000062 | 0.109287 | 11.183594 |
| 空载 | T | 183 | 1.999672 | 1.051553 | 11.180990 |
| HTTP | P | 183 | 1.999975 | 0.049180 | 11.184896 |
| HTTP | T | 183 | 1.999955 | 0.391030 | 11.146644 |

CPU 包含父进程的 /proc/PID/stat 差分和 RUSAGE_CHILDREN 的 CPU 时间，按窗口时长归一。`child_maxrss_KiB` 是已退出子进程的峰值口径，不能与父进程平均 RSS 相加。T 的 CPU 在两种工况都高于 P。T 每次约 1.21–1.23 秒，包含 top 等待的 1 秒，不能当作纯 CPU 耗时。

| 工况 | A 整机忙碌 % | B 整机忙碌 % | B Worker CPU % / RSS MiB | B Manager CPU % / RSS MiB | B 平均上报间隔 s |
| --- | ---: | ---: | ---: | ---: | ---: |
| 空载 | 2.134574 | 2.029157 | 0.259561 / 14.019531 | 0.177595 / 16.794783 | 2.041976 |
| HTTP | 4.154774 | 4.636871 | 0.169397 / 13.970927 | 0.226774 / 16.696615 | 2.049466 |

B 每种工况 180 帧。HTTP 由 A 的 19,579.386667 变为 B 的 18,916.476667 req/s，按两组均值计算变化约 −3.39%。三轮配对变化约 −3.44%、−4.71%、−1.94%。该工作负载跨 VM 和宿主机，不能与 11 月同机 veth 结果合并。P、T 采用简化采样，B 包含后端链路，三者不能直接排名。C 组的有效混合采集窗口**未找到运行记录**。

[原始窗口目录](raw/bench/) · [逐轮统计](analysis/rounds.csv) · [分组均值](analysis/groups.csv) · [配对变化](analysis/pairs.csv)。Mac 当时的中间汇总只有 3 组。这里用原脚本对 VM 保存的全部 24 组做离线复算，重建派生表，未追加采样。内核日志只摘取采集模块和 TC 状态行。

## 13:52:57–13:55:18 的独立负载验证

`python3 scripts/validate.py orig` 与 `python3 scripts/validate.py B` 的参数见[历史脚本](historical/validate.py.txt)、[原版命令记录](raw/monitor/validate-orig.log)与[修复版命令记录](raw/monitor/validate-B.log)。两次均用 procfs、回环 55051、2 秒上报。参考采样循环休眠 50 ms，取时间最近的计数器，用相邻单调时刻差换算速率。窗口需完整落在负载平台内，详见 [check-metrics.py](scripts/check-metrics.py)。

| 输入 | B 的稳定窗口均值 | 参考 |
| --- | ---: | ---: |
| `taskset -c 3 stress -c 1 -t 12`，5 个窗口 | 整机 18.01049%，CPU 3 为 100% | /proc/stat 18.02358%，CPU 3 为 100% |
| `bytearray(1024**3)` 保持 10 秒，3 个窗口 | 使用率 44.58784% | MemAvailable 差算 44.58785% |
| `iperf3 -c 192.0.2.20 -p 45221 -J -t 10 -b 50M`，3 个窗口 | 6,509,904.5 B/s | 网卡计数 6,505,816.67841 B/s，iperf3 整段接收 49.960215 Mbit/s |
| 同上加 `-R`，3 个窗口 | 6,515,778 B/s | 网卡计数 6,511,380.9119 B/s，iperf3 整段接收 50.111800 Mbit/s |
| fio 64 MiB、direct、psync、4 KiB 随机读，10 秒限 2,000 IOPS，4 个窗口 | 1,999.32548 IOPS | diskstats 1,999.53651，fio 1,999.90001 IOPS |

[原版统计](raw/monitor/validate-orig/metrics.json)与[B 统计](raw/monitor/validate-B/metrics.json)来自各自同目录的 Worker、工具、五表和参考 CSV。内存命令本身无标准输出。`load_KiB` 只取外层启动进程，不能当作分配 1 GiB 的 Python 进程树 RSS。B 的 35 个原始快照中首帧没有 CPU 差分，[Worker 日志](raw/monitor/validate-B/worker.log)记录跳过，写入 34 条。orig 的 35 帧均入库。

## 已发生的问题及复测

13:50:01–13:51:59，隔离测试程序通过 `python3 scripts/rpc.py` 向本机 55051 发请求。输入、执行次序、原始回执和 SQL 行分别在 [fault-orig.log](raw/monitor/fault-orig.log) 和 [fault-fixed.log](raw/monitor/fault-fixed.log)，另附[原版 Manager](raw/monitor/orig/manager.log)、[修改版 Manager](raw/monitor/fixed/manager.log)与[修改内容](patches/monitor.patch)。

1. 将 `cpu0=2 cpu=42 cpu3=99` 按两种顺序提交。原版主表先后写入 2 和 42。改为按名称查找整机 `cpu` 后，ID 6、7 都写入 42。
2. 暂停实验数据库，发送 `cpu=45`。原版写库失败仍回 OK，最新评分得到空统计。修改版写入和查询均返回 UNAVAILABLE。恢复后发送 `cpu=33`，回执 OK，ID 9 写入 33。故障时内存 get 仍可能返回数据，不能用它证明已落库。
3. 13:48:50 的[无权限日志](raw/monitor/no-priv.log)和 13:58:19 的[再次检查](raw/monitor/fallback.log)均显示 eBPF 加载被拒，网络回退到 /proc/net/dev。首次完整命令未保存，后一次命令见[构建与回退摘录](historical/build-and-fallback.txt)。后一次上报还遇到 Manager 连接失败。只证明回退路径被触发，没有证据表明该环境中 TC 已挂接。

离线复核用 `python3 -B scripts/analyze.py` 和 `python3 -B scripts/check-metrics.py`。前者也会为各轮生成逐秒表和采样表。后者将查找的主机前缀同步替换为 `monitor-vm_`，公式未变。
