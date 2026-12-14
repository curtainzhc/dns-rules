#!/bin/bash
# 临时只读诊断：从 querylog 看用户手机最后一次走 AGH 的时间
set -u
AGH="http://127.0.0.1:3000"
AUTH="admin:$(cat /etc/luckdns/agh_pass 2>/dev/null)"

curl -s -m 40 -u "$AUTH" "$AGH/control/querylog?limit=20000&response_status=all" > /tmp/ql.json
python3 <<'PY'
import json
from collections import defaultdict

d = json.load(open('/tmp/ql.json'))
rows = d.get('data') or []

def client(r):
    return r.get('client') or ''

def ts(r):
    return (r.get('time') or '')[:19].replace('T', ' ')

times = [ts(r) for r in rows if r.get('time')]
print('日志范围:', min(times), '~', max(times), '| 条数', len(rows))
print()

cl = defaultdict(list)
for r in rows:
    c = client(r)
    if c:
        cl[c].append(ts(r))

print('=== 客户端查询时间段 ===')
for c, tslist in sorted(cl.items(), key=lambda x: x[1][-1], reverse=True)[:10]:
    print(f'{c:18s} 次数={len(tslist):5d}  最早={min(tslist)[11:]}  最晚={max(tslist)[11:]}')

print()
print('=== 手机 IP 按小时分布 ===')
for ip in ['112.97.192.209', '113.79.13.252', '112.97.193.190']:
    if ip in cl:
        hourly = defaultdict(int)
        for t in cl[ip]:
            hourly[t[11:13]] += 1
        print(f'{ip}: 总 {len(cl[ip])} 条, 最晚 {max(cl[ip])}')
        for h in sorted(hourly):
            print(f'    {h}点: {hourly[h]}')
    else:
        print(f'{ip}: 无记录')
PY
