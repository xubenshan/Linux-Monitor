#include "monitor/counter_mapping.h"
#include <cassert>
#include <filesystem>
#include <iostream>

namespace fs = std::filesystem;
int descriptors() {
  int count = 0;
  for ([[maybe_unused]] const auto& entry : fs::directory_iterator("/proc/self/fd")) ++count;
  return count;
}

int main() {
  using Mapping = monitor::CounterMapping<unsigned long long, 1>;
  const char* path = ".work/mapping-test.dat";
  int before = descriptors();
  {
    Mapping disabled(nullptr);
    assert(!disabled.Get());
    assert(!fs::exists(path));
    Mapping m(path);
    assert(!m.Get());
    Mapping invalid("/dev/null");
    for (int i=0; i<200; ++i) assert(!invalid.Get());
    assert(before == descriptors());

    int fd = open(path, O_CREAT | O_EXCL | O_RDWR | O_CLOEXEC, 0600);
    assert(fd >= 0 && ftruncate(fd, 4096) == 0);
    auto* first = m.Get();
    assert(first && !*first && descriptors() == before+2);
    unsigned long long v = 1ULL << 40;
    assert(pwrite(fd, &v, sizeof(v), 0) == sizeof(v));
    assert(first == m.Get() && *first == v);
    m.Reset();
    m.Reset();
    assert(descriptors() == before+1);
    assert(m.Get() && *m.Get() == v);
    assert(close(fd) == 0 && unlink(path) == 0);
  }
  assert(before == descriptors());
  const volatile char bounded[] = {'a','b'};
  assert(monitor::CounterName(bounded) == "ab");
  std::cout << "PASS: disabled, missing, 200 mmap failures, retry, visible update, reuse, "
               "double reset, reopen, destructor, fd count, bounded name\n";
}
