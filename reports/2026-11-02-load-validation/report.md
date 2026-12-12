# 11 月 2 日九阶段受控负载

2026-11-02 14:37:38–14:47:48，来自 `load-validation/`。[环境](results/environment.json)记录 Ubuntu ARM64 VM、6 vCPU、内核 7.0.0-38-generic、ext4。Worker 使用内核模块采集 CPU 和软中断，TC eBPF 统计网络，每 10 秒上报同机 Manager 和 MySQL。Mac 提供 iperf3 对端。测量有[三个二进制的哈希](results/binaries.sha256)、[源码差异](load-validation.patch)和[构建记录](results/build.log)。无法确定该次完整测试版本，不能直接用上午基准或当前 HEAD 代替。

历史入口为 `sudo python3 load-validation/run.py`。基线、恢复各 45 秒，其余七段各观察 60 秒，施压工具设 62 秒。完整参数与各段起止时间在 [phases.json](results/phases.json)。`mpstat -P ALL 1 60`、`iostat -x -y -o JSON 1 60`、`vmstat -w 1 60`、`pidstat -u -r -p "$PIDS" 1 60` 与 1 Hz 系统计数器同时记录。统计仅取前一帧在阶段开始 12 秒之后、后一帧仍在本阶段的区间。

| 历史输入及原始输出 | Worker | 同期读数 |
| --- | --- | --- |
| [taskset -c 0 stress --cpu 1 --timeout 62s](results/cpu-one/) | 整机 16.86%，CPU 0 为 100% | mpstat 16.87%，CPU 0 为 100% |
| [stress --cpu 6 --timeout 62s](results/cpu-all/) | 整机 99.97% | mpstat 99.99% |
| [taskset -c 2 stress --vm 1 --vm-bytes 2G --vm-keep --timeout 62s](results/memory-2GiB/) | 可用 8067.8 MiB，使用率 32.32% | /proc/meminfo 可用 8067.8 MiB，负载树 RSS 2050.2 MiB |
| [fio 顺序写](results/disk-seqwrite/) | 64.29 MiB/s | iostat 64.28 MiB/s，fio 作业 64.00 MiB/s |
| [fio 随机读](results/disk-randread/) | 87,634.6 IOPS | iostat 87,593.8，diskstats 87,538.5920，fio 87,215.625554 IOPS |
| [iperf3 发送](results/network-tx-100M/) | TC 100.26 Mbit/s | 对齐载荷 100.00，网卡 103.72 Mbit/s |
| [iperf3 接收](results/network-rx-100M/) | TC 100.17 Mbit/s | 对齐载荷 99.97，网卡 103.79 Mbit/s |

fio 使用专用 512 MiB 文件，`--ioengine=libaio --direct=1 --iodepth=32 --numjobs=1 --time_based --runtime=62`，写入 `--rw=write --bs=128k --rate=64M`，读取 `--rw=randread --bs=4k`。只看整盘 vda。`iperf3 -c 192.0.2.20 -p 15201 -t 62 -b 100M -i 1 -J`，接收加 `-R`。100M 是目标值。应用载荷、TC 报文、网卡字节各有口径，不能直接互换。

### 磁盘字段修正与验证

[差异](load-validation.patch)显示旧实现跳过读写合并字段，后续值错位。更改按 diskstats 实际顺序解析，时间改用 steady_clock，并增加 Worker JSON 导出。修复前用同一输入的完整数值对照**未找到运行记录**。修正后随机读相对对齐计数器差 0.109685%，顺序写吞吐差 0.014657%。这两个误差使用 diskstats，不能用 iostat 的显示值重算。

[原表及告警](measurements.md) · [逐帧上报](results/worker.jsonl) · [精确统计](results/analysis.json) · [验证输出](results/verification.txt)。满载触发 CPU_HIGH，随机读触发 DISK_HIGH。内存测试阈值 25% 下触发 MEM_HIGH，默认阈值 90% 未触发。每段保存 `phase.json`、`reference.json`、`aligned-windows.json`、工具输出和 `Query*.json`。离线依次执行 `python3 -B analyze.py`、`python3 -B verify.py`。
