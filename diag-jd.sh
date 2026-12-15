#!/bin/bash
# 临时只读诊断：京东 App 白屏抓域。不修改任何配置。
set -u
AGH="http://127.0.0.1:3000"
AUTH="admin:$(cat /etc/luckdns/agh_pass 2>/dev/null)"

curl -s -m 40 -u "$AUTH" "$AGH/control/querylog?limit=20000&response_status=all" > /tmp/ql.json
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
print()

sub = [r for r in rows if '2026-12-15 14:35' <= ts(r) <= '2026-12-15 15:10']
print('该时段查询总数:', len(sub))
if not sub:
    print('无该时段记录，打印最近 50 条时间样例:')
    for t in times[-50:]:
        print(' ', t)
print()

cl = defaultdict(int)
for r in sub:
    cl[client(r)] += 1
print('=== 该时段活跃客户端 ===')
for c, n in sorted(cl.items(), key=lambda x: -x[1])[:12]:
    print(f'  {n:5d}  {c}')
print()

kw = ('jd.com', '360buy', 'jingdong', 'jdl', 'jd.hk', 'jcloud', 'jdpay', '3.cn',
      'jdads', 'jddj', 'jdhealth', 'jdwl', 'jdfin', 'jdt')

print('=== 京东相关域名（该时段，含被拦/放行）===')
hit = defaultdict(lambda: {'b': 0, 'a': 0, 'ip': ''})
for r in sub:
    n = qh(r)
    if n and any(k in n for k in kw):
        h = hit[n]
        if blocked(r):
            h['b'] += 1
        else:
            h['a'] += 1
            if not h['ip']:
                vals = [a.get('value') or '' for a in (r.get('answer') or []) if (a.get('type') or '') == 'A']
                h['ip'] = ','.join(vals[:2])
for n, h in sorted(hit.items(), key=lambda x: -(x[1]['b'] + x[1]['a']))[:80]:
    print(f"  blocked={h['b']:3d} allow={h['a']:3d}  {n}  {h['ip'] if h['a'] else ''}")
print('京东相关命中域名数:', len(hit))
print()

print('=== 该时段所有被拦域名（按次数 TOP 60）===')
agg = defaultdict(int)
for r in sub:
    if blocked(r):
        n = qh(r)
        if n:
            agg[n] += 1
for n, c in sorted(agg.items(), key=lambda x: -x[1])[:60]:
    print(f'  {c:5d}  {n}')
print('被拦域名总数:', len(agg))
print()

print('=== 该时段全部查询中 域名含 jd 的（含被拦/放行）===')
hit2 = defaultdict(lambda: [0, 0])
for r in sub:
    n = qh(r)
    if n and ('jd' in n or '360buy' in n):
        hit2[n][0 if blocked(r) else 1] += 1
for n, (b, a) in sorted(hit2.items(), key=lambda x: -(x[1][0] + x[1][1]))[:60]:
    print(f'  blocked={b:3d} allow={a:3d}  {n}')

print()
print('=== 该时段被拦明细（时间序，前 120 条）===')
sub.sort(key=lambda r: ts(r))
cnt = 0
for r in sub:
    if blocked(r):
        print(f"{ts(r)[11:]} BLOCK {client(r):<16s} {qh(r)}")
        cnt += 1
        if cnt >= 120:
            break
PY
