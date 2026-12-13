#pragma once

#include <string>
#include <unordered_map>

#include "monitor/counter_mapping.h"
#include "monitor/monitor_inter.h"
#include "monitor/monitor_structs.h"
#include "monitor_info.pb.h"

namespace monitor {
class CpuStatMonitor : public MonitorInter {
 public:
  CpuStatMonitor();
  void UpdateOnce(monitor::proto::MonitorInfo* monitor_info) override;
  void Stop() override;

 private:
  static constexpr std::size_t kMaxCpus = 128;
  const bool procfs_;
  CounterMapping<cpu_stat, kMaxCpus> mapping_;
  // 上一次采样的原始累计值（jiffies），用 uint64 保存，避免 float 精度丢失
  std::unordered_map<std::string, struct cpu_stat> cpu_stat_map_;
};

}  // namespace monitor
