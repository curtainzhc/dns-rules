#!/bin/bash
# 临时只读诊断：抓 Apple 密码重置被拦的域。不修改任何配置。
set -u
AGH="http://127.0.0.1:3000"
AGH_PASS="${AGH_PASS:-$(cat /etc/luckdns/agh_pass 2>/dev/null)}"

curl -s -m 40 -u "admin:${AGH_PASS}" "$AGH/control/querylog?limit=20000&response_status=all" > /tmp/ql.json
python3 <<'PY'
import json
from collections import defaultdict

d = json.load(open('/tmp/ql.json'))
rows = d.get('data') or []

def qh(r):
    return ((r.get('question') or {}).get('name') or '').rstrip('.').lower()

def client(r):
    return r.get('client') or ''

def rulehit(r):
    rs = r.get('rules') or []
    out = []
    for x in rs:
        if isinstance(x, dict):
            out.append(x.get('text') or '')
    return out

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
print('时间范围:', min(times), '~', max(times), '| 记录', len(rows))
print()

print('=== 12:15~12:38 全部客户端查询（含被拦），Apple/账户相关优先 ===')
sub = [r for r in rows if '2026-12-14 12:15' <= ts(r) <= '2026-12-14 12:38']
sub.sort(key=lambda r: ts(r))
print('该时段查询总数:', len(sub))
print()

appk = ('apple', 'icloud', 'itunes', 'mzstatic', 'akadns', 'me.com', 'icloud')
print('--- Apple 相关（全部，标注拦截状态）---')
for r in sub:
    n = qh(r)
    if not n:
        continue
    if any(k in n for k in appk):
        tag = 'BLOCK' if blocked(r) else 'ALLOW'
        rr = ','.join([x for x in rulehit(r) if x][:1])
        print(f"{ts(r)[11:]} {tag:5s} {client(r):<16s} {n:55s} {rr}")
print()

print('--- 该时段所有被拦域名（去重按次数）---')
blk = defaultdict(lambda: {'n': 0, 'rule': '', 'clients': set()})
for r in sub:
    if not blocked(r):
        continue
    n = qh(r)
    if not n: continue
    a = blk[n]
    a['n'] += 1
    a['clients'].add(client(r))
    rr = [x for x in rulehit(r) if x]
    if rr and not a['rule']:
        a['rule'] = rr[0][:70]
for n, a in sorted(blk.items(), key=lambda x: -x[1]['n'])[:50]:
    print(f"{a['n']:4d}  {n:<52s} {a['rule']}")
PY
