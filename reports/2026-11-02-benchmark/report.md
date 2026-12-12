# 11 月 2 日采集方式和业务开销

2026-11-02 11:11:30–11:26:00，取 12 个正式窗口的最早起点和最晚终点。[环境](results/environment.json)为 Ubuntu ARM64、6 vCPU、内核 7.0.0-38-generic、约 12 GiB、GCC 13 Release、MySQL 8.0.46。原目录 `benchmark/`。[上游版本](results/original-commit.txt)为 `ccd4f05261c7116058d0a479e3c7570825ae8580`，实际测量包含[本地修改](vm-measured.patch)。[测量时二进制哈希](results/measured-binaries.sha256)与[随后运行版](results/runtime-binaries.sha256)分列，没有对应全部改动的独立提交。

## 历史输入

当时从项目根执行 `sudo python3 benchmark/run.py`。Nginx 绑 CPU 0，客户端绑 CPU 1，经过 veth 请求 1 KiB 静态文件。MySQL 四组均在运行。负载、采样和服务命令如下，地址已替换。

```bash
taskset -c 0 nginx -c "$HOME/jianli/monitor_system/benchmark/nginx.conf"
ip netns exec monitorbench taskset -c 1 wrk -t1 -c32 --latency -d12s http://192.0.2.31:18080/payload
ip netns exec monitorbench taskset -c 1 wrk -t1 -c32 --latency -d60s http://192.0.2.31:18080/payload
mpstat -P ALL 1 60
pidstat -h -u -r -d -p "$PIDS" 1 60
```

关闭组不启用 Worker、Manager 或采集模块。其他组用 `build/manager/manager 127.0.0.1:50051`。全 procfs 组用 `MONITOR_PROCFS=1 build/worker/worker 127.0.0.1:50051 10`。模块组加载 cpu_stat_collector、softirq_collector，以 mmap 读取 CPU 和软中断，网络仍读 procfs。混合组改用 `build-ebpf/worker/worker 127.0.0.1:50051 10`，网卡用 TC eBPF。三轮的顺序见[进度](results/progress.log)。

## 数据和结论

| 方案 | 采集均值 µs | Worker 单核 CPU / RSS MiB | Manager 单核 CPU / RSS MiB | 吞吐 req/s | 轮次 P99 均值 ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| 关闭 | — | — | — | 116,889 | 0.455 |
| procfs | 248.4 | 0.061% / 13.33 | 0.200% / 20.76 | 114,153 | 0.614 |
| 模块、procfs 网络 | 808.1 | 0.061% / 13.31 | 0.206% / 20.74 | 114,410 | 0.593 |
| 模块、TC 网络 | 728.3 | 0.061% / 13.91 | 0.206% / 20.83 | 113,127 | 0.505 |

三组吞吐均值分别变化 −2.34%、−2.12%、−3.22%。每种采集方式 18 次正式上报，合计 [54/54 成功、五表新增 698 行](results/validation.txt)。第三轮混合组只有 8 条网卡行，其他开启轮通常有 12 条。各组设备行数和写库量有所不同。模块每次读仍要打开、映射、解除映射和关闭。进程 CPU 不能覆盖全部内核成本。该对照只支持同机短时观察，未找到同一 CPU 指标分别用三种技术等价实现的运行记录。

[原报告表格](measurements.md) · [原统计文件](results/analysis.json) · [第一轮混合组证据](results/r1-hybrid/)。每轮 `metadata.json` 保存起止时间、PID、五表前后计数和预热日志偏移。`resources.json` 是进程计数器，`wrk.txt` 保留原分位数。`published-offsets.json` 按脱敏后字节长度重算预热边界，原始偏移不变。

## 磁盘明细 SQL 错误

11:09 左右在同机先做两秒上报试跑。历史终端命令为 `timeout 14s build/manager/manager 127.0.0.1:50051`，间隔 1 秒后执行 `sudo timeout -s TERM 12s build-ebpf/worker/worker 127.0.0.1:50051 2`。[Manager 原日志](results/monitor-manager-smoke.log)记录 `reads, writes` 附近的 SQL 语法错误。[测量补丁](vm-measured.patch)给列名加反引号并输出 INSERT 错误。[重新构建](results/build.log)后，正式窗口没有 MYSQL_ERROR，磁盘行数可由各轮前后计数验证。[早期 Worker 日志](results/monitor-worker-smoke.log)还记录连接失败，未单独确认原因。

性能测量之后的[运行版补丁](vm-runtime.patch)另将 procfs 网络速率统一成 B/s。[后续输出](results/runtime-procfs-smoke.log)与[查询结果](results/query-verification.txt)单独保留。不可将这次单位修改算入前面的计时。

离线运行 `python3 -B analyze.py`。将私有 pcap 输入换为逐包长度 CSV，并读取发布版偏移。重算的每轮及汇总数值均与历史 JSON 一致。
