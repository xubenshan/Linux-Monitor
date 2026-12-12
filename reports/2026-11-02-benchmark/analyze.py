#!/usr/bin/env python3
import json,statistics as st,struct,re,math
from pathlib import Path
ROOT=Path(__file__).parent/'results'
def describe(values):
 a=sorted(values)
 if not a:return None
 def p(q):return a[max(0,math.ceil(len(a)*q)-1)]
 return {'n':len(a),'mean':st.mean(a),'min':a[0],'max':a[-1],'p50':p(.5),'p95':p(.95)}
# Read only the packet lengths and direction extracted from the private capture.
def packet_totals(path):
 import csv
 with path.open() as file:
  rows=list(csv.DictReader(file))
 return {'packets':len(rows),'ip_bytes':sum(int(r['ipv4_bytes']) for r in rows),
         'up_tcp_payload':sum(int(r['tcp_payload_bytes']) for r in rows if r['to_50051']=='1'),
         'down_tcp_payload':sum(int(r['tcp_payload_bytes']) for r in rows if r['to_50051']=='0')}
HZ=json.loads((ROOT/'environment.json').read_text())['hz']
rows=[]; allbench={}; alldb={}
for folder in sorted(ROOT.glob('r*-*')):
 if not (folder/'metadata.json').exists():continue
 meta=json.loads((folder/'metadata.json').read_text());samples=json.loads((folder/'resources.json').read_text());dur=samples[-1]['t']-samples[0]['t'];row={'trial':folder.name,'duration_s':dur,'mode':meta['mode'],'rep':meta['rep']}
 for name in meta['pids']:
  seq=[x['processes'][name] for x in samples]; cpus=[(b['ticks']-a['ticks'])/HZ/(samples[i+1]['t']-samples[i]['t'])*100 for i,(a,b) in enumerate(zip(seq,seq[1:]))]
  row[name]={'cpu_one_core_pct':(seq[-1]['ticks']-seq[0]['ticks'])/HZ/dur*100,'cpu_1s_peak_pct':max(cpus),'rss_mean_mib':st.mean(x['rss'] for x in seq)/2**20,'rss_peak_mib':max(x['rss'] for x in seq)/2**20,**{k+'_per_s':(seq[-1][k]-seq[0][k])/dur for k in ['read_bytes','write_bytes','rchar','wchar']}}
 avg=re.search(r'^Average:\s+all\s+(.+)$',(folder/'mpstat.txt').read_text(),re.M)
 vals=[float(x) for x in avg[1].split()];row['system_busy_pct']=100-vals[-1]-vals[3];row['system_softirq_pct']=vals[5]
 wrk=(folder/'wrk.txt').read_text();row['qps']=float(re.search(r'Requests/sec:\s+([\d.]+)',wrk)[1]);row['transferred']=re.search(r'Transfer/sec:\s+(\S+)',wrk)[1]
 for key,pattern in [('latency_mean_ms',r'Latency\s+(\S+)'),('latency_p50_ms',r'(?m)^[ \t]*50%[ \t]+(\d+(?:\.\d+)?(?:us|ms|s))'),('latency_p90_ms',r'(?m)^[ \t]*90%[ \t]+(\d+(?:\.\d+)?(?:us|ms|s))'),('latency_p99_ms',r'(?m)^[ \t]*99%[ \t]+(\d+(?:\.\d+)?(?:us|ms|s))')]:
  match=re.search(pattern,wrk);v=match[1];unit=re.search('[a-z]+',v)[0];row[key]=float(v[:-len(unit)])*{'us':.001,'ms':1,'s':1000}[unit]
 row['socket_errors']=re.findall(r'(?:Socket errors:|Non-2xx or 3xx responses:).*',wrk)
 row['net']=packet_totals(folder/'packet-lengths.csv');row['net']['ip_bytes_per_s']=row['net']['ip_bytes']/dur
 row['db_rows']={k:meta['counts_after'][k]-v for k,v in meta['counts_before'].items()}
 if meta['mode']!='baseline':
  offsets=json.loads((folder/'published-offsets.json').read_text())
  w=(folder/'worker.log').read_bytes()[offsets['worker']:].decode();m=(folder/'manager.log').read_bytes()[offsets['manager']:].decode()
  values=[[float(x) for x in l.split(',')[1:]] for l in w.splitlines() if l.startswith('BENCH,')]; db=[float(l.split(',')[1]) for l in m.splitlines() if l.startswith('BENCH_DB_US,')]
  row['pushes']=len(values);row['push_successes']=sum(v[4] for v in values);row['mysql_errors']=re.findall(r'MYSQL_ERROR:.*',m)
  row['collection_us']=describe([v[0] for v in values]);row['serialize_us']=describe([v[1] for v in values]);row['payload_bytes']=describe([v[2] for v in values]);row['rpc_us']=describe([v[3] for v in values]);row['db_us']=describe(db)
  allbench.setdefault(meta['mode'],[]).extend(values);alldb.setdefault(meta['mode'],[]).extend(db)
 rows.append(row)
summary={}
for mode in ['baseline','procfs','kmod','hybrid']:
 r=[r for r in rows if r['mode']==mode]
 if not r:continue
 summary[mode]={'trials':len(r),**{k:describe([x[k] for x in r]) for k in ['qps','latency_mean_ms','latency_p50_ms','latency_p99_ms','system_busy_pct','system_softirq_pct']}}
 for name in ['worker','manager','mysqld']:
  if name in r[0]: summary[mode][name]={k:describe([x[name][k] for x in r]) for k in r[0][name]}
 summary[mode]['net_ip_Bps']=describe([x['net']['ip_bytes_per_s'] for x in r])
 if mode in allbench:
  v=allbench[mode]
  summary[mode].update({k:describe([x[i] for x in v]) for i,k in enumerate(['collection_us','serialize_us','payload_bytes','rpc_us'])});summary[mode]['db_us']=describe(alldb[mode]);summary[mode]['pushes']=len(v);summary[mode]['push_successes']=sum(x[4] for x in v)
 if mode!='baseline' and 'baseline' in summary:
  summary[mode]['qps_change_pct']=(summary[mode]['qps']['mean']/summary['baseline']['qps']['mean']-1)*100
  summary[mode]['p99_change_pct']=(summary[mode]['latency_p99_ms']['mean']/summary['baseline']['latency_p99_ms']['mean']-1)*100
(ROOT/'analysis.json').write_text(json.dumps({'trials':rows,'summary':summary},indent=2))
for mode,s in summary.items():
 print(mode,'qps',round(s['qps']['mean'],2),'p99ms',round(s['latency_p99_ms']['mean'],3),'n',s['trials'])
 if 'worker' in s:print(' worker cpu/rss',s['worker']['cpu_one_core_pct']['mean'],s['worker']['rss_mean_mib']['mean'],'collect us',s['collection_us']['mean'],'DBus',s['db_us']['mean'])
