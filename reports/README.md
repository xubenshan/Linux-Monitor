# Linux-Monitor 测试记录索引

日期按测试发生时间排列。以下均为历史结果，本次只做脱敏、提取与离线复算。所有时间按 UTC+08:00 阅读，原始 Unix 时间、标有 Z 的 UTC 时间和记录 ID 保持原样。

| 日期 | 要核对的问题 | 报告与数据 |
| --- | --- | --- |
| 11 月 2 日 | procfs、内核模块、TC eBPF 和无监控组的资源、吞吐与尾延迟 | [12 轮基准](2026-11-02-benchmark/report.md) · [汇总和逐轮值](2026-11-02-benchmark/results/analysis.json) |
| 11 月 2 日 | 单核、六核、内存、磁盘和双向网络验证 | [九阶段负载](2026-11-02-load-validation/report.md) · [阶段输入](2026-11-02-load-validation/results/phases.json) |
| 11 月 21 日 | 采集、上报、评分、五张表和九个查询接口 | [全链路记录](2026-11-21-visual-run/report.md) · [分阶段响应](2026-11-21-visual-run/phase-summary.csv) |
| 11 月 22 日 | 四核、同步 I/O、工具读数和 MySQL 查询重连 | [负载复测](2026-11-22-verification/report.md) · [原始错误](2026-11-22-verification/results/manager-query.log) |
| 11 月 22 日 | 同机 Nginx 关闭和开启监控的三轮配对 | [监控开销](2026-11-22-monitoring-overhead/report.md) · [逐轮指标](2026-11-22-monitoring-overhead/results/analysis.json) |
| 12 月 12 日 | 直接读 procfs 与 top + free、完整上报、单独的故障复测 | [工具对照与修复](2026-12-12-tool-comparison/report.md) · [24 个窗口](2026-12-12-tool-comparison/analysis/rounds.csv) |
| 12 月 12 日 | 已发布的默认 10 秒 procfs 基线，13 次正式上报 | [原报告](2026-12-12-procfs/report.md)，本次未修改 |

### 如何使用

11 月的测量早于本仓库公开版本。12 月的工具对照来自实验副本，使用 2 秒配置。不要将不同采样周期、不同构建及不同业务拓扑的数字合并。**TC eBPF 在 11 月基准中用于网络统计，12 月的 top + free 对照只比较整机 CPU 和内存。** 同机业务吞吐的变化无法单独归因于某一个采集器。

原件来自 Ubuntu 虚拟机 `$HOME/jianli/monitor_system` 的四个历史目录、`$HOME/monitoring-overhead-2026-11-22` 和 `$HOME/interview-audit-1212`。四个目录与 Mac 上对应备份的同名证据逐字节比对。补收 Mac 保存的 11 月 2 日基准汇总、验证文本、各阶段对齐窗口及 11 月 22 日监控开销统计脚本和汇总。12 月工具对照使用 VM 的完整结果，Mac 的中间汇总仅有 3 组。

### 公开范围与复核

- 沿用既有报告的替换规则。主机名为 `monitor-vm`，VM 和宿主机分别为 `192.0.2.10`、`192.0.2.20`，压测虚拟接口用同一文档网段的其他示例地址，用户目录为 `$HOME`。回环地址不变。账号名、临时 socket 路径、进程内存地址、iperf3 会话标识等已脱敏。保留时间、进程号、测量值、数据库 ID 和原始单位。
- 原始数据包留在本机。仅提取每包 IPv4 长度、TCP 载荷长度和方向，不公开报文内容。补丁为历史差异，未应用到当前源码。完整源码备份、二进制、含本机配置的脚本及无关系统信息未上传。
- 各报告中列出的施压和服务命令只记录历史输入。复核时在相应报告目录用 Python 3.12 默认模式执行标为“离线”的统计命令。脚本会重写派生结果，建议在副本中执行。每个新目录的 `sha256sum -c SHA256SUMS` 可校验发布文件。跨平台的浮点末位和行尾可能不同。
