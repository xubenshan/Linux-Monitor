# 复算和复测

## 仅复算已发布结果

从当前报告目录执行 `python3 -B analyze.py`。仅用标准库，不连接数据库，不启动负载，不需要 sudo。脚本根据 CSV 重建 results，调用方请启用默认断言。原环境 Python 3.12、Linux、GCC 13、6 个连续在线 CPU 0–5。不要将源目录里的历史数据覆盖为新结果。

- [raw/runs.csv](raw/runs.csv) 每行对应一个独立子进程。group 在 micro 中为轮号，在 period 中为周期秒数。file 是同目录下 CSV 的文件名前缀。计时和进程 CPU 原始值均为 ns。C 的 setup 和 teardown 含映射生命周期，另于稳定期计时。
- `*-micro-*.csv` 记录逐次耗时和摘要。每轮第一个读数与本轮预热的最后一次对比，散列变化只表示观测值变化。各轮之间不拼接判重。`*-split-B.csv` 单独测量两个设备各阶段，包含额外打点成本。
- `*-p{周期}-{方法}.csv` 的 seq 0 是基准。对应 `*-counters.csv` 每个序号六行，每核十个 CPU 时间计数和十个软中断累计计数。CPU 时间单位见报告。统计脚本复算散列，并对每核检查非空、计数倒退、时间差及有效区间。无效区间的 CPU 指标留空。
- `*-rss.csv` 来自旁路进程读取的 smaps_rollup，每秒一次。测试进程本身的累计 CPU 时钟包含睡眠唤醒、测时和缓存样本，排除结果落盘。分组统计见 [period.csv](results/period.csv)。其中 mean_us 保留所有实际读取耗时，valid_mean_us 仅用有效区间。
- `*-mpstat.csv` 从同窗口的 mpstat JSON 抽取整机各列和时间，去除主机名。micro 的 4 秒读数仅用于检查工况。`*-callbacks.csv` 的 start_ns 取自 BPF 单调时钟，elapsed_ns 为到期入口与出口之间经过的时间。只计完整落入独立观察窗口的回调。
- [logs/run.log](logs/run.log) 记录执行顺序、PID 和单调时间。[logs/modules.log](logs/modules.log) 保留跟踪警告和生命周期，隐藏内核地址。启动前的 sudo 非交互检查和旧模块版本分别见 [sudo-check.log](logs/sudo-check.log)、[environment.txt](logs/environment.txt)。

## 在同类六核测试机复测

以下步骤会加载当前仓库的两个外部模块。应先审阅源码，使用允许加载模块的测试虚拟机。模块加载会在本次内核启动中留下 taint 记录。脚本要求两个模块初始均未加载，之后只卸载自己加载的模块。不会替换系统模块、修改 Worker 或启动 eBPF 网络采集。定时回调跟踪依赖本机 bpftrace 和内核 tracepoint。

从仓库根目录创建一个全新的平级目录，保证相对路径仍指向 worker。安装依赖不在脚本范围内。需要匹配内核的 headers、make、g++、Python、stress、mpstat、taskset、setfacl、bpftrace 和 sudo。

```bash
src=reports/2026-12-13-cpu-softirq
dst=reports/retest-$(date +%Y%m%d-%H%M%S)
mkdir "$dst" && cp "$src"/*.{cpp,sh,py} "$src"/.gitignore "$dst"/
cd "$dst"
bash prepare.sh
bash build.sh
bash enable.sh
```

保持第一个终端打开。看到 ready 后，在第二个终端进入同一新目录，执行以下命令。不要在已有结果目录中重跑。原始测试在模块加载后另做过约 4 秒跟踪试跑和每种方案 20 次读取检查，这些数据均未纳入正式窗口。

```bash
(
  set -e
  trap 'touch .work/stop' EXIT
  python3 -Bu run.py >logs/run.log 2>&1
  python3 -B analyze.py
)
g++ -std=c++17 -O3 clock.cpp -o .work/clock
taskset -c 1 .work/clock >raw/clock.csv
```

第一个终端会上报两个 unloaded。再执行 `lsmod | grep -E '^(cpu_stat_collector|softirq_collector) '` 核对状态。模块脚本还设有 30 分钟超时。如果中断，确保所有采样进程退出后触发 `touch .work/stop`。不直接发布 .work 里的跟踪原件、内核地址、主机名和构建产物。
