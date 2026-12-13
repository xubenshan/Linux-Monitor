"""Offline analysis, Python 3.10+, standard library. All timings in raw/ are from the VM."""
import csv
from math import ceil
from pathlib import Path
from statistics import fmean as mean

HERE = Path(__file__).resolve().parent
RAW = HERE / 'raw'
OUT = HERE / 'results'
OUT.mkdir(exist_ok=True)
SCENES = ['idle', 'load']
MODES = 'ABC'
PERIODS = [1, 2, 10]


def read(name):
    with (RAW / (name + '.csv')).open(newline='') as f:
        return list(csv.DictReader(f))


def write(name, rows):
    with (OUT / (name + '.csv')).open('w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator='\n')
        writer.writeheader()
        for row in rows:
            writer.writerow({k: round(v, 9) if isinstance(v, float) else v for k, v in row.items()})


def dist(values):
    x = sorted(values)
    assert x and x[0] >= 0
    return dict(n=len(x), mean_us=mean(x),
                **{f'p{p}_us': x[ceil(p * len(x) / 100) - 1] for p in (50, 95, 99)},
                max_us=x[-1])


def speeds(rows):
    return dist([int(row['elapsed_ns']) / 1000 for row in rows])


def changes(rows):
    return dict(cpu_changes=sum(int(x['cpu_changed']) for x in rows),
                soft_changes=sum(int(x['soft_changed']) for x in rows),
                both_changes=sum(x['cpu_changed'] == x['soft_changed'] == '1' for x in rows))


def meta(filename):
    matches = [x for x in read('runs') if x['file'] == filename]
    assert len(matches) == 1, filename
    return matches[0]


def readings(filename):
    m = meta(filename)
    rows = read(filename)
    start = 0 if m['kind'] == 'period' else 1
    assert [int(x['seq']) for x in rows] == list(range(start, int(m['count']) + 1))
    for a, b in zip(rows, rows[1:]):
        assert int(a['mono_ns']) < int(b['mono_ns'])
        for k in ('cpu', 'soft'):
            assert (a[k+'_hash'] != b[k+'_hash']) == bool(int(b[k+'_changed']))
    return rows


def micro():
    timing, phases, gains = [], [], []
    for scene in SCENES:
        methods = {}
        for mode in MODES:
            combined = []
            for rnd in (1, 2, 3):
                file = f'{scene}-micro-{mode}{rnd}'
                rows = readings(file)
                assert len(rows) == 1500 and int(meta(file)['warmups']) == 100
                combined.extend(rows)
                timing.append(dict(scene=scene, mode=mode, run=rnd, **speeds(rows), **changes(rows)))
            methods[mode] = speeds(combined)['mean_us']
            timing.append(dict(scene=scene, mode=mode, run='all', **speeds(combined), **changes(combined)))
        for src, dst in [('A','C'), ('B','C'), ('A','B')]:
            gains.append(dict(scene=scene, baseline=src, mode=dst,
                              decrease_pct=100*(1-methods[dst]/methods[src]),
                              ratio=methods[src]/methods[dst]))
        rows = readings(scene+'-split-B')
        phase = {}
        for step in ('open','mmap','read','munmap','close'):
            phase[step] = mean(sum(int(x[k+'_'+step+'_ns']) for k in ('cpu','soft')) for x in rows)/1000
        full = speeds(rows)['mean_us']
        life = sum(phase.values()) - phase['read']
        phases.append(dict(scene=scene, n=len(rows), total_us=full, **phase,
                           other_us=full-sum(phase.values()), lifecycle_pct=100*life/full,
                           map_unmap_pct=100*(phase['mmap']+phase['munmap'])/full))
    write('micro', timing)
    write('gains', gains)
    write('stages', phases)


def digest(rows):
    h = 1469598103934665603
    for r in rows:
        for v in r:
            h = ((h ^ v) * 1099511628211) % (2**64)
    return str(h)


def check_frames(name, obs):
    counters = read(name+'-counters')
    assert len(counters) == 6 * len(obs)
    frames = []
    for i, sample in enumerate(obs):
        block = counters[6*i:6*i+6]
        assert all(int(x['seq']) == i and int(x['core']) == j for j,x in enumerate(block))
        values = [list(map(int, x.values()))[2:] for x in block]
        assert all(len(r) == 20 and any(r[:10]) and any(r[10:]) for r in values)
        assert sample['cpu_hash'] == digest([r[:10] for r in values])
        assert sample['soft_hash'] == digest([r[10:] for r in values])
        frames.append(values)
    return frames


def busy(ticks):
    return 100 * (1 - (ticks[3] + ticks[4]) / sum(ticks))


def period():
    stats, validation, quality, anomalies = [], [], [], []
    for scene in SCENES:
        reference = read(scene+'-period-mpstat')
        assert len(reference) == 120
        ref = [float(r['busy']) for r in reference]
        for p in PERIODS:
            for mode in MODES:
                name = f'{scene}-p{p}-{mode}'
                obs = readings(name)
                m = meta(name)
                frames = check_frames(name, obs)
                rss = [x for x in read(scene+'-rss') if x['mode']==mode and int(x['period_s'])==p]
                assert len(rss) == 120 and len(obs) == 120//p+1 and len(set(x['pid'] for x in rss)) == 1
                total = [0]*8
                errors, gaps, paired, valid_reads = [], [], [], []
                for i in range(1,len(obs)):
                    row = obs[i]
                    gap = (int(row['mono_ns'])-int(obs[i-1]['mono_ns']))/1e9
                    gaps.append(gap)
                    current = frames[i]
                    previous = frames[i-1]
                    diff = [[b-a for a,b in zip(old,new)] for old,new in zip(previous,current)]
                    ticks = [sum(d[k] for d in diff) for k in range(8)]
                    soft = sum(sum(d[10:]) for d in diff)
                    status = 'ok'
                    if any(v<0 for d in diff for v in d):
                        status = 'counter_regression'
                        for j, core in enumerate(diff):
                            for k, v in enumerate(core):
                                if v < 0:
                                    fields = 'user nice system idle iowait irq softirq steal guest guest_nice hi timer net_tx net_rx block irq_poll tasklet sched hrtimer rcu'.split()
                                    anomalies.append(dict(scene=scene, period_s=p, mode=mode, seq=i, core=j,
                                                          field=fields[k], before=previous[j][k], after=current[j][k]))
                    elif sum(ticks)==0 or not soft:
                        status = 'unchanged'
                    elif not all(sum(d[:8]) > 0 for d in diff):
                        status = 'partial'
                    target = mean(ref[(i-1)*p:i*p])
                    pct = ''
                    if status=='ok':
                        total = [a+b for a,b in zip(total,ticks)]
                        pct = busy(ticks)
                        errors.append(abs(pct-target))
                        paired.append(target)
                        valid_reads.append(int(row["elapsed_ns"])/1000)
                    validation.append(dict(scene=scene, period_s=p, mode=mode, seq=i, gap_s=gap, status=status,
                                           cpu_ticks=sum(ticks), soft_events=soft, busy_pct=pct, mpstat_pct=target))
                assert errors, name
                wall_ns = int(m['wall1_ns'])-int(m['wall0_ns'])
                cpu_ns = int(m['cpu1_ns'])-int(m['cpu0_ns'])
                assert wall_ns>0 and cpu_ns>0
                mem = [int(r['rss_kib'])/1024 for r in rss]
                stats.append(dict(scene=scene, period_s=p, mode=mode, valid=len(errors), calls=len(obs)-1,
                                  wall_s=wall_ns/1e9, cpu_ms=cpu_ns/1e6, one_core_pct=100*cpu_ns/wall_ns,
                                  cpu_us_per_s=1e6*cpu_ns/wall_ns, rss_mib=mean(mem), max_rss_mib=max(mem),
                                  valid_mean_us=mean(valid_reads), **speeds(obs[1:])))
                quality.append(dict(scene=scene, period_s=p, mode=mode, valid=len(errors),
                                    mean_gap_s=mean(gaps), min_gap_s=min(gaps), max_gap_s=max(gaps),
                                    busy_pct=busy(total), mpstat_pct=mean(paired), diff_pp=busy(total)-mean(paired),
                                    paired_mae_pp=mean(errors), **changes(obs[1:])))
    write('period',stats)
    write('validation',validation)
    write('quality',quality)
    if anomalies:
        write('regressions',anomalies)
    return stats


def background(periods):
    callbacks, budget, load = [], [], []
    for scene in SCENES:
        for stage,n in [('micro',4),('period',120),('background',40)]:
            ref = read(scene+'-'+stage+'-mpstat')
            assert len(ref) == n
            load.append(dict(scene=scene, stage=stage, n=n, busy_pct=mean(float(r['busy']) for r in ref)))
        data = read(scene+'-callbacks')
        duration = (int(data[0]['window_end_ns']) - int(data[0]['window_start_ns']))/1e9
        cost = 0
        for module in ('cpu','soft'):
            selected = [r for r in data if r['module']==module]
            assert len(selected)>30 and all(int(r['elapsed_ns'])>0 for r in selected)
            gaps = [(int(y['start_ns']) - int(x['start_ns']))/1e9 for x,y in zip(selected,selected[1:])]
            times = [int(r['elapsed_ns']) / 1000 for r in selected]
            per_sec = sum(times)/duration
            cost += per_sec
            callbacks.append(dict(scene=scene, module=module, duration_s=duration,
                                   avg_gap_s=mean(gaps), min_gap_s=min(gaps), max_gap_s=max(gaps),
                                   **dist(times), us_per_s=per_sec, core_pct=per_sec/10000))
        for p in PERIODS:
            usage = {x['mode']:x['cpu_us_per_s'] for x in periods if x['scene']==scene and x['period_s']==p}
            budget.append(dict(scene=scene, period_s=p, A=usage['A'], B=usage['B'], C=usage['C'],
                               foreground_saved=usage['A']-usage['C'], observed_callbacks=cost,
                               B_plus_callbacks=usage['B']+cost, C_plus_callbacks=usage['C']+cost,
                               estimated_net_saved=usage['A']-usage['C']-cost,
                               estimated_pct=100*(usage['A']-usage['C']-cost)/usage['A'],
                               process_reduction_pct=100*(1-usage['C']/usage['A'])))
    write('callbacks',callbacks)
    write('budget',budget)
    write('mpstat',load)


def diagnostics():
    pairs = []
    for scene in SCENES:
        for p in PERIODS:
            b,c = [read(f'{scene}-p{p}-{m}-counters') for m in 'BC']
            assert len(b) == len(c)
            pairs.append(dict(scene=scene, period_s=p, core_rows=len(b),
                              different_rows=sum(x != y for x,y in zip(b,c))))
    write('matching', pairs)
    if (RAW/'clock.csv').exists():
        ns = [int(r['elapsed_ns']) for r in read('clock')]
        write('clock', [dict(n=len(ns), zeros=ns.count(0), ns41=ns.count(41),
                             ns42=ns.count(42), max_ns=max(ns))])


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Run without -O: assertions are used for validation')
    micro()
    periodic = period()
    background(periodic)
    diagnostics()
    print('Validated 18 timed batches, 2 split batches, 18 periodic processes and 4 timer series.')
