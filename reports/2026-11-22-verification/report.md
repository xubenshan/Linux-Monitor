# 11 月 22 日负载验证与查询连接修复

2026-11-22 13:23:28–13:31:48，来自 `verification-2026-11-22/`。[环境](results/environment.json)为 Ubuntu ARM64、内核 7.0.0-43-generic、6 vCPU、ext4。Worker 以 10 秒配置使用 CPU 和软中断模块、TC 网络采集，同机 Manager 写入 MySQL，Mac 作 iperf3 对端。[服务状态](results/services.txt)和[重编译日志](results/repair-build.log)可定位运行程序。**测试期间 Manager 被替换，修复前后均无独立提交号，无法确定完整测试版本。**

## 负载与读数

当时执行 `sudo python3 verification-2026-11-22/run.py`。[全部参数和阶段时间](results/phases.json)包含基线、7 段负载及恢复。每秒采集系统计数器并运行 `mpstat -P ALL`、`free -b -s 1`、`iostat -x -y -o JSON`、`vmstat -w`、`pidstat -u -r`。分析使用同一阶段内、前一帧晚于起点 12 秒或恰在该时刻的完整差分区间，排除没有 CPU 差分基础的启动帧。有效窗口数见[统计文件](results/analysis.json)。

| 阶段与原始记录 | Worker | 参考值与口径 |
| --- | --- | --- |
| [taskset -c 0-3 stress --cpu 4 --timeout 62s](results/cpu-four/) | 整机 68.68%，CPU 0 为 100% | mpstat 68.70%，CPU 0 为 100%。用户态 68.235384% 对 68.254435% |
| [taskset -c 4 stress --vm 1 --vm-bytes 2G --vm-keep --timeout 62s](results/memory-2GiB/) | 可用 5531.9440 MiB，使用率 53.5896% | 系统计数器 5531.8776 MiB、53.5902%，负载进程树 RSS 2050.21484375 MiB |
| [stress --io 4 --timeout 32s](results/sync-io/) | 整机 27.2398567% | 对齐计数器 27.2784677%，只有 1 个有效窗口，异常查询出现 DISK_HIGH |
| [fio 顺序写](results/disk-seqwrite/) | 64.56 MiB/s | iostat 64.55 MiB/s，fio 作业 67,107,436 B/s |
| [fio 随机读](results/disk-randread/) | 66,774.7904 IOPS | iostat 约 66,729，diskstats 66,686.6880，fio 作业 68,053.615881 IOPS |
| [iperf3 发送](results/network-tx-100M/) | TC 100.23425 Mbit/s | 对齐载荷 99.99633，整段接收 100.01457，网卡 103.70853 Mbit/s |
| [iperf3 反向接收](results/network-rx-100M/) | TC 100.17213 Mbit/s | 对齐载荷 99.99669，整段接收 100.01407，网卡 103.79032 Mbit/s |
| [恢复](results/recovery/) | 整机 CPU 2.12% | mpstat 2.07%，只有 1 个有效窗口 |

- CPU 忙碌占比扣除 idle 和 iowait。[CPU 分项](results/cpu-state-validation.json)来自 /proc/stat 差分。[内存阶段 free](results/memory-2GiB/free.txt)为 `free -b -s 1 -c 60` 的 60 组输出，available 首尾为 7,537,733,632 和 5,799,657,472 B。统计表使用 `reference.json` 对齐的 MemAvailable。不能把 free 的首尾值直接当作窗口均值。该轮没有单独测 free 进程资源。
- fio 访问 512 MiB 文件，`--ioengine=libaio --direct=1 --iodepth=32 --numjobs=1 --time_based --runtime=47`，写 `--rw=write --bs=128k --rate=64M`，读 `--rw=randread --bs=4k`。随机读仅 2 个对齐窗口，0.132114% 是相对 diskstats 的差异。设备 vda 还包含其他进程的 I/O。
- `iperf3 -c 192.0.2.20 -p 15203 -t 47 -b 100M -i 1 -J`，接收加 `-R`。目标速率为 100 Mbit/s，实际各层读数分列。按时间重叠加权的区间值与整段末尾统计分开。
- [原报告表格与告警](measurements.md)保留当时的显示精度。配置阈值为 CPU 60%、内存 46.668429776766665%、磁盘 50%，默认和配置阈值查询分别保存。

## 查询连接断开，写入仍在继续

1. 13:24:03，PID 1013490 的 [Manager 服务日志](results/manager-query.log)先报告连接因长时间空闲被服务端断开，后续出现 `Lost connection to MySQL server during query`，同期仍有写库成功信息。该文件来自 `journalctl -u monitor-manager` 的 13:13–13:33 相关行，涵盖写入、错误、重启和重连。最初的空查询响应原件未找到，现存 JSON 不能充当修复前的响应。
2. [补丁](mysql-query-reconnect.patch)将查询前的连接检查、重建连接和失败处理加入 QueryManager。13:27:46 服务重启，Manager 更换为 PID 1480905。写库和查询要分别验证。
3. [当时的检查脚本](historical/reconnect-check.py.txt)先调用 QueryLatestScore，断开空闲的测试查询连接后再调用。连接 ID 5836，前后均返回 1 台服务器，[结果](results/reconnect-check.json)为 `pass=true`。13:28:13 服务日志记录 `MySQL read connection reconnected`。
4. 测量结束后执行 `sudo python3 verification-2026-11-22/requery.py`，[补查逻辑](historical/requery.py.txt)按原阶段边界重新查询。各段 `Query*.json` 为现存结果，不能推断故障期间查询始终可用。原始 [Worker 快照](results/worker.jsonl)及[验证输出](results/verification.txt)独立保留。

离线按顺序运行 `python3 -B analyze.py`、`python3 -B verify.py`。两个脚本只读归档数据并重建统计文件，不会操作 MySQL。
