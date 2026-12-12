from pathlib import Path
import json,statistics as st
P=Path(__file__).parent;R=P/'results';rows=json.loads((R/'analysis.json').read_text());by={x['phase']:x for x in rows};workers=[json.loads(l) for l in (R/'worker.jsonl').read_text().splitlines()]
checks={}
for phase in ['baseline','cpu-four']:
 refs=json.loads((R/phase/'reference.json').read_text());windows=json.loads((R/phase/'aligned-windows.json').read_text());states={k:[] for k in ['user','system','iowait']}
 for win in windows:
  w=min(workers,key=lambda x:abs(x['wall_ns']/1e9-win['end']));cpu=w['data']['cpuStat'][0]
  a=min(refs,key=lambda x:abs(x['time']-win['start']))['cpu']['cpu'];b=min(refs,key=lambda x:abs(x['time']-win['end']))['cpu']['cpu'];delta=[b-a for a,b in zip(a,b)];total=sum(delta[:8])
  for name,index,field in [('user',0,'usrPercent'),('system',2,'systemPercent'),('iowait',4,'ioWaitPercent')]:states[name].append({'worker':cpu.get(field,0),'reference':delta[index]/total*100})
 checks[phase]={name:{'worker':st.mean(v['worker'] for v in vals),'reference':st.mean(v['reference'] for v in vals)} for name,vals in states.items()}
(R/'cpu-state-validation.json').write_text(json.dumps(checks,indent=2))
assert len(rows)==9
assert abs(by['cpu-four']['cpu']['cpu']['worker']-by['cpu-four']['mpstat']['cpu'])<.5
assert 65<by['cpu-four']['cpu']['cpu']['worker']<80
assert checks['cpu-four']['user']['worker']>checks['baseline']['user']['worker']+50
assert abs(checks['cpu-four']['user']['worker']-checks['cpu-four']['user']['reference'])<.5
assert 2000<by['memory-2GiB']['memory']['rss_mib']<2200
assert abs(by['memory-2GiB']['memory']['worker_used_pct']-by['memory-2GiB']['memory']['reference_used_pct'])<.5
assert 'CPU_HIGH' in by['cpu-four']['manager']['anomalies_configured']
assert 'MEM_HIGH' in by['memory-2GiB']['manager']['anomalies_configured']
for phase,key in [('disk-seqwrite','write_bytes_per_sec'),('disk-randread','read_iops')]:
 assert by[phase]['fio']['error']==0
 assert by[phase]['disk']['vda'][key]['error_pct']<3
for phase in ['network-tx-100M','network-rx-100M']:assert by[phase]['iperf']['worker_vs_payload_pct']<2
for phase in rows:assert phase['manager']['history_records']>0
for method in ['QueryPerformance','QueryNetDetail','QueryMemDetail','QueryDiskDetail','QuerySoftIrqDetail']:assert json.loads((R/(method+'.json')).read_text()).get('records'),method
assert json.loads((R/'reconnect-check.json').read_text())['pass']
assert by['recovery']['cpu']['cpu']['worker']<10
text='PASS: stress CPU4 and user-state comparison; physical memory RSS; sync-I/O; fio write/read counters; iperf3 bidirectional rate; five-table historical queries; configured alerts; recovery; MySQL read-connection reconnect.\n'
(R/'verification.txt').write_text(text);print(text);print(json.dumps(checks,indent=2))
