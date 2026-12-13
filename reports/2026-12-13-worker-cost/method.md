# 复测方法与证据边界

## 版本与运行环境

- 测试对象是 Git 提交 [8823b5a](https://github.com/xubenshan/Linux-Monitor/commit/8823b5ad8e632ea5d9f88a9ded805ace8a43a06a) 的[正式 Worker](../../worker/src/rpc/monitor_pusher.cpp)、[CPU 模块 1.1](../../worker/src/kmod/cpu_stat_collector.c) 和[软中断模块 1.0](../../worker/src/kmod/softirq_collector.c)。没有修改业务代码。独立构建采用 Release、关闭 eBPF 和 Manager。构建时出现 GCC 包修订版本和 pahole 警告，缺少 vmlinux，跳过 BTF。已通过模块 build ID 及实际加载核对。
- [环境记录](logs/environment.log)为 Ubuntu 24.04.5 LTS、Linux 7.0.0-44-generic、ARM64、6 个在线 vCPU、4 KiB 页。另附[构建日志](logs/build.log)、[本次二进制摘要](logs/build.sha256)、[模块状态](logs/modules.log)和[结束状态](logs/after.log)。
- 两条路径使用同一个 Worker 文件。A 设置 MONITOR_PROCFS=1，C 移除该变量，CPU、软中断各复用一份映射。其余监控项、程序自带输出、序列化和同步 gRPC 调用保持一致，关闭额外的 JSON 验证文件。每个 Worker 均连接本机独立端口上的测试接收端，接收端保留归纳后的指标并应答，不连接数据库。接收端、采样脚本和压力程序的 CPU、内存不计入 Worker。
- 空闲表示不主动加压。负载使用 taskset -c 3-5 stress --cpu 3，固定三个核运行 CPU 负载，Worker 不绑核。每个负载窗口开始前给压力进程 3 秒启动时间。前台和内核跟踪分时执行，避免 bpftrace 引入的其他定时器跟踪成本落在 Worker 窗口。

## 正式 Worker 采样

[worker.py](worker.py)在每一轮同时运行六个 Worker，覆盖 A/C × 1/2/10 秒，进程间隔约 140 ms 错峰启动。两条路径面对相近的 VM 负载。第 1、3 轮每对先启动 A，第 2、4 轮先启动 C。后两轮反转周期顺序。实际部署的单个 Worker 与这里的并发进程在调度和共享库分摊上可能有差异，尤其不能把这里的 PSS 当作单进程独占内存。

- 先做短时[冒烟验证](logs/smoke.log)，不计入正式数据。各轮的起点取首个 RPC 到达后 10.55 秒，避开 CPU 首帧基线并错开后续上报。每个进程连续测量 60 秒，以单调时钟每秒读取一次，有 1 个起点和 60 个区间。各轮重新启动 Worker。第 1、3 轮先空闲，第 2、4 轮先负载。
- [资源原始数据](raw/resources.csv)中的 cpu_ns 来自 Linux 的进程 CPU 时钟，动态时钟 ID 使用 MAKE_PROCESS_CPUCLOCK(pid, CPUCLOCK_SCHED) 编码，覆盖该进程所有线程。对每个进程用最终读数减起始读数，再除以实测单调时长。以微秒/秒表示时乘 10⁶，以单核百分比表示时乘 100。单核满载为 100%。用累计时钟避免按 100 Hz 进程 tick 量化细小差值。
- smaps_rollup 给出 RSS、PSS、Private_Clean 与 Private_Dirty。RSS 包含共享页全部驻留量，PSS 按映射方分摊，私有页取后两项之和。每轮用第 1–60 秒的读数计算算术平均和最大值。汇总表中均值为四轮等权均值，峰值取四轮最大值。[映射记录](raw/mappings.csv)来自预热和结束时的 smaps。
- [上报原始数据](raw/rpc.csv)保留预热帧，measured=1 才属于测量窗口。接收端要求汇总和 6 个核心的 CPU 百分比在 0–100 内、软中断核心集合完整，分析还核对 TIMER 汇总大于零。与 Worker 按顺序输出的 BENCH 行核对成功状态、上报数量和间隔。CPU 首帧没有差分值，保留但不计入统计。若缺少有效帧或出现失败，[日志](logs/worker.log)和 CSV 保留错误，分析会拒绝作为完整组。
- collect_us 来自程序原有的全量采集计时，serial_us 和 rpc_us 也来自 BENCH。这些是经过时间，包含等待。CPU 成本直接用进程时钟，不能再叠加这些分段时间。

### 缺帧时的配对规则

初始测试在全部八批完成后因一条不完整上报返回非零。原始资源观测和错误记录原样保留。[retry.py](retry.py)在不启用跟踪的情况下，按原工况和原顺序重跑出现问题的六进程批次，单独写入 [retry](raw/retry) 子目录。每个周期单独匹配 A 和 C。只有原配对不完整时才同时替换该周期的两侧，其他周期仍用首次记录。复测仍不完整则分析中止。这样无法用单侧补帧拼出性能数据，也避免按快慢挑选结果。

- [原始四轮资源](results/runs.csv)和[未换组预算](results/budget-initial.csv)保留包括不完整窗口在内的资源值。缺失的 CPU 忙碌率没有补零。
- [复测结果](results/retry.csv)、[最终配对](results/matched.csv)与[配对差值](results/paired.csv)可按场景、周期和轮次回查，batch 标明 initial 或 retry。结果中的 n 是测量窗口内的 RPC 数，valid 是指标完整数。

## 内核跟踪、异常与折算

[modules.sh](modules.sh)对两个模块分别定位 timer_callback，仅在跟踪窗口用 bpftrace 观察 hrtimer_expire_entry 和 hrtimer_expire_exit，按 CPU 和定时器标识配对。入口记录单调纳秒时钟，出口读取时钟后输出结果。跟踪器给出地址常量有符号与无符号比较的编译警告，详见[脱敏日志](logs/background.log)。检查两个独立类别的计数、调用间隔和异常值。发布数据不含内核地址。

[首轮](raw/windows.csv)空闲、负载各 90 秒。[复测](raw/windows-repeat.csv)在正式 Worker 结束后按负载、空闲、空闲、负载各 60 秒执行。两次跟踪都没有 Worker 读者，采样窗口按入口时间取左闭右开区间，回调本身含一次更新和 hrtimer_forward_now。入口之间偏离一秒超过 100 ms 的次数记录在 [timers.csv](results/timers.csv)，不会因此丢弃异常数据。

对每种工况独立计算以下指标。

1. 每窗后台成本为两种回调经过时间总和除以实测秒数。全样本值取所有窗口总耗时除以总时间，包含所有长尾。典型值取三个窗口各自每秒成本的中位数。后者用于展示极端停顿敏感性。它不代表所有回调的平均值。
2. A 取 Worker 的进程 CPU 时间。C 取 Worker 的进程 CPU 时间，加上同工况下整套后台更新成本。每一行独立估计只有一个读者负担两模块的情况。多个读者共享时只需为一台主机计一次。所有实测前台窗口中模块保持加载，A 没有设备映射，未关闭它们做全机差分。相同背景下的成对差分可减小环境干扰，不能消除全部干扰。
3. A 减去 C 的估算总成本得到净省，正值表示 C 较低。净省除以 A 再乘 100 得到相对降幅。给出四轮配对差值和正值次数。四轮的观察仅用于判断本机表现是否一致，未进行显著性检验。
4. 跟踪记录入口至出口的经过时间，包含部分探针、调度和潜在虚拟机停顿，无法从该记录单独识别真正消耗 CPU 的时间。它还没有覆盖定时器调度、系统唤醒等全部成本。因此合计是估算，不能当作精确的全机 CPU 占用或严格上下界。
5. [memory.py](memory.py)对照模块 build ID，从 sysfs 读 coresize，从构建产物的 DWARF 读每行字节数，从源码核对 MAX_CPUS、PAGE_ALIGN 与 get_order。每个模块固定预留 256 行，每行 96 字节，向上取 2 的幂得到 8 页。只分配缓冲区，不据此虚构 CPU 核数。设备映射是已分配页的映射，不能再按虚拟地址长度加一次。未单独计入设备对象、页表等附属开销。

## 复算和复跑

下载本目录后使用 Python 3 标准库即可复算。

~~~bash
sha256sum -c raw.sha256
python3 analyze.py
~~~

重新运行需在同版本虚拟机上具备内核头、CMake、G++、gRPC 与 protobuf 开发工具及 Python 绑定、binutils、bpftrace、stress、taskset、setfacl。请从项目根目录创建同层新目录，保留本次已归档数据。

~~~bash
d=$(mktemp -d reports/worker-cost-retest.XXXXXX)
cp reports/2026-12-13-worker-cost/*.{sh,py} "$d/"
echo "$d"
bash "$d/build.sh"
bash "$d/enable.sh"
~~~

终端出现 ready 后，在另一个终端进入上面打印的目录，运行以下命令。run.sh 汇总了本次分步操作，结束时通知临时模块卸载。finish.sh 检查退出状态。无需启用 Manager 或 MySQL。

~~~bash
bash run.sh
bash finish.sh
~~~
