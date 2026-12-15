#!/bin/bash
# 临时只读诊断：京东 App 14:54~15:03 查询时间线（只读）
set -u
AGH="http://127.0.0.1:3000"
AUTH="admin:$(cat /etc/luckdns/agh_pass 2>/dev/null)"

curl -s -m 40 -u "$AUTH" "$AGH/control/querylog?limit=30000&response_status=all" > /tmp/ql.json
python3 <<'PY'
import json
from collections import defaultdict

d = json.load(open('/tmp/ql.json'))
rows = d.get('data') or []

def qh(r):
    return ((r.get('question') or {}).get('name') or '').rstrip('.').lower()

def client(r):
    return r.get('client') or ''

def blocked(r):
    vals = [a.get('value') or '' for a in (r.get('answer') or [])]
    if any(v == '0.0.0.0' for v in vals):
        return True
    if r.get('rules'):
        return True
    return (r.get('reason') or '') != 'NotFilteredNotFound'

def ts(r):
    return (r.get('time') or '')[:19].replace('T', ' ')

times = [ts(r) for r in rows if r.get('time')]
print('日志范围:', min(times), '~', max(times), '| 条数', len(rows))

sub = [r for r in rows if '2026-12-15 14:54' <= ts(r) <= '2026-12-15 15:03']
print('14:54~15:03 查询总数:', len(sub))

sub.sort(key=lambda r: ts(r))

print()
print('=== 14:54~15:03 京东相关时间线（全部，含放行）===')
cnt = 0
for r in sub:
    n = qh(r)
    if n and ('jd.com' in n or '360buy' in n or '3.cn' in n or 'jdpay' in n or 'jcloud' in n or 'jddebug' in n or 'jd.hk' in n):
        tag = 'BLOCK' if blocked(r) else 'ALLOW'
        ans = ''
        if tag == 'ALLOW':
            vals = [a.get('value') or '' for a in (r.get('answer') or []) if (a.get('type') or '') == 'A']
            ans = ','.join(vals[:1])
        print(f"{ts(r)[11:]} {tag:5s} {client(r):<16s} {n} {ans}")
        cnt += 1
print('京东相关行数:', cnt)

print()
print('=== 14:54~15:03 按域名聚合的京东被拦情况 ===')
agg = defaultdict(lambda: [0, 0, '', ''])
for r in sub:
    n = qh(r)
    if n and ('jd.com' in n or '360buy' in n or '3.cn' in n or 'jdpay' in n or 'jcloud' in n or 'jddebug' in n or 'jd.hk' in n):
        if blocked(r):
            agg[n][0] += 1
            if not agg[n][2]:
                agg[n][2] = ts(r)[11:]
            agg[n][3] = ts(r)[11:]
        else:
            agg[n][1] += 1
for n, (b, a, t0, t1) in sorted(agg.items(), key=lambda x: -(x[1][0] + x[1][1])):
    print(f'{n:40s} blocked={b:3d} allow={a:3d}  {t0}~{t1}')

print()
print('=== 该窗口被拦截最多的非京东域（对比参照）===')
ag2 = defaultdict(int)
for r in sub:
    if blocked(r):
        ag2[qh(r)] += 1
for n, c in sorted(ag2.items(), key=lambda x: -x[1])[:15]:
    print(f'  {c:4d}  {n}')
PY
