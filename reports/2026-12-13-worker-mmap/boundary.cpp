#include <iostream>
#include <set>
#include <limits>
using U64 = unsigned long long;
extern "C" U64 calc_us(U64);
extern "C" U64 calc_ns(U64);

int main(int argc, char** argv) {
  if (argc != 2) return 2;
  const auto hz = std::stoul(argv[1]);
  std::set<U64> points{0, 1, 999, 1000, 999999, 1000000, 536870750000ULL,
                       536871720000ULL, std::numeric_limits<U64>::max()-1};
  for (U64 k : {1, 2, 125, 126, 1000, 1000000}) {
    U64 limit = k << 32;
    for (int delta : {-1000, -1, 0, 1, 1000}) points.insert(limit + delta);
  }
  bool ok = true;
  std::cout << "unit,input,hz,expected_ticks,got_ticks,monotonic\n";
  for (U64 scale : {1000000ULL, 1000000000ULL}) {
    U64 prev = 0;
    for (U64 value : points) {
      U64 expected = (static_cast<unsigned __int128>(value) * hz) / scale;
      U64 got = scale == 1000000 ? calc_us(value) : calc_ns(value);
      std::cout << (scale == 1000000 ? "us" : "ns") << ',' << value << ',' << hz
                << ',' << expected << ',' << got << ',' << (got >= prev) << '\n';
      ok &= got == expected && got >= prev;
      prev = got;
    }
  }
  std::cerr << 2*points.size() << " conversion checks, success=" << ok << '\n';
  return ok ? 0 : 1;
}
