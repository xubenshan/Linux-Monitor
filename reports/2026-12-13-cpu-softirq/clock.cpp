// Check the quantization of the same clock, without subtracting this from measured calls.
#include <array>
#include <cstdint>
#include <ctime>
#include <iostream>
uint64_t now(){
  timespec ts{};
  if(clock_gettime(CLOCK_MONOTONIC,&ts)) throw "clock error";
  return uint64_t(ts.tv_sec)*1000000000+ts.tv_nsec;
}
int main(){
  std::array<uint64_t,10000> d{};
  for(auto& delta:d){auto a=now();auto b=now();delta=b-a;}
  std::cout<<"seq,elapsed_ns\n";
  int i=0;
  for(auto t:d)std::cout<<++i<<','<<t<<'\n';
}
