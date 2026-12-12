from pathlib import Path
import json
p=Path(__file__).parent/'results';rows=json.loads((p/'analysis.json').read_text());r={x['phase']:x for x in rows}
assert len(rows)==9
for x in rows:
 assert x['windows']>=2
 assert x['manager']['history_records']>0
 assert abs(x['cpu']['cpu']['worker']-x['mpstat']['cpu'])<.2
 if 'fio' in x:assert x['fio']['error']==0
assert r['cpu-one']['cpu']['cpu0']['worker']>99
assert 16<r['cpu-one']['cpu']['cpu']['worker']<18
assert r['cpu-all']['cpu']['cpu']['worker']>99
assert 'CPU_HIGH' in r['cpu-all']['manager']['anomalies_default']
assert 2000<r['memory-2GiB']['memory']['rss_mib']<2150
assert 1950<r['baseline']['memory']['reference_available_mib']-r['memory-2GiB']['memory']['reference_available_mib']<2150
assert 'MEM_HIGH' in r['memory-2GiB']['manager']['anomalies_configured']
assert 'DISK_HIGH' in r['disk-randread']['manager']['anomalies_default']
for phase,key in [('disk-seqwrite','write_bytes_per_sec'),('disk-randread','read_iops')]:assert r[phase]['disk']['vda'][key]['error_pct']<1
for phase in ['network-tx-100M','network-rx-100M']:assert r[phase]['iperf']['worker_vs_payload_pct']<1
assert r['recovery']['cpu']['cpu']['worker']<2
for name in ['QueryPerformance','QueryNetDetail','QueryDiskDetail','QueryMemDetail','QuerySoftIrqDetail']:
 assert json.loads((p/(name+'.json')).read_text()).get('records'),name
assert json.loads((p/'QueryLatestScore.json').read_text()).get('servers')
assert r['recovery']['manager']['score_mean']>r['cpu-all']['manager']['score_mean']+30
msg='PASS: 9 phases; aligned CPU, memory, disk and network checks; five persisted-data gRPC endpoints; score query; CPU_HIGH, DISK_HIGH and configured MEM_HIGH; post-load recovery.\n'
(p/'verification.txt').write_text(msg);print(msg)
