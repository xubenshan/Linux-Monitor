# 11 月 22 日开启与关闭监控的配对复测

2026-11-22 15:43:15 开始，末轮服务日志至 15:48:43，精确结束时刻未单独保存。原始目录为 VM 的 `$HOME/monitoring-overhead-2026-11-22`，数据与 Mac 留存副本核对一致。实验调用 `$HOME/jianli/monitor_system` 中已有服务。[环境和服务配置](results/environment.json)为 6 vCPU、ARM64 Ubuntu、内核 7.0.0-43-generic、MemTotal 12,205,704 KiB、MySQL 8.0.46。配置可确认服务路径，**未记录代码提交或二进制哈希，无法确定测试版本**。

历史入口 `python3 run.py`，中断后 `python3 run.py --resume`。Nginx 固定 CPU 0，静态响应 1 KiB。wrk 通过 veth 施压，预热 8 秒、正式 40 秒，预热命令将下方 `-d40s` 改为 `-d8s`。

```bash
ip netns exec monitorbench2211 taskset -c 1 wrk -t1 -c32 --latency -d40s http://192.0.2.41:18081/payload
```

关闭组停 Worker、Manager 和内核模块，开启组按服务配置加载 CPU 与软中断模块、启用 TC eBPF，Worker 配置每 10 秒上报。两组均运行 MySQL。顺序为关→开、开→关、关→开。每秒记录 /proc/stat、/proc/PID/stat、RSS 和进程 I/O。样本边界从单调时钟取得。进程 CPU 以单核为 100%，整机排除 idle 和 iowait。

| 三轮均值 | 关闭 | 开启 |
| --- | ---: | ---: |
| 吞吐 req/s | 110,689 | 106,225 |
| 平均延迟 ms | 0.291 | 0.302 |
| 各轮 P99 的均值 ms | 0.589 | 0.600 |
| 整机忙碌占比 | 29.17% | 29.26% |

开启组 Worker、Manager 的平均 CPU 分别为 0.067%、0.225%，RSS 为 14.07、20.69 MiB。各轮吞吐变化 −2.07%、−5.14%、−4.75%，两组吞吐均值相差 −4.03%。首轮的 P99 反而下降，三轮均值上升 0.011 ms。共写入 12 条主表记录。样本量和运行时间有限，进程 CPU 不含全部内核工作，结果只适用于本机闭环负载。

### 第 2 轮开启组的中断

[原始进度日志](results/progress.log)有两次 START r2-on。第一次立即检查 TC，`assert "bpf" in filters` 失败，没有完整测量结果。[修改后的检查逻辑](tc-wait.txt)每 0.2 秒轮询，限时 8 秒。恢复后保存了 [ingress](results/r2-on/tc-ingress.txt)、[egress](results/r2-on/tc-egress.txt)、[资源](results/r2-on/samples.json)及 [wrk](results/r2-on/wrk.txt) 原始结果，吞吐 107442.80 req/s。未完成的尝试没有计入均值。[收尾记录](results/service-restoration.json)显示服务已恢复。

[逐轮结果及原报告](measurements.md) · [原始统计 JSON](results/analysis.json) · [全部轮次](results/)。离线执行 `python3 -B analyze.py`。脚本改从 `packet-lengths.csv` 汇总报文数和字节，复算结果与原统计一致。
