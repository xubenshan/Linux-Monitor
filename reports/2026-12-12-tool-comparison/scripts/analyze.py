"""Reduce the recorded trials. No timing data are synthesized."""
import csv,json,os,re,statistics as st,sys,datetime as dt
from pathlib import Path
os.chdir(Path(__file__).resolve().parent.parent)
out=Path('analysis');out.mkdir(exist_ok=True)
def read(p,sep=','):
 with p.open() as f:return list(csv.DictReader(f,delimiter=sep))
def write(p,rows):
 if not rows:return
 fields=list(dict.fromkeys(k for row in rows for k in row.keys()))
 with p.open('w') as f:
  w=csv.DictWriter(f,fields);w.writeheader();w.writerows(rows)
def summary(dst,k,series):
 if series:dst.update({k+'_avg':st.mean(series),k+'_max':max(series),k+'_min':min(series)})
def diff(a,b,k):return int(b[k])-int(a[k])
def use(a,b):
 vals=[diff(a,b,k) for k in 'usr nice sys idle io irq soft steal'.split()]
 return (1-(vals[3]+vals[4])/sum(vals))*100
def process(d):
 meta=json.load(open(d/'meta.json'));g=meta['group'];H=meta['hostClockTicks']
 r=read(d/'system.csv');a=r[0];b=r[-1]
 seconds=diff(a,b,'mono')/1e9;duration_wall=diff(a,b,'ns')/1e9
 assert len(r)==123 and seconds>=120 and abs(seconds-duration_wall)<.5,d
 z=dict(name=d.name,round=int(d.name[1]),load='http' if 'http' in d.name else 'idle',group=g,start=meta['start'],end=meta['end'],duration=seconds,ref_n=len(r)-1,system_pct=use(a,b),rx_MiB=diff(a,b,'rx')/1048576,tx_MiB=diff(a,b,'tx')/1048576)
 valid=lambda ns:int(a['ns'])<=int(ns)<=int(b['ns'])
 if z['load']=='http':
  s=(d/'wrk.log').read_text()
  z['rps']=meta['rps'];z['wrk_errors']=bool(re.search('Socket errors|Non-2xx',s))
  z['requests']=int(re.search(r'(\d+) requests in',s)[1])
  z['wrk_time']=re.search(r'requests in ([^,]+)',s)[1]
  z['latency']=re.search(r'Latency\s+(\S+)',s)[1]
  assert z['rx_MiB']>z['requests']*1024/1048576*.95
 for name in ('kernel-start.log','kernel-end.log'):
  s=(d/name).read_text()
  if g!='C' or 'end' in name:assert not any(x in s for x in ('cpu_stat_collector','softirq_collector','qdisc clsact')),d
  else:assert all(x in s for x in ('cpu_stat_collector','softirq_collector','qdisc clsact'))
 interval=[]
 for prev,curr in zip(r,r[1:]):
  sec=diff(prev,curr,'mono')/1e9
  row=dict(name=d.name,ns=curr['ns'],dt_s=sec,system_pct=use(prev,curr))
  for proc,pid in meta['pids'].items():
   if not pid:continue
   row[proc+'_pct']=diff(prev,curr,proc+'_ticks')/H/sec*100
   row[proc+'_MiB']=int(curr[proc+'_KiB'])/1024
  interval.append(row)
 write(out/(d.name+'-seconds.csv'),interval)
 for k in interval[0]:
  if k not in ['name','ns']:summary(z,k,[v[k] for v in interval])
 for proc,pid in meta['pids'].items():
  if pid:z[proc+'_pct']=diff(a,b,proc+'_ticks')/H/seconds*100
 samples=[]
 if g in 'BC':
  allframes=[json.loads(x) for x in (d/'worker.jsonl').read_text().splitlines()]
  frames=[x for x in allframes if 'cpuStat' in x['data']]
  bench=[s.split(',') for s in (d/'worker.log').read_text().splitlines() if s.startswith('BENCH,')]
  db_us=[s.split(',')[-1] for s in (d/'manager.log').read_text().splitlines() if s.startswith('BENCH_DB_US,')]
  perf=read(d/'performance.tsv','\t')
  assert len(frames)==len(bench)==len(db_us)==len(perf),(d,len(frames),len(bench),len(db_us),len(perf))
  assert all(i[-1]=='1' for i in bench)
  detail={k:len(read(d/(k+'_detail.tsv'),'\t')) for k in ('mem','disk','net','softirq')}
  for v,k in [('softIrq','softirq'),('netInfo','net'),('diskInfo','disk')]:
   assert sum(len(x['data'].get(v,[])) for x in frames)==detail[k],(d,k)
  assert len(perf)==detail['mem']
  z.update(db_all=len(perf),**{'db_all_'+k:n for k,n in detail.items()})
  for x,h,dbt,p in zip(frames,bench,db_us,perf):
   if not valid(x['wall_ns']):continue
   data=x['data']
   cpu={i['cpuName']:i.get('cpuPercent',0) for i in data['cpuStat']}
   assert abs(float(p['cpu_percent'])-cpu['cpu'])<.002 and abs(float(p['mem_used_percent'])-data['memInfo']['usedPercent'])<.002
   assert len(cpu)==7 and len(data['softIrq'])==6 and len(data['diskInfo'])==3 and data['netInfo'][0]['name']=='enp0s1'
   samples.append(dict(name=d.name,ns=x['wall_ns'],collect_us=float(h[1]),json_serial_us=float(h[2]),bytes=int(h[3]),rpc_us=float(h[4]),db_us=float(dbt),db_id=p['id'],cpu_pct=cpu['cpu'],mem_pct=data['memInfo']['usedPercent'],net_rx_Bps=data['netInfo'][0].get('rcvRate',0),net_tx_Bps=data['netInfo'][0].get('sendRate',0)))
  for k in ['collect_us','json_serial_us','bytes','rpc_us','db_us']:summary(z,k,[x[k] for x in samples])
 if g in 'PT':
  samples=[dict(name=d.name,**x) for x in read(d/'common.csv') if valid(x['ns'])]
  summary(z,'pair_elapsed_us',[float(x['elapsed_us']) for x in samples])
  summary(z,'child_cpu_us',[float(x['child_cpu_us']) for x in samples])
  z['child_total_pct']=sum(float(x['child_cpu_us']) for x in samples)/1e6/seconds*100
  z['script_including_children_pct']=z['script_pct']+z['child_total_pct']
  z['child_maxrss_MiB']=max(float(x['child_maxrss_KiB']) for x in samples)/1024
 z['effective_n']=len(samples)
 if samples:
  for x,y in zip(samples,samples[1:]):y['interval_s']=(int(y['ns'])-int(x['ns']))/1e9
  summary(z,'interval_s',[x['interval_s'] for x in samples[1:]])
  write(out/(d.name+'-samples.csv'),samples)
 return z
runs=[]
for d in sorted(Path('raw/bench').glob('r[123]-*')):
 if (d/'finished').exists():runs.append(process(d))
write(out/'rounds.csv',runs)
groups=[];pairs=[]
for load in ('idle','http'):
 for g in 'ABCPT':
  a=[r for r in runs if r['load']==load and r['group']==g]
  if not a:continue
  z=dict(load=load,group=g,n=len(a),effective_n=sum(x['effective_n'] for x in a))
  for k in a[0]:
   if k in ('name','group','load','start','end','round','effective_n','wrk_time','latency'):continue
   vals=[r[k] for r in a]
   z[k]=max(vals) if k.endswith('_max') else min(vals) if k.endswith('_min') else st.mean(vals)
  groups.append(z)
 for left,right in [('A','B'),('A','C'),('B','C'),('P','T')]:
  for j in range(1,4):
   m={r['group']:r for r in runs if r['round']==j and r['load']==load}
   if left not in m or right not in m:continue
   x,y=m[left],m[right]
   z=dict(load=load,round=j,left=left,right=right,system_pp=y['system_pct']-x['system_pct'])
   if load=='http':z['rps_pct']=100*(y['rps']/x['rps']-1)
   pairs.append(z)
write(out/'groups.csv',groups);write(out/'pairs.csv',pairs)
for z in groups:print(z['load'],z['group'],z['n'],z['effective_n'],*[f'{key}={z[key]:.4f}' for key in ('system_pct','worker_pct','collect_us_avg','script_including_children_pct','rps','wrk_errors') if key in z])
