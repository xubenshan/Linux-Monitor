#include "monitor/cpu_softirq_monitor.h"

#include <chrono>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <sstream>
#include <vector>

namespace monitor {

CpuSoftIrqMonitor::CpuSoftIrqMonitor()
    : procfs_(std::getenv("MONITOR_PROCFS") != nullptr),
      mapping_(procfs_ ? nullptr : "/dev/cpu_softirq_monitor") {}

void CpuSoftIrqMonitor::Stop() {
  mapping_.Reset();
  cpu_softirqs_.clear();
}

void CpuSoftIrqMonitor::UpdateOnce(monitor::proto::MonitorInfo* monitor_info) {
  const volatile softirq_stat* stats = nullptr;
  std::vector<softirq_stat> raw;
  if (procfs_) {
    raw.resize(kMaxCpus);
    std::ifstream file("/proc/softirqs"); std::string line;
    std::getline(file, line); std::istringstream hdr(line); std::string cpu;
    size_t n = 0;
    while (hdr >> cpu && n < kMaxCpus) {
      std::strncpy(raw[n++].cpu_name, cpu.c_str(), 15);
    }
    while (std::getline(file, line)) {
      std::istringstream in(line); std::string kind; in >> kind;
      for (size_t i=0; i<n; ++i) { uint64_t v=0; in >> v;
        if (kind == "HI:") raw[i].hi=v;
        if (kind == "TIMER:") raw[i].timer=v;
        if (kind == "NET_TX:") raw[i].net_tx=v;
        if (kind == "NET_RX:") raw[i].net_rx=v;
        if (kind == "BLOCK:") raw[i].block=v;
        if (kind == "IRQ_POLL:") raw[i].irq_poll=v;
        if (kind == "TASKLET:") raw[i].tasklet=v;
        if (kind == "SCHED:") raw[i].sched=v;
        if (kind == "HRTIMER:") raw[i].hrtimer=v;
        if (kind == "RCU:") raw[i].rcu=v;
      }
    }
    stats = raw.data();
  } else {
    stats = mapping_.Get();
    if (!stats) return;
  }

  const auto now = std::chrono::steady_clock::now();
  for (size_t i = 0; i < kMaxCpus; ++i) {
    const auto& src = stats[i];
    const auto name = CounterName(src.cpu_name);
    if (name.empty()) break;
    const softirq_stat current{{}, src.hi, src.timer, src.net_tx, src.net_rx,
                               src.block, src.irq_poll, src.tasklet, src.sched,
                               src.hrtimer, src.rcu};

    auto [it, first] = cpu_softirqs_.try_emplace(name, SoftIrq{current, now});
    auto& last = it->second;
    const auto ms = std::chrono::duration_cast<std::chrono::milliseconds>(
        now - last.timepoint).count();
    // 保留首帧累计值和后续每秒速率的协议。计数器回退时不做无符号下溢减法。
    const auto value = [&](uint64_t softirq_stat::*field) -> float {
      const uint64_t count = current.*field;
      if (first || ms <= 0) return static_cast<float>(count);
      const uint64_t prev = last.counters.*field;
      if (count < prev) return 0;
      return static_cast<float>(static_cast<int64_t>((count - prev) / (ms / 1000.0)));
    };
    auto* msg = monitor_info->add_soft_irq();
    msg->set_cpu(name);
    msg->set_hi(value(&softirq_stat::hi));
    msg->set_timer(value(&softirq_stat::timer));
    msg->set_net_tx(value(&softirq_stat::net_tx));
    msg->set_net_rx(value(&softirq_stat::net_rx));
    msg->set_block(value(&softirq_stat::block));
    msg->set_irq_poll(value(&softirq_stat::irq_poll));
    msg->set_tasklet(value(&softirq_stat::tasklet));
    msg->set_sched(value(&softirq_stat::sched));
    msg->set_hrtimer(value(&softirq_stat::hrtimer));
    msg->set_rcu(value(&softirq_stat::rcu));
    last = {current, now};
  }
}

}  // namespace monitor
