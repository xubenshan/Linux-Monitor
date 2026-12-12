#include "monitor/cpu_stat_monitor.h"
#include "monitor/monitor_structs.h"
#include <fcntl.h>
#include <sys/mman.h>
#include <unistd.h>
#include <cstring>
#include <vector>
#include <fstream>
#include <sstream>
#include <cstdlib>
#include "monitor_info.grpc.pb.h"
#include "monitor_info.pb.h"

namespace monitor {
namespace {

// 两次采样之间各项 CPU 时间的增量
struct CpuDelta {
    uint64_t user = 0, nice = 0, system = 0, idle = 0, iowait = 0;
    uint64_t irq = 0, softirq = 0, steal = 0;

    uint64_t Total() const {
        return user + nice + system + idle + iowait + irq + softirq + steal;
    }
    void Add(const CpuDelta& d) {
        user += d.user; nice += d.nice; system += d.system; idle += d.idle;
        iowait += d.iowait; irq += d.irq; softirq += d.softirq; steal += d.steal;
    }
};

// 计数器只增不减；如果变小（比如内核模块被重新加载），按 0 处理，防止无符号下溢
uint64_t Diff(uint64_t now, uint64_t old) { return now >= old ? now - old : 0; }

CpuDelta MakeDelta(const struct cpu_stat& now, const struct cpu_stat& old) {
    CpuDelta d;
    d.user = Diff(now.user, old.user);
    d.nice = Diff(now.nice, old.nice);
    d.system = Diff(now.system, old.system);
    d.idle = Diff(now.idle, old.idle);
    d.iowait = Diff(now.iowait, old.iowait);
    d.irq = Diff(now.irq, old.irq);
    d.softirq = Diff(now.softirq, old.softirq);
    d.steal = Diff(now.steal, old.steal);
    return d;
}

// 忙碌时间 = user + system + nice + irq + softirq + steal，空闲 = idle + iowait
void FillCpuStat(const std::string& name, const CpuDelta& d,
                 monitor::proto::CpuStat* msg) {
    const double total = static_cast<double>(d.Total());
    auto pct = [total](uint64_t v) {
        return static_cast<float>(v / total * 100.0);
    };
    msg->set_cpu_name(name);
    msg->set_cpu_percent(pct(d.Total() - d.idle - d.iowait));
    msg->set_usr_percent(pct(d.user));
    msg->set_system_percent(pct(d.system));
    msg->set_nice_percent(pct(d.nice));
    msg->set_idle_percent(pct(d.idle));
    msg->set_io_wait_percent(pct(d.iowait));
    msg->set_irq_percent(pct(d.irq));
    msg->set_soft_irq_percent(pct(d.softirq));
}

}  // namespace

void CpuStatMonitor::UpdateOnce(monitor::proto::MonitorInfo* monitor_info) {
    bool proc = std::getenv("MONITOR_PROCFS") != nullptr;
    int fd = -1;
    size_t stat_count = 128;
    size_t stat_size = sizeof(struct cpu_stat) * stat_count;
    void* addr = MAP_FAILED;
    std::vector<struct cpu_stat> raw;
    if (proc) {
        std::ifstream file("/proc/stat"); std::string line;
        while (std::getline(file, line)) {
            if (line.rfind("cpu", 0) != 0) break;
            std::istringstream in(line); std::string name; struct cpu_stat st{};
            in >> name;
            if (name == "cpu") continue; // aggregate computed identically below
            std::strncpy(st.cpu_name, name.c_str(), 15);
            in >> st.user >> st.nice >> st.system >> st.idle >> st.iowait
               >> st.irq >> st.softirq >> st.steal >> st.guest >> st.guest_nice;
            raw.push_back(st);
        }
        stat_count = raw.size();
    } else {
        fd = open("/dev/cpu_stat_monitor", O_RDONLY);
        if (fd < 0) return;
        addr = mmap(nullptr, stat_size, PROT_READ, MAP_SHARED, fd, 0);
        if (addr == MAP_FAILED) { close(fd); return; }
    }
    struct cpu_stat* stats = proc ? raw.data() : static_cast<struct cpu_stat*>(addr);
    std::vector<std::pair<std::string, CpuDelta>> per_cpu;
    CpuDelta all;
    for (size_t i = 0; i < stat_count; ++i) {
        if (stats[i].cpu_name[0] == '\0') break;
        std::string name(stats[i].cpu_name,
                         strnlen(stats[i].cpu_name, sizeof(stats[i].cpu_name)));
        auto it = cpu_stat_map_.find(name);
        if (it != cpu_stat_map_.end()) {
            CpuDelta d = MakeDelta(stats[i], it->second);
            // 内核模块按 possible CPU 填数据，不在线的核增量恒为 0，不上报
            if (d.Total() > 0) {
                all.Add(d);
                per_cpu.emplace_back(name, d);
            }
        }
        cpu_stat_map_[name] = stats[i];
    }

    if (all.Total() > 0) {
        FillCpuStat("cpu", all, monitor_info->add_cpu_stat());
        for (const auto& [name, d] : per_cpu) {
            FillCpuStat(name, d, monitor_info->add_cpu_stat());
        }
    }

    if (!proc) { munmap(addr, stat_size); close(fd); }
}
}  // namespace monitor
