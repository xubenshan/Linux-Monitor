#pragma once

#include <cstdlib>

namespace monitor::mysql_config {

inline constexpr char kHost[] = "127.0.0.1";
inline constexpr char kUser[] = "monitor";
inline constexpr char kDatabase[] = "monitor_db";

inline const char* Password() {
  return std::getenv("MONITOR_MYSQL_PASSWORD");
}

}  // namespace monitor::mysql_config
