# 11 月 21 日采集、落库和查询

2026-11-21 21:11:49–21:15:40，原目录 `visual-run-2026-11-21/`。[环境](raw/environment.txt)为 ARM64 Ubuntu VM，6 vCPU、约 12 GiB、内核 7.0.0-43-generic。保留了[模块构建](raw/kmod-build.txt)、[项目构建](raw/build.txt)和[启动状态](raw/services.txt)，未保存能唯一定位源码的提交或哈希，**无法确定测试版本**。本机内核模块和 eBPF Worker 以 10 秒配置上报 Manager，经 MySQL 持久化。

当时执行 `sudo python3 visual-run-2026-11-21/run.py`。[meta.json](raw/meta.json)保留每阶段的命令、起止时间和五张表计数。基线和恢复各约 36 秒。表中 CPU 和内存为该阶段按查询记录时间划分的峰值，未做相邻采集区间的误差配对。

| 施压命令与输出 | 观察 |
| --- | --- |
| [stress --cpu 6 --timeout 45s](raw/load-1.txt) | 整机 CPU 最高 99.9982%，最低健康分 48.3302，异常查询有 CPU_HIGH |
| [stress --vm 1 --vm-bytes 1G --vm-keep --timeout 40s](raw/load-2.txt) | 内存使用率最高 44.4559%，基线最高 35.6502% |
| [fio --rw=write --bs=128k --direct=1 --ioengine=libaio --iodepth=8 --rate=32M --time_based --runtime=35](raw/load-3.txt) | 256 MiB 专用文件，fio 作业 `bw_bytes=33551556` |
| [iperf3 -c 192.0.2.20 -p 15202 -t 35 -b 50M](raw/load-4.txt) | 接收端 `sum_received.bits_per_second=50000454.09937828` |

[逐帧消息](raw/worker.jsonl) · [现场采样](raw/live.jsonl) · [Worker 日志](raw/worker-journal.txt) · [Manager 日志](raw/manager-journal.txt) · [数据库末行](raw/database-last-rows.tsv) · [九项查询及原始文件](raw/) · [当时的校验结果](raw/verification.txt)。

主表、网络、内存分别增加 22 行，磁盘增加 66 行，软中断增加 132 行。九个查询接口均返回非空结果。Manager 日志未发现 MYSQL_ERROR。[QueryPerformance](raw/QueryPerformance.json) 返回 23 条，最早一条为 21:11:49，早于首阶段的精确开始时刻 21:11:49.911。[离线分段表](phase-summary.csv)只归入 22 条。数据库时间精度为秒，不能仅凭时间认定该边界行的来源。

离线运行 `python3 -B summarize.py`。这是归档时新增的统计脚本，复核原有检查并按起止时间分组。此次记录能验证流程和负载响应，未找到该轮逐秒 top 对照或独立的采集器资源开销记录。
