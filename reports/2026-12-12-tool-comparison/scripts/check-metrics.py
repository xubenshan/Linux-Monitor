from pathlib import Path
import os,json,csv,statistics as st,datetime as dt,ast
os.chdir(Path(__file__).resolve().parent.parent)
def mean(rows,key):return round(st.mean(float(r[key]) for r in rows),5)
def busy(a,b,c):
 delta=[int(b[c+'_'+k])-int(a[c+'_'+k]) for k in 'usr nice sys idle io irq soft steal'.split()]
 return 100*(1-(delta[3]+delta[4])/sum(delta))
def read(d,p):return list(csv.DictReader(open(d/(p+'.tsv')),delimiter='\t'))
def export(p,rows):
 with p.open('w') as f:
  w=csv.DictWriter(f,rows[0]);w.writeheader();w.writerows(rows)
for d in sorted(Path('raw/monitor').glob('validate-*')):
 if not d.is_dir() or not (d/'performance.tsv').exists():continue
 refs=list(csv.DictReader(open(d/'reference.csv')))
 frames=[json.loads(x) for x in open(d/'worker.jsonl')]
 rows=[];per=read(d,'performance');nets=read(d,'net_detail')
 idx=0;prev=None
 for j,f in enumerate(frames):
  t=f['wall_ns'];x=f['data']
  if j==0 and not x.get('cpuStat') and len(per)<len(frames):continue
  db=per[idx];nd=nets[idx];idx+=1
  assert db['timestamp']==nd['timestamp']
  r=min(refs,key=lambda r:abs(int(r['ns'])-t))
  ph=r['phase'];net=next(n for n in x.get('netInfo',[]) if n['name']=='enp0s1')
  cpu={c['cpuName']:c.get('cpuPercent',0) for c in x.get('cpuStat',[])}
  disk=next(v for v in x['diskInfo'] if v['name']=='vda')
  row=dict(worker_ns=t,phase=ph,ref_diff_ms=(int(r['ns'])-t)/1e6,db_id=db['id'],timestamp=db['timestamp'],dt_s=None,ref_dt_s=None,stable=False,cpu=cpu.get('cpu'),core0=cpu.get('cpu0'),core3=cpu.get('cpu3'),ref_cpu=None,ref0=None,ref3=None,db_cpu=db['cpu_percent'],memory=x['memInfo']['usedPercent'],ref_mem=100*(1-int(r['availKiB'])/int(r['totalKiB'])),db_mem=db['mem_used_percent'],load_KiB=r['loadKiB'],total=x['memInfo']['total'],tx=net.get('sendRate',0),rx=net.get('rcvRate',0),ref_tx=None,ref_rx=None,main_KiB_tx=db['send_rate'],detail_B_tx=nd['snd_bytes_rate'],main_KiB_rx=db['rcv_rate'],detail_B_rx=nd['rcv_bytes_rate'],reads=disk['reads'],ref_reads=r['reads'],writes=disk['writes'],ref_writes=r['writes'],ref_rm=r['rm'],ref_wm=r['wm'],sectors=disk['sectorsRead'],ref_sectors=r['rs'],iops=disk.get('readIops',0),ref_iops=None,read_Bps=disk.get('readBytesPerSec',0),ref_read_Bps=None)
  if prev:
   t0,a=prev
   rd=(int(r['mono'])-int(a['mono']))/1e9
   def rate(key):return (int(r[key])-int(a[key]))/rd
   start=next(int(z['ns']) for z in refs if z['phase']==ph)
   # Require the entire delta window to be inside the load plateau.
   stable=a['phase']==ph and t0-start>500_000_000 and t-start<({'cpu3':11.9,'baseline':5}.get(ph,9.95))*1e9
   row.update(dt_s=(t-t0)/1e9,ref_dt_s=rd,stable=stable,ref_cpu=busy(a,r,'all'),ref0=busy(a,r,'0'),ref3=busy(a,r,'3'),ref_tx=rate('tx'),ref_rx=rate('rx'),ref_iops=rate('reads'),ref_read_Bps=rate('rs')*512)
  prev=t,r
  rows.append(row)
 assert idx==len(per)
 export(d/'aligned.csv',rows)
 summary={}
 for ph,keys in dict(baseline='cpu memory ref_mem',cpu3='cpu ref_cpu db_cpu core0 ref0 core3 ref3',memory='memory ref_mem db_mem load_KiB total',tx='tx ref_tx main_KiB_tx detail_B_tx',rx='rx ref_rx main_KiB_rx detail_B_rx',disk='iops ref_iops read_Bps ref_read_Bps').items():
  rr=[z for z in rows if z['stable'] and z['phase']==ph]
  summary[ph]={'n':len(rr),**{k:mean(rr,k) for k in keys.split()}} if rr else {'n':0}
  if ph in ('rx','tx'):
   result=json.load(open(d/(ph+'.log')))['end']
   summary[ph]['iperf_Mbps']=result['sum_received']['bits_per_second']/1e6
  if ph=='disk':summary[ph]['fio_iops']=json.load(open(d/'disk.log'))['jobs'][0]['read']['iops']
 q=ast.literal_eval((d/'latest.txt').read_text().split(' {',1)[-1].join(['{','']).strip())
 s=next(z for z in q['servers'] if z['serverName'].startswith('monitor-vm_'))
 hit=next(z for z in rows if z['timestamp']==dt.datetime.fromisoformat(s['lastUpdate']).astimezone(dt.timezone(dt.timedelta(hours=8))).strftime('%Y-%m-%d %H:%M:%S'))
 summary['query']=dict(id=hit['db_id'],time=hit['timestamp'],cpu=s['cpuPercent'],worker=hit['cpu'],db=hit['db_cpu'])
 summary.update(max_ref_ms=max(abs(z['ref_diff_ms']) for z in rows),frames=len(frames),db_rows=len(rows),max_cpu_db_pp=max(abs(z['cpu']-float(z['db_cpu'])) for z in rows if z['cpu']!=None))
 (d/'metrics.json').write_text(json.dumps(summary,indent=2))
 print(d,summary)
