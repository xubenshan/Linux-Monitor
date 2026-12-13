#include "monitor/monitor_structs.h"
#include <array>
#include <cerrno>
#include <cstring>
#include <ctime>
#include <fcntl.h>
#include <fstream>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <string>
#include <sys/mman.h>
#include <unistd.h>
#include <vector>
using namespace std;
using U = uint64_t;
constexpr int N=6;
using Row=array<U,10>;
using Block=array<Row,N>;
struct Frame { Block cpu{},soft{}; };
static_assert(sizeof(cpu_stat)==96 && sizeof(softirq_stat)==96);
U now(clockid_t c=CLOCK_MONOTONIC){
  timespec t{};
  if(clock_gettime(c,&t)) throw runtime_error("clock_gettime");
  return U(t.tv_sec)*1000000000+t.tv_nsec;
}
void until(U ns){
  timespec t{long(ns/1000000000),long(ns%1000000000)};
  int rc;
  do {rc=clock_nanosleep(CLOCK_MONOTONIC,TIMER_ABSTIME,&t,nullptr);} while(rc==EINTR);
  if(rc) throw runtime_error(strerror(rc));
}
void check(bool ok,const char* why){if(!ok)throw runtime_error(why);}
void proc(Frame& f){
  {
    ifstream in("/proc/stat");
    string line,name;
    check(bool(getline(in,line)) && line.rfind("cpu ",0)==0,"stat header");
    for(int i=0;i<N;i++){
      check(bool(getline(in,line)),"stat row");
      istringstream row(line);
      row>>name;
      check(name=="cpu"+to_string(i),"cpu id");
      for(U& x:f.cpu[i]) check(bool(row>>x),"cpu field");
    }
    check(bool(getline(in,line)) && line.rfind("cpu",0)!=0,"extra CPU");
  }
  {
    ifstream in("/proc/softirqs");
    string line,word;
    check(bool(getline(in,line)),"softirqs header");
    istringstream hdr(line);
    for(int i=0;i<N;i++) check((hdr>>word) && word=="CPU"+to_string(i),"softirq cpu id");
    check(!(hdr>>word),"softirq CPU count");
    static const char* names[]={"HI:","TIMER:","NET_TX:","NET_RX:","BLOCK:","IRQ_POLL:","TASKLET:","SCHED:","HRTIMER:","RCU:"};
    unsigned seen=0;
    while(getline(in,line)){
      istringstream row(line); row>>word;
      int j=0;
      while(j<10 && word!=names[j]) j++;
      if(j==10)continue;
      check(!(seen&(1u<<j)),"duplicate softirq field");
      seen|=1u<<j;
      for(auto& r:f.soft) check(bool(row>>r[j]),"short softirq field");
    }
    check(seen==1023,"incomplete softirqs");
  }
}
struct Map {
  int fd=-1;
  void* mem=MAP_FAILED;
  size_t bytes=0;
  Map()=default;
  Map(const Map&)=delete;
  ~Map(){if(mem!=MAP_FAILED)munmap(mem,bytes); if(fd>=0)close(fd);}
  void acquire(int k,U* stage=nullptr){
    const char* path=k?"/dev/cpu_softirq_monitor":"/dev/cpu_stat_monitor";
    bytes=k?256*sizeof(softirq_stat):128*sizeof(cpu_stat);
    fd=open(path,O_RDONLY);
    if(fd<0)throw runtime_error(string(path)+" open: "+strerror(errno));
    if(stage)stage[1]=now();
    mem=mmap(nullptr,bytes,PROT_READ,MAP_SHARED,fd,0);
    if(mem==MAP_FAILED)throw runtime_error(string(path)+" mmap: "+strerror(errno));
    if(stage)stage[2]=now();
  }
  void release(U* stage=nullptr){
    if(munmap(mem,bytes))throw runtime_error("munmap failed");
    mem=MAP_FAILED;
    if(stage)stage[4]=now();
    int old=fd;fd=-1;
    if(close(old))throw runtime_error("close failed");
    if(stage)stage[5]=now();
  }
  static void id(const volatile char* s,int i){
    check(s[0]=='c' && s[1]=='p' && s[2]=='u' && s[3]=='0'+i && !s[4],"unstable or missing module CPU id");
  }
  void read(int k, Frame& f) const {
    // Device mappings on ARM64: aligned volatile member loads, no unaligned vector copies.
    for(int i=0;i<N;i++){
      if(k==0){
        const auto& v=static_cast<const volatile cpu_stat*>(mem)[i];
        id(v.cpu_name,i);
        f.cpu[i]={v.user,v.nice,v.system,v.idle,v.iowait,v.irq,v.softirq,v.steal,v.guest,v.guest_nice};
      }else{
        const auto& v=static_cast<const volatile softirq_stat*>(mem)[i];
        id(v.cpu_name,i);
        f.soft[i]={v.hi,v.timer,v.net_tx,v.net_rx,v.block,v.irq_poll,v.tasklet,v.sched,v.hrtimer,v.rcu};
      }
    }
  }
};
struct Reader {
  char mode;
  Map maps[2];
  explicit Reader(char m):mode(m){
    check(m=='A'||m=='B'||m=='C',"bad mode");
    if(m=='C')for(int k=0;k<2;k++)maps[k].acquire(k);
  }
  void read(Frame& f,U* stages=nullptr){
    if(mode=='A'){proc(f);return;}
    for(int k=0;k<2;k++){
      if(mode=='C'){maps[k].read(k,f);continue;}
      Map one;
      U* s=stages?stages+6*k:nullptr;
      if(s)s[0]=now();
      one.acquire(k,s);one.read(k,f);
      if(s)s[3]=now();
      one.release(s);
    }
  }
  void finish(){if(mode=='C')for(auto& m:maps)m.release();}
};
U hashblock(const Block& b){
  U h=1469598103934665603ull;
  for(const auto& row:b){
    U any=0;
    for(U x:row){any|=x; h=(h^x)*1099511628211ull;}
    check(any!=0,"empty counter row");
  }
  return h;
}
struct Sample {U start=0,elapsed=0,h1=0,h2=0;};
Sample measure(Reader& r,Frame& f,U* stages=nullptr){
  Sample s;
  s.start=now(); r.read(f,stages);
  s.h1=hashblock(f.cpu);s.h2=hashblock(f.soft);
  s.elapsed=now()-s.start;
  return s;
}
int main(int argc,char**argv)try{
  check(argc>=5,"MODE micro|split|period count output-prefix [period-s start-ns]");
  check(sysconf(_SC_NPROCESSORS_ONLN)==N,"expected exactly 6 online CPUs");
  char mode=argv[1][0];string op=argv[2],prefix=argv[4];
  int n=stoi(argv[3]);check(n>0,"invalid count");
  bool periodic=op=="period", split=op=="split";
  check((periodic && argc==7) || (split && mode=='B') || op=="micro","bad command");
  U setup=now();
  Reader r(mode);
  setup=now()-setup;
  Frame scratch{};
  // Touch the same amount of storage for all three periodic frequencies.
  vector<Frame> frames(periodic?max(121,n+1):0);
  vector<Sample> samples(periodic?max(121,n+1):n+1);
  vector<array<U,12>> stages(split?n+1:0);
  int warm=periodic?3:100;
  for(int i=0;i<warm;i++)samples[0]=measure(r,scratch);
  U base=periodic?stoull(argv[6]):0;
  U step=periodic?stoull(argv[5])*1000000000:0;
  if(periodic){
    check(now()<base,"late start");until(base);
    samples[0]=measure(r,frames[0]);
  }
  U wall0=now(),cpu0=now(CLOCK_PROCESS_CPUTIME_ID);
  for(int i=1;i<=n;i++){
    if(periodic)until(base+i*step);
    samples[i]=measure(r,periodic?frames[i]:scratch,split?stages[i].data():nullptr);
  }
  U cpu1=now(CLOCK_PROCESS_CPUTIME_ID),wall1=now();
  U teardown=now();r.finish();teardown=now()-teardown;
  ofstream out(prefix+".csv");out.exceptions(ios::badbit|ios::failbit);
  out<<"seq,mono_ns,elapsed_ns,cpu_hash,soft_hash,cpu_changed,soft_changed";
  if(split)for(auto k:{"cpu","soft"})for(auto p:{"open","mmap","read","munmap","close"})out<<','<<k<<'_'<<p<<"_ns";
  out<<'\n';
  ofstream raw;
  if(periodic){
    raw.open(prefix+"-counters.csv");raw.exceptions(ios::badbit|ios::failbit);
    raw<<"seq,core,user,nice,system,idle,iowait,irq,softirq,steal,guest,guest_nice,hi,timer,net_tx,net_rx,block,irq_poll,tasklet,sched,hrtimer,rcu\n";
  }
  for(int i=periodic?0:1;i<=n;i++){
    auto& s=samples[i];
    out<<i<<','<<s.start<<','<<s.elapsed<<','<<s.h1<<','<<s.h2<<','<<(i&&s.h1!=samples[i-1].h1)<<','<<(i&&s.h2!=samples[i-1].h2);
    if(split)for(int k:{0,6})for(int j=1;j<=5;j++)out<<','<<stages[i][k+j]-stages[i][k+j-1];
    out<<'\n';
    if(periodic)for(int j=0;j<N;j++){
      raw<<i<<','<<j;
      for(auto x:frames[i].cpu[j])raw<<','<<x;
      for(auto x:frames[i].soft[j])raw<<','<<x;
      raw<<'\n';
    }
  }
  out.close();if(periodic)raw.close();
  cout<<wall0<<','<<wall1<<','<<cpu0<<','<<cpu1<<','<<setup<<','<<teardown<<','<<warm<<'\n';
  return 0;
}catch(const exception& e){cerr<<"ERROR: "<<e.what()<<'\n';return 1;}
