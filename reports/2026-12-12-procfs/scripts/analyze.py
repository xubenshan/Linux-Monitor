"""Offline re-evaluation using only saved raw files. Does not start services or connect to MySQL."""
import csv,pathlib,json,datetime as dt,statistics as st,math,collections as co,re
R=pathlib.Path(__file__).resolve().parents[1]
L=R/'logs'; M=R/'metrics'
def lines(p):return p.read_text().splitlines()
def rows(p,sep=','):
    with p.open(newline='') as f:return list(csv.DictReader(f,delimiter=sep))
def save(p,d):p.write_text(json.dumps(d,indent=2,ensure_ascii=False,allow_nan=False)+'\n')
def stats(v):
    return dict(n=len(v),mean=st.fmean(v),min=min(v),max=max(v))
def local(ns):return dt.datetime.fromtimestamp(ns/1e9,dt.timezone(dt.timedelta(hours=8)))
def near(a,b):return math.isclose(float(a),float(b),rel_tol=0.00002,abs_tol=0.00001)
def within(ns):return meta['start_ns']<=int(ns)<=meta['end_ns']
meta=json.loads((L/'run.json').read_text())
result={'window_start':local(meta['start_ns']).isoformat(),'window_end':local(meta['end_ns']).isoformat(),
        'warmup_s':(meta['start_ns']-meta['warmup_ns'])/1e9}
raw=rows(R/'resources.csv')
for name in ('worker','manager'):
    r=[x for x in raw if x['role']==name]
    assert len(set(x['start_ticks'] for x in r))==1 and all(int(x['pid'])==meta['pids'][name] for x in r)
    assert [int(x['seq']) for x in r]==list(range(len(r)))
    delta=lambda x,y,key:int(y[key])-int(x[key])
    cpu=[]; rss=[]; periods=[]
    for x,y in zip(r,r[1:]):
        elapsed=delta(x,y,'mono_ns')
        assert elapsed>0 and delta(x,y,'cpu_ns')>=0 and int(y['rss_kib'])>0
        periods.append(elapsed/1e9)
        cpu.append(100*delta(x,y,'cpu_ns')/elapsed)
        rss.append(int(y['rss_kib'])/1024)
        assert math.isclose(cpu[-1],float(y['cpu_pct_one_core']))
    assert sum(periods)>=120
    result[name]=dict(pid=meta['pids'][name],duration_s=sum(periods),period_s=stats(periods),
                      cpu_pct_one_core=stats(cpu),rss_mib=stats(rss),
                      cpu_time_s=delta(r[0],r[-1],'cpu_ns')/1e9,
                      cpu_weighted_pct=100*delta(r[0],r[-1],'cpu_ns')/delta(r[0],r[-1],'mono_ns'))
w=[json.loads(s) for s in lines(M/'worker.jsonl')]
ev=rows(L/'worker-events.csv')+rows(L/'manager-events.csv')
events={k:[x for x in ev if x['event']==k] for k in ['receive','ack','rpc_return','processed','db_return','fail']}
assert not events['fail'] and all(len(events[k])==len(w) for k in ['receive','ack','rpc_return','processed','db_return'])
assert all(x['line'].endswith(',1') for x in events['rpc_return'])
assert not re.search(r'failed|MYSQL_ERROR|warning:',(L/'manager.log').read_text(),re.I)
counts={}
for state in ['before','after']:
    counts[state]={r['table']:r for r in rows(L/f'db-{state}.tsv','\t')}
db={k:rows(M/f'{k}.tsv','\t') for k in counts['before']}
for k,group in db.items():
    assert len(group)==int(counts['after'][k]['rows'])-int(counts['before'][k]['rows'])
    assert all(int(r['id'])>int(counts['before'][k]['max_id']) for r in group)
perf=db['server_performance']
assert len(perf)==len(w)
logs=[]; idx=[]; cols=['collect_wall_ns','receive_mono_ns','ack_mono_ns']
for i,(packet,p) in enumerate(zip(w,perf)):
    d=packet['data']; host=d['hostInfo']['hostname']+'_'+d['hostInfo']['ipAddress']
    assert host==p['server_name'] and host in events['processed'][i]['line']
    assert events['receive'][i]['line'].endswith(d['name'])
    recv=events['receive'][i]; ack=events['ack'][i]
    assert abs(local(int(recv['wall_ns'])).timestamp()-dt.datetime.fromisoformat(p['timestamp']+'+08:00').timestamp())<1.5
    assert abs(packet['wall_ns']-int(recv['wall_ns']))<1e9
    measure=within(packet['wall_ns'])
    assert measure==within(recv['wall_ns'])==within(ack['wall_ns'])
    if measure:idx.append(i)
    mem=d['memInfo']; cpu=d.get('cpuStat',[])
    assert 0<mem['avail']<=mem['total'] and 0<=mem['usedPercent']<=100
    assert near(mem['usedPercent'],p['mem_used_percent']) and near(d['cpuLoad'].get('loadAvg1',0),p['load_avg_1'])
    assert near(max(x.get('utilPercent',0) for x in d['diskInfo']),p['disk_util_percent'])
    if i>0:
        assert [x['cpuName'] for x in cpu]==['cpu']+['cpu'+str(j) for j in range(6)]
        assert all(0<=x.get('cpuPercent',0)<=100 for x in cpu)
        assert near(cpu[0].get('cpuPercent',0),p['cpu_percent'])
        assert {x['cpu'] for x in d['softIrq']}=={'CPU'+str(j) for j in range(6)}
        assert d['netInfo'] and d['diskInfo']
    bytime=lambda key:[x for x in db[key] if x['timestamp']==p['timestamp'] and x['server_name']==host]
    md=bytime('server_mem_detail')
    assert len(md)==1 and all(near(md[0][k],mem[k]) for k in ['total','avail','free'])
    for table,col,field,identifier,checks in [('server_disk_detail','disk_name','diskInfo','name',[('util_percent','utilPercent'),('reads','reads'),('writes','writes')]),
            ('server_net_detail','net_name','netInfo','name',[('rcv_bytes_rate','rcvRate'),('snd_bytes_rate','sendRate')]),
            ('server_softirq_detail','cpu_name','softIrq','cpu',[('timer','timer'),('net_rx','netRx'),('sched','sched')])]:
        g=bytime(table); assert len(g)==len(d[field])
        indexed={x[col]:x for x in g}
        for item in d[field]:
            rec=indexed[item[identifier]]
            for dest,src in checks:
                assert near(rec[dest],item.get(src,0)),(i,table,dest,rec[dest],item.get(src,0))
    entry=dict(frame=i+1,phase='window' if measure else 'warmup',local_time=local(packet['wall_ns']).isoformat(),
               collect_wall_ns=packet['wall_ns'],receive_mono_ns=int(recv['mono_ns']),ack_mono_ns=int(ack['mono_ns']),
               db_id=p['id'],mysql_time=p['timestamp'],host=host,host_cpu_pct=cpu[0].get('cpuPercent',0) if cpu else '',
               mem_used_pct=mem['usedPercent'],net_count=len(d['netInfo']),disk_count=len(d['diskInfo']),softirq_count=len(d['softIrq']),rpc_ok=1)
    for k in cols:entry[k.split('_')[0]+'_interval_s']=(entry[k]-logs[-1][k])/1e9 if logs and logs[-1]['phase']==entry['phase'] else ''
    logs.append(entry)
with (R/'intervals.csv').open('w',newline='') as f:
    out=csv.DictWriter(f,fieldnames=logs[0]);out.writeheader();out.writerows(logs)
assert idx==list(range(idx[0],idx[-1]+1))
for k in cols:
    label=k.split('_')[0]+'_interval_s'
    result[label]=stats([logs[i][label] for i in idx[1:]])
result.update(frames_all=len(w),frames_window=len(idx),rpc_acks=len(events['ack']),received=len(events['receive']),
              inserts={k:len(g) for k,g in db.items()},window_inserts={k:sum(1 for x in g if x['timestamp'] in {perf[i]['timestamp'] for i in idx}) for k,g in db.items()},
              window_start_id=perf[idx[0]]['id'],window_end_id=perf[idx[-1]]['id'],host=host)
save(M/'sample.json',w[idx[0]])
q=lines(L/'query.log');assert (L/'query.exit').read_text().strip()=='0'
qrows=[line.split('\t') for line in q if re.match(r'^\d{4}-\d\d-',line)]
assert len(qrows)==len(idx) and any(line.startswith('Total: '+str(len(idx))+',') for line in q)
for qr,i in zip(qrows,reversed(idx)):
    p=perf[i];assert qr[1]==host and dt.datetime.fromisoformat(qr[0])==dt.datetime.fromisoformat(p['timestamp']+'+08:00')
    for col,field in enumerate(['cpu_percent','mem_used_percent','disk_util_percent','load_avg_1','score'],2):
        assert abs(float(qr[col])-float(p[field]))<=0.0051,(qr,p,field)
result['query_rows_matched']=len(qrows)
save(R/'summary.json',result)
print((R/'summary.json').read_text())
