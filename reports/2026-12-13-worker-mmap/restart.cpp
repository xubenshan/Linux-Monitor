#include "monitor/cpu_stat_monitor.h"
#include "monitor/cpu_softirq_monitor.h"
#include <cassert>
#include <chrono>
#include <iostream>
#include <thread>

int main() {
  monitor::CpuStatMonitor cpu;
  monitor::CpuSoftIrqMonitor irq;
  for (int cycle = 0; cycle < 2; ++cycle) {
    for (int frame = 0; frame < 2; ++frame) {
      if (frame) std::this_thread::sleep_for(std::chrono::milliseconds(1100));
      monitor::proto::MonitorInfo info;
      cpu.UpdateOnce(&info);
      irq.UpdateOnce(&info);
      std::cout << "cycle " << cycle << " frame " << frame << " CPU rows "
                << info.cpu_stat_size() << " IRQ rows " << info.soft_irq_size() << '\n';
      assert(info.soft_irq_size() == 6);
      assert(info.cpu_stat_size() == (frame ? 7 : 0));
    }
    cpu.Stop();
    irq.Stop();
    cpu.Stop();
    irq.Stop();
    std::this_thread::sleep_for(std::chrono::milliseconds(1100));
  }
}
