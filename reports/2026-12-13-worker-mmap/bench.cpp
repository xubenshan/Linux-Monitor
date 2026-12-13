#include "monitor/cpu_stat_monitor.h"
#include "monitor/cpu_softirq_monitor.h"

#include <chrono>
#include <ctime>
#include <iostream>
#include <thread>
#include <vector>
#include <sys/resource.h>

using Clock = std::chrono::steady_clock;
using namespace std::chrono;
struct Sample {
  long long elapsed_ns;
  long long latency_ns;
  int cpu_rows;
  int irq_rows;
  double busy;
};

long long cpu_ns() {
  timespec t{};
  if (clock_gettime(CLOCK_PROCESS_CPUTIME_ID, &t)) std::abort();
  return t.tv_sec * 1000000000LL + t.tv_nsec;
}

int main(int argc, char** argv) {
  if (argc != 4) return 2;
  const int period = std::stoi(argv[1]);
  const int count = std::stoi(argv[2]);
  const int warm = std::stoi(argv[3]);
  std::vector<Sample> rows;
  rows.reserve(count);
  const auto init = Clock::now();
  monitor::CpuStatMonitor cpu;
  monitor::CpuSoftIrqMonitor irq;
  const auto setup = duration_cast<nanoseconds>(Clock::now()-init).count();
  auto collect = [&](Clock::time_point base) {
    monitor::proto::MonitorInfo info;
    const auto t = Clock::now();
    cpu.UpdateOnce(&info);
    irq.UpdateOnce(&info);
    const auto end = Clock::now();
    return Sample{duration_cast<nanoseconds>(t-base).count(),
                  duration_cast<nanoseconds>(end-t).count(),
                  info.cpu_stat_size(), info.soft_irq_size(),
                  info.cpu_stat_size() ? info.cpu_stat(0).cpu_percent() : -1.0};
  };
  for (int i = 0; i < warm; ++i) {
    if (period && i) std::this_thread::sleep_for(seconds(1));
    if (collect(init).irq_rows != 6) {
      std::cerr << "missing warmup data\n";
      return 3;
    }
  }
  const auto base = Clock::now();
  const auto c = cpu_ns();
  for (int i = 1; i <= count; ++i) {
    if (period) std::this_thread::sleep_until(base + seconds(period*i));
    rows.push_back(collect(base));
  }
  const auto used = cpu_ns()-c;
  const auto wall = duration_cast<nanoseconds>(Clock::now()-base).count();
  rusage r{};
  getrusage(RUSAGE_SELF, &r);
  cpu.Stop();
  irq.Stop();
  std::cerr << setup << ',' << used << ',' << wall << ',' << r.ru_maxrss << '\n';
  bool ok = true;
  for (const auto& s : rows) {
    std::cout << s.elapsed_ns << ',' << s.latency_ns << ',' << s.cpu_rows
              << ',' << s.irq_rows << ',' << s.busy << '\n';
    ok &= s.irq_rows == 6 && (!period || (s.cpu_rows == 7 && s.busy >= 0 && s.busy <= 100));
  }
  return ok ? 0 : 4;
}
