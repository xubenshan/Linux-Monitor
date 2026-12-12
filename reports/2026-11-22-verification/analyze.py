#!/usr/bin/env python3
from pathlib import Path
import json,statistics as st,datetime,math,re
BASE=Path(__file__).parent;OUT=BASE/'results'
phases=json.loads((OUT/'phases.json').read_text())
workers=[json.loads(l) for l in (OUT/'worker.jsonl').read_text().splitlines() if l.strip()];workers.sort(key=lambda w:w['wall_ns'])
def avg(xs):return st.mean(xs) if xs else 0
def rel(a,b):return abs(a-b)/abs(b)*100 if b else None
def epoch(s):return datetime.datetime.fromisoformat(s.replace('Z','+00:00')).timestamp()
def keyed(data,key,name):return next((x for x in data.get(key,[]) if x.get('name',x.get('cpuName'))==name),{})
def readjson(p):return json.loads(p.read_text()) if p.exists() else {}
def cpu_pct(a,b):
 d=[y-x for x,y in zip(a[:8],b[:8])];total=sum(d)
 return (total-d[3]-d[4])/total*100 if total else 0
result=[]
for phase in phases:
 folder=OUT/phase['phase'];ref=readjson(folder/'reference.json');observed=[]
 def nearest(t):return min(ref,key=lambda r:abs(r['time']-t))
 for prev,w in zip(workers,workers[1:]):
  a,b=prev['wall_ns']/1e9,w['wall_ns']/1e9
  if a<phase['start']+12 or b>phase['end']:continue
  ra,rb=nearest(a),nearest(b);dt=rb['time']-ra['time'];data=w['data']
  if not data.get('cpuStat'):continue  # Worker restart: first snapshot has no delta baseline.
  item={'start':a,'end':b,'cpu':{},'disk':{},'net':{},'memory':{}}
  for cpu in data.get('cpuStat',[]):
   name=cpu['cpuName']
   item['cpu'][name]={'worker':cpu.get('cpuPercent',0),'reference':cpu_pct(ra['cpu'][name],rb['cpu'][name])}
  mem=data.get('memInfo',{});rmem=rb['mem']
  item['memory']={'worker_available_mib':mem.get('avail',0)*1e6/1024,'reference_available_mib':rmem['MemAvailable']/1024,'worker_used_pct':mem.get('usedPercent',0),'reference_used_pct':(rmem['MemTotal']-rmem['MemAvailable'])/rmem['MemTotal']*100,'rss_mib':rb['load_rss_bytes']/2**20}
  for diskname in ['vda','vda2']:
   d=keyed(data,'diskInfo',diskname);old,new=ra['disk'][diskname],rb['disk'][diskname];delta=[b-a for a,b in zip(old,new)]
   r={'read_bytes_per_sec':delta[2]*512/dt,'write_bytes_per_sec':delta[6]*512/dt,'read_iops':delta[0]/dt,'write_iops':delta[4]/dt,'avg_read_latency_ms':delta[3]/delta[0] if delta[0] else 0,'avg_write_latency_ms':delta[7]/delta[4] if delta[4] else 0,'util_percent':delta[9]/dt/10}
   fields={'read_bytes_per_sec':'readBytesPerSec','write_bytes_per_sec':'writeBytesPerSec','read_iops':'readIops','write_iops':'writeIops','avg_read_latency_ms':'avgReadLatencyMs','avg_write_latency_ms':'avgWriteLatencyMs','util_percent':'utilPercent'}
   item['disk'][diskname]={k:{'worker':float(d.get(field,0)),'reference':v} for (k,v),field in zip(r.items(),fields.values())}
  net=keyed(data,'netInfo','enp0s1')
  for direction,k,field in [('rx','rx_bytes','rcvRate'),('tx','tx_bytes','sendRate')]:item['net'][direction]={'worker_Bps':net.get(field,0),'reference_Bps':(rb['net'][k]-ra['net'][k])/dt}
  observed.append(item)
 summary={'phase':phase['phase'],'windows':len(observed),'cpu':{},'memory':{},'disk':{},'net':{}}
 for name in ['cpu','cpu0']:
  vals=[x['cpu'][name] for x in observed if name in x['cpu']]
  summary['cpu'][name]={'worker':avg([x['worker'] for x in vals]),'reference':avg([x['reference'] for x in vals]),'mean_abs_error_pp':avg([abs(x['worker']-x['reference']) for x in vals])}
 for k in ['worker_available_mib','reference_available_mib','worker_used_pct','reference_used_pct','rss_mib']:summary['memory'][k]=avg([x['memory'][k] for x in observed])
 summary['memory']['available_abs_error_mib']=avg([abs(x['memory']['worker_available_mib']-x['memory']['reference_available_mib']) for x in observed])
 for name in ['vda','vda2']:
  summary['disk'][name]={}
  for k in observed[0]['disk'][name] if observed else []:
   vals=[x['disk'][name][k] for x in observed];wa=avg([x['worker'] for x in vals]);ra=avg([x['reference'] for x in vals]);summary['disk'][name][k]={'worker':wa,'reference':ra,'error_pct':rel(wa,ra)}
 for direction in ['rx','tx']:
  wa=avg([x['net'][direction]['worker_Bps'] for x in observed]);ra=avg([x['net'][direction]['reference_Bps'] for x in observed]);summary['net'][direction]={'worker_mbps':wa*8/1e6,'reference_mbps':ra*8/1e6,'error_pct':rel(wa,ra)}
 perf=readjson(folder/'QueryPerformance.json').get('records',[]);steady=[x for x in perf if phase['start']+12<=epoch(x['timestamp'])<=phase['end']]
 summary['manager']={'history_records':len(perf),'steady_records':len(steady),'score_mean':avg([x.get('score',0) for x in steady]),'score_min':min([x.get('score',0) for x in steady],default=0),'cpu_pct':avg([x.get('cpu_percent',0) for x in steady]),'mem_pct':avg([x.get('mem_used_percent',0) for x in steady]),'disk_util':avg([x.get('disk_util_percent',0) for x in steady]),'anomalies_default':list(sorted(set(x['anomaly_type'] for x in readjson(folder/'QueryAnomaly.json').get('anomalies',[])))),'anomalies_configured':list(sorted(set(x['anomaly_type'] for x in readjson(folder/'QueryAnomaly-configured.json').get('anomalies',[]))))}
 load=readjson(folder/'load-output.json')
 if phase['phase'].startswith('disk-'):
  job=load['jobs'][0];key='write' if phase['phase']=='disk-seqwrite' else 'read';stat=job[key]
  summary['fio']={'direction':key,'iops':stat['iops'],'bytes_per_sec':stat['bw_bytes'],'latency_ms':stat['clat_ns']['mean']/1e6,'error':job['error']}
 if phase['phase'].startswith('network-'):
  assert 'error' not in load,load
  summary['iperf']={'sender_mbps':load['end']['sum_sent']['bits_per_second']/1e6,'receiver_mbps':load['end']['sum_received']['bits_per_second']/1e6}
  direction='tx' if phase['phase']=='network-tx-100M' else 'rx';start=load['start']['timestamp']['timesecs'];weighted=seconds=0
  for item in observed:
   for interval in load['intervals']:
    stat=interval['sum']; overlap=max(0,min(item['end'],start+stat['end'])-max(item['start'],start+stat['start']))
    weighted+=overlap*stat['bits_per_second'];seconds+=overlap
  summary['iperf']['aligned_mbps']=weighted/seconds/1e6 if seconds else 0
  summary['iperf']['worker_vs_payload_pct']=rel(summary['net'][direction]['worker_mbps'],summary['iperf']['aligned_mbps'])
 # iostat JSON is independently retained and summarized over stable 1s intervals.
 iostat=readjson(folder/'iostat.json');stats=iostat.get('sysstat',{}).get('hosts',[{}])[0].get('statistics',[])
 def weight(i):
  a=phase['start']+i;b=a+1
  return sum(max(0,min(b,w['end'])-max(a,w['start'])) for w in observed)
 weighted=[(d,weight(i)) for i,sample in enumerate(stats) for d in sample.get('disk',[]) if d.get('disk_device')=='vda' and weight(i)>0]
 seconds=sum(w for _,w in weighted)
 summary['iostat']={key:sum(d.get(key,0)*w for d,w in weighted)/seconds if seconds else 0 for key in ['r/s','w/s','rkB/s','wkB/s','util']}
 for direction in ['r','w']:
  ios=sum(d.get(direction+'/s',0)*w for d,w in weighted)
  summary['iostat'][direction+'_await']=sum(d.get(direction+'_await',0)*d.get(direction+'/s',0)*w for d,w in weighted)/ios if ios else 0
 summary['mpstat']={}
 text=(folder/'mpstat.txt').read_text()
 for name,cpukey in [('all','cpu'),('0','cpu0')]:
  vals=[]
  for line in text.splitlines():
   fields=line.split()
   if len(fields)>=12 and re.match(r'\d\d:\d\d:\d\d',fields[0]) and fields[1]==name:
    values=list(map(float,fields[2:]));vals.append(100-values[-1]-values[3])
  denominator=sum(weight(i) for i in range(len(vals)))
  summary['mpstat'][cpukey]=sum(v*weight(i) for i,v in enumerate(vals))/denominator if denominator else 0
 (folder/'aligned-windows.json').write_text(json.dumps(observed,indent=2));result.append(summary)
 print(phase['phase'],'n',len(observed),'CPU',round(summary['cpu']['cpu']['worker'],2),'ref',round(summary['cpu']['cpu']['reference'],2),'score',round(summary['manager']['score_mean'],2))
(OUT/'analysis.json').write_text(json.dumps(result,indent=2))
