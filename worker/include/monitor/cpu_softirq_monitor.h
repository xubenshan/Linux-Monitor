#pragma once

#include <chrono>
#include <string>
#include <unordered_map>

#include "monitor/counter_mapping.h"
#include "monitor/monitor_inter.h"
#include "monitor/monitor_structs.h"
#include "monitor_info.pb.h"

namespace monitor {
class CpuSoftIrqMonitor : public MonitorInter {
  struct SoftIrq {
    softirq_stat counters;
    std::chrono::steady_clock::time_point timepoint;
  };

 public:
  CpuSoftIrqMonitor();
  void UpdateOnce(monitor::proto::MonitorInfo* monitor_info) override;
  void Stop() override;

 private:
  static constexpr std::size_t kMaxCpus = 256;
  const bool procfs_;
  CounterMapping<softirq_stat, kMaxCpus> mapping_;
  std::unordered_map<std::string, struct SoftIrq> cpu_softirqs_;
};

}  // namespace monitor
