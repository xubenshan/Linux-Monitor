"""Execute in a fresh report directory after prepare.sh, build.sh and enable.sh."""
import contextlib,csv,datetime,json,os,pathlib,signal,subprocess as sp,time
from pathlib import Path
os.chdir(Path(__file__).resolve().parent)
os.environ.update(LC_ALL="C",S_TIME_FORMAT="ISO")
raw=Path('raw')
logs=Path('logs')
work=Path('.work')
for p in (raw,logs,work):p.mkdir(exist_ok=True)
if (raw/'runs.csv').exists():raise SystemExit('Existing results: use a fresh directory')
assert all(os.access('/dev/'+d,os.R_OK) for d in ('cpu_stat_monitor','cpu_softirq_monitor'))
assert Path('/sys/devices/system/cpu/online').read_text().strip()=='0-5'
trace=work/'trace'
base=['taskset','-c','1','.work/collect']
out=(raw/'runs.csv').open('x',buffering=1)
rows=csv.writer(out)
rows.writerow('scenario,kind,mode,group,file,count,wall0_ns,wall1_ns,cpu0_ns,cpu1_ns,setup_ns,teardown_ns,warmups'.split(','))
def log(*args):print(datetime.datetime.now().astimezone().isoformat(), time.monotonic_ns(),*args,flush=True)
def wait(t):
    while t>time.monotonic():time.sleep(max(0,t-time.monotonic()))
@contextlib.contextmanager
def scenario(name,stage):
    p=None
    if name=='load':
        cmd=['taskset','-c','3-5','stress','--cpu','3','--timeout','240']
        log('start',' '.join(cmd))
        p=sp.Popen(cmd,stdout=sp.DEVNULL,stderr=sp.STDOUT,start_new_session=True)
    try:
        time.sleep(6 if name=='load' else 4)
        if p:assert p.poll() is None
        log(stage,name,'started')
        yield
        if p:assert p.poll() is None,'load ended prematurely'
    finally:
        if p and p.poll() is None:os.killpg(p.pid,signal.SIGTERM);p.wait()
        log(stage,name,'finished')
def store(meta,p):
    data,err=p.communicate(timeout=15)
    if err:log('stderr',meta,err.strip())
    if p.returncode!=0 or len(data.strip().split(','))!=7:raise RuntimeError((meta,p.returncode,err))
    rows.writerow([*meta,*data.strip().split(',')])
    log('ok',meta)
def start(meta,*args):
    _,op,m,_,file,n=meta
    cmd=base+[m,op,str(n),str(raw/file),*map(str,args)]
    return sp.Popen(cmd,stdout=sp.PIPE,stderr=sp.PIPE,text=True)
def mpstart(n):
    before=time.monotonic_ns()
    p=sp.Popen(['mpstat','-o','JSON','1',str(n)],text=True,stdout=sp.PIPE,stderr=sp.PIPE)
    return p,before
def mpfinish(handle,file):
    p,before=handle
    data,err=p.communicate(timeout=20)
    if p.returncode: raise RuntimeError(err)
    host=json.loads(data)['sysstat']['hosts'][0]
    assert host['number-of-cpus']==6
    with (raw/(file+'-mpstat.csv')).open('x') as f:
        w=csv.writer(f);w.writerow(['launch_mono_ns','seq','timestamp','usr','nice','sys','iowait','irq','soft','steal','guest','gnice','idle','busy'])
        for i,s in enumerate(host['statistics'],1):
            d=s['cpu-load'][0]
            assert d['cpu']=='all'
            w.writerow([before,i,s['timestamp'],*[d[k] for k in 'usr nice sys iowait irq soft steal guest gnice idle'.split()],round(100-d['idle']-d['iowait'],3)])
def micro(name):
    # Drain stdout concurrently in a small mpstat capture.
    ref=mpstart(4)
    for r,order in enumerate(('ABC','BCA','CAB'),1):
        for m in order:
            meta=(name,'micro',m,r,f'{name}-micro-{m}{r}',1500)
            p=start(meta);store(meta,p)
            time.sleep(.12)
    meta=(name,'split','B',1,name+'-split-B',400)
    store(meta,start(meta))
    mpfinish(ref,name+'-micro')
def periodic(name):
    seconds=120
    jobs=[];t0=time.monotonic()+2.5
    try:
        for j,period in enumerate((1,2,10)):
            for i,m in enumerate(('ABC','BCA','CAB')[j]):
                meta=(name,'period',m,period,f'{name}-p{period}-{m}',seconds//period)
                t=int((t0+(3*j+i)*.012)*1e9)
                p=start(meta,period,t)
                jobs.append((meta,p))
                log('scheduled',meta,p.pid,t)
        wait(t0)
        # Write mpstat output to a private file to avoid pipe backpressure.
        path=work/(name+'.mpstat')
        with path.open('w') as stream:
            before=time.monotonic_ns()
            mp=sp.Popen(['mpstat','-o','JSON','1',str(seconds)],text=True,stdout=stream,stderr=sp.PIPE)
        with (raw/(name+'-rss.csv')).open('x',buffering=1) as file:
            w=csv.writer(file);w.writerow(['seq','mono_ns','mode','period_s','pid','rss_kib','pss_kib'])
            for i in range(seconds):
                wait(t0+i+.5)
                for meta,p in jobs:
                    assert p.poll() is None,(meta,p.returncode,p.stderr.read())
                    d={s.split(':')[0]:s.split()[1] for s in Path(f'/proc/{p.pid}/smaps_rollup').read_text().splitlines()[1:] if ':' in s}
                    w.writerow([i+1,time.monotonic_ns(),meta[2],meta[3],p.pid,d['Rss'],d['Pss']])
                if (i+1)%30==0:log('elapsed',name,i+1)
        for meta,p in jobs:store(meta,p)
        _,err=mp.communicate(timeout=10)
        if mp.returncode:raise RuntimeError(err)
        class Capture:
            returncode=0
            def communicate(self,timeout):return path.read_text(),err
        mpfinish((Capture(),before),name+'-period')
    finally:
        for meta,p in jobs:
            if p.poll() is None:p.terminate();p.wait()
def background(name):
    # Independent timer span: no foreground reader and no module reload.
    trace.touch()
    try:
        time.sleep(4)
        a=time.monotonic_ns()
        ref=mpstart(40)
        # 40 seconds of JSON may exceed a pipe buffer, drain immediately.
        mpfinish_long(ref,name+'-background')
        b=time.monotonic_ns()
    finally:
        trace.unlink(missing_ok=True)
        time.sleep(1.5)
    got=[0,0]
    with (raw/(name+'-callbacks.csv')).open('x') as f:
        w=csv.writer(f);w.writerow(['window_start_ns','window_end_ns','start_ns','core','module','elapsed_ns'])
        for s in (work/'modules.log').read_text().splitlines():
            if not s.startswith('callback,'):continue
            t,core,k,ns=map(int,s.split(',')[1:])
            if a<=t and t+ns<=b:
                got[k-1]+=1
                w.writerow([a,b,t,core,['cpu','soft'][k-1],ns])
    log('callbacks',name,got)
    assert min(got)>30
def mpfinish_long(handle,file):
    p,t=handle
    data,err=p.communicate(timeout=60)
    if p.returncode:raise RuntimeError(err)
    class Capture:
        returncode=0
        def communicate(self,timeout):return data,err
    mpfinish((Capture(),t),file)
for func in (micro,periodic,background):
    for name in ('idle','load'):
        with scenario(name,func.__name__):func(name)
out.close()
log('complete')
