# 历史报告摘录

[测试条件、版本及证据说明](report.md) · [原统计值](results/analysis.json)

## 验证结果

| 项目 | Worker | 对照结果 |
|---|---:|---:|
| 四核负载整机 CPU | 68.68% | mpstat 68.70% |
| 四核负载 CPU 0 | 100.00% | mpstat 100.00% |
| 内存可用量 | 5531.9 MiB | 系统 5531.9 MiB |
| 内存负载进程 RSS | 2050.2 MiB | 申请并持续访问 2 GiB |
| fio 顺序写吞吐 | 64.56 MiB/s | iostat 64.55 MiB/s |
| fio 随机读 IOPS | 66,775 | iostat 66,729 |
| fio 随机读 await | 0.307 ms | iostat 0.306 ms |
| 网络发送 | 100.23 Mbit/s | iperf3 100.00 Mbit/s |
| 网络接收 | 100.17 Mbit/s | iperf3 100.00 Mbit/s |
| 卸载后 CPU | 2.12% | mpstat 2.07% |

内存使用率由基线 36.46% 升到 53.59%，系统可用内存下降 2041.6 MiB。

## 上报与查询验证

| 阶段 | 历史记录 | 平均健康分 | 默认异常 | 配置阈值异常 |
|---|---:|---:|---|---|
| 空载基线 | 3 | 87.66 | 无 | 无 |
| 四核 CPU 负载 | 6 | 61.44 | RATE_SPIKE | CPU_HIGH, RATE_SPIKE |
| 2 GiB 内存 | 6 | 73.36 | RATE_SPIKE | MEM_HIGH, RATE_SPIKE |
| stress 同步 I/O | 3 | 61.77 | DISK_HIGH, RATE_SPIKE | DISK_HIGH, RATE_SPIKE |
| fio 顺序写 | 5 | 76.71 | RATE_SPIKE | RATE_SPIKE |
| fio 随机读 | 5 | 68.71 | DISK_HIGH, RATE_SPIKE | DISK_HIGH, RATE_SPIKE |
| 网络发送 | 5 | 80.48 | RATE_SPIKE | RATE_SPIKE |
| 网络接收 | 5 | 86.75 | RATE_SPIKE | RATE_SPIKE |
| 卸载恢复 | 3 | 87.47 | 无 | 无 |

默认阈值使用项目配置。测试阈值设为 CPU 60%、内存 46.67%（测试前使用率加 10 个百分点）、磁盘 50%，对应 QueryAnomaly-configured.json。所有 Query*.json 均为本次 gRPC 的实际返回值。
