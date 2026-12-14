#!/bin/bash
# 临时只读诊断：B站开屏广告抓域。不修改任何配置。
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

sub = [r for r in rows if '2026-12-14 20:32' <= ts(r) <= '2026-12-14 20:50']
print('该时段查询总数:', len(sub))
cl = defaultdict(int)
for r in sub:
    cl[client(r)] += 1
print('活跃客户端:')
for c, n in sorted(cl.items(), key=lambda x: -x[1])[:8]:
    print(f'  {n:5d}  {c}')
print()

print('=== B站相关全部查询（含被拦状态）===')
bl = [r for r in sub if any(k in qh(r) for k in ('bilibili', 'bilivideo', 'biliapi', 'hdslb', 'biliimg', 'bilibili.com', 'b23.tv'))]
bl.sort(key=lambda r: ts(r))
for r in bl[:100]:
    tag = 'BLOCK' if blocked(r) else 'ALLOW'
    print(f"{ts(r)[11:]} {tag:5s} {client(r):<16s} {qh(r)}")
print('B站查询数:', len(bl))
print()

print('=== 该时段未拦截域名（按次数，前50）===')
agg = defaultdict(int)
for r in sub:
    if blocked(r):
        continue
    n = qh(r)
    if n:
        agg[n] += 1
for n, c in sorted(agg.items(), key=lambda x: -x[1])[:50]:
    print(f'{c:5d}  {n}')
print('未拦截域名数:', len(agg))
print()

print('=== 该时段被拦域名（按次数，前30）===')
blk = defaultdict(int)
for r in sub:
    if not blocked(r):
        continue
    n = qh(r)
    if n:
        blk[n] += 1
for n, c in sorted(blk.items(), key=lambda x: -x[1])[:30]:
    print(f'{c:5d}  {n}')
print('被拦域名数:', len(blk))
PY
