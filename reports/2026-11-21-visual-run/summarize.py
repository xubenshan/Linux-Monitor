"""Offline phase summary of the original QueryPerformance response, in UTC+8."""
import csv
import datetime as dt
import json
from pathlib import Path

root = Path(__file__).resolve().parent
raw = root / 'raw'
read = lambda f: json.loads((raw / f).read_text())
meta = read('meta.json')
records = read('QueryPerformance.json')['records']
zone = dt.timezone(dt.timedelta(hours=8))

def time_of(row):
    return dt.datetime.fromisoformat(row['timestamp'].replace('Z', '+00:00')).timestamp()

def local(epoch):
    return dt.datetime.fromtimestamp(epoch, zone).isoformat(timespec='milliseconds')

files = sorted(raw.glob('Query*.json'))
assert len(files) == 9 and all(read(f.name) for f in files)
assert any(x['anomaly_type'] == 'CPU_HIGH' for x in read('QueryAnomaly.json')['anomalies'])
assert 'MYSQL_ERROR' not in (raw/'manager-journal.txt').read_text()
assert all(meta['counts_after'][k] > v for k, v in meta['counts_before'].items())
with (root / 'phase-summary.csv').open('w', newline='') as f:
    writer = csv.writer(f, lineterminator='\n')
    writer.writerow(['phase', 'start', 'end', 'matched_rows', 'max_cpu_pct', 'max_memory_pct', 'min_score'])
    for p in meta['phases']:
        rows = [x for x in records if p['start'] <= time_of(x) < p['end']]
        assert rows
        writer.writerow([p['name'], local(p['start']), local(p['end']), len(rows),
                         max(x.get('cpu_percent', 0) for x in rows),
                         max(x.get('mem_used_percent', 0) for x in rows),
                         min(x['score'] for x in rows)])
print('Query rows:', len(records), 'before exact start:', sum(time_of(x) < meta['start'] for x in records))
