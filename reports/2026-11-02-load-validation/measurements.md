# 历史报告摘录

[测试条件、版本及证据说明](report.md) · [原统计值](results/analysis.json)

## CPU 验证

| 场景 | Worker 整机 CPU | mpstat 整机 CPU | Worker CPU 0 | mpstat CPU 0 |
|---|---:|---:|---:|---:|
| 空载基线 | 0.56% | 0.57% | 0.68% | 0.74% |
| 单核 CPU | 16.86% | 16.87% | 100.00% | 100.00% |
| 六核 CPU | 99.97% | 99.99% | 100.00% | 100.00% |

单核绑定 CPU 0 后，该核达到 100%，整机约为六核容量的 1/6；六个 stress 进程将整机 CPU 推到约 100%。

## 内存验证

申请并访问 2 GiB 后，负载进程及子进程总 RSS 为 **2050.2 MiB**。系统 MemAvailable 从基线 **10114.3 MiB** 下降到 **8067.8 MiB**，减少 **2046.5 MiB**。Worker 上报可用内存为 **8067.8 MiB**，used_percent 从 **15.15%** 升至 **32.32%**。

内存负载也会消耗一个 CPU 核心。该阶段配置内存阈值为 25%，实际查询返回 MEM_HIGH；默认 90% 阈值的查询结果单独保留。

## 磁盘验证

对象为整个 vda，避免把磁盘与其分区重复相加。

| 负载 | 指标 | Worker | iostat 对齐窗口 |
|---|---|---:|---:|
| 顺序写 | 吞吐 | 64.29 MiB/s | 64.28 MiB/s |
| 顺序写 | IOPS | 540.0 | 539.0 |
| 顺序写 | await | 0.256 ms | 0.255 ms |
| 顺序写 | util | 8.50% | 8.45% |
| 随机读 | 吞吐 | 342.32 MiB/s | 342.16 MiB/s |
| 随机读 | IOPS | 87,634.6 | 87,593.8 |
| 随机读 | await | 0.266 ms | 0.265 ms |
| 随机读 | util | 82.50% | 82.47% |

fio 自身作业统计如下。

- 顺序写：64.00 MiB/s，512 IOPS，作业完成延迟 0.196 ms，错误数 0。
- 随机读：340.69 MiB/s，87,216 IOPS，作业完成延迟 0.362 ms，错误数 0。

设备层统计还包括 Manager/MySQL 等进程的 I/O；fio 的作业完成延迟包含的处理阶段也与设备 await 不同。对齐的 /proc/diskstats 参考值显示，顺序写吞吐差约 0.015%，随机读 IOPS 差约 0.110%。

## 网络验证

| 方向 | iperf3 对齐窗口载荷速率 | Worker TC 速率 | 差值 | 网卡 sysfs 计数速率 |
|---|---:|---:|---:|---:|
| 网络发送 | 100.00 Mbit/s | 100.26 Mbit/s | 0.26% | 103.72 Mbit/s |
| 网络接收 | 99.97 Mbit/s | 100.17 Mbit/s | 0.20% | 103.79 Mbit/s |

iperf3 统计应用载荷，TC 统计 skb 长度，网卡统计还受协议头和分段处理影响；三种计数口径分别保留。原始发送、接收端结果和每秒区间见对应 load-output.json。

## Manager、数据库和查询闭环

| 场景 | 健康评分均值 | 历史记录数 | 默认异常查询 | 测试阈值异常查询 |
|---|---:|---:|---|---|
| 空载基线 | 94.75 | 5 | RATE_SPIKE | RATE_SPIKE |
| 单核 CPU | 88.30 | 6 | RATE_SPIKE | RATE_SPIKE |
| 六核 CPU | 55.14 | 6 | CPU_HIGH, RATE_SPIKE | CPU_HIGH, RATE_SPIKE |
| 2 GiB 内存 | 80.24 | 6 | RATE_SPIKE | MEM_HIGH, RATE_SPIKE |
| 顺序写 | 91.65 | 6 | RATE_SPIKE | RATE_SPIKE |
| 随机读 | 77.89 | 6 | DISK_HIGH, RATE_SPIKE | DISK_HIGH, RATE_SPIKE |
| 网络发送 | 87.87 | 6 | RATE_SPIKE | RATE_SPIKE |
| 网络接收 | 93.88 | 6 | 无 | 无 |
| 负载卸载后 | 94.84 | 4 | 无 | 无 |

默认异常阈值：CPU 80%、内存 90%、磁盘 85%、变化率 50%。测试阈值：CPU 80%、内存 25%、磁盘 50%、变化率 50%。实际通过 gRPC QueryPerformance、QueryNetDetail、QueryDiskDetail、QueryMemDetail、QuerySoftIrqDetail、QueryLatestScore 和 QueryAnomaly 查询；每个阶段完整响应已保存。

六核满载返回 CPU_HIGH，随机读阶段返回 DISK_HIGH，内存阶段在配置的 25% 阈值下返回 MEM_HIGH；卸载负载后 CPU、内存和磁盘指标回落。评分中的 load average 随时间衰减，所以评分恢复带有滞后。
