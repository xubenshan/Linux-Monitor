#pragma once

#include <fcntl.h>
#include <sys/mman.h>
#include <unistd.h>

#include <cerrno>
#include <cstddef>
#include <cstdio>
#include <cstring>
#include <string>

namespace monitor {

// 每个采集器独占一个只读映射。设备晚于 Worker 就绪时，下次采集重试。
template <typename Row, std::size_t Count>
class CounterMapping {
 public:
  explicit CounterMapping(const char* path) : path_(path) {
    if (path_) Get();
  }

  ~CounterMapping() { Reset(); }
  CounterMapping(const CounterMapping&) = delete;
  CounterMapping& operator=(const CounterMapping&) = delete;

  const volatile Row* Get() {
    if (!path_) return nullptr;
    if (addr_ == MAP_FAILED) {
      const int fd = open(path_, O_RDONLY | O_CLOEXEC);
      if (fd < 0) return Failure("open", errno);
      addr_ = mmap(nullptr, kBytes, PROT_READ, MAP_SHARED, fd, 0);
      if (addr_ == MAP_FAILED) {
        const int error = errno;
        close(fd);
        return Failure("mmap", error);
      }
      fd_ = fd;
      warned_ = false;
    }
    return static_cast<const volatile Row*>(addr_);
  }

  void Reset() {
    if (addr_ != MAP_FAILED) {
      munmap(addr_, kBytes);
      addr_ = MAP_FAILED;
    }
    if (fd_ >= 0) {
      close(fd_);
      fd_ = -1;
    }
  }

 private:
  const volatile Row* Failure(const char* operation, int error) {
    if (!warned_) {
      std::fprintf(stderr, "%s %s: %s (will retry)\n", operation, path_,
                   std::strerror(error));
      warned_ = true;
    }
    return nullptr;
  }

  static constexpr std::size_t kBytes = Count * sizeof(Row);
  const char* const path_;
  void* addr_ = MAP_FAILED;
  int fd_ = -1;
  bool warned_ = false;
};

// 非缓存设备映射使用有界逐字节读取，避免跨界或非对齐的字符串访问。
template <std::size_t N>
std::string CounterName(const volatile char (&name)[N]) {
  char copy[N];
  std::size_t length = 0;
  while (length < N) {
    const char c = name[length];
    if (!c) break;
    copy[length++] = c;
  }
  return std::string(copy, length);
}

}  // namespace monitor
