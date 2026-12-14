#!/bin/bash
# 临时只读诊断：按时间窗列出未被拦截的域名，定位开屏广告漏拦。不修改任何配置。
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
    q = r.get('question') or {}
    return (q.get('name') or '').rstrip('.').lower()

def client(r):
    return r.get('client') or ''

def vals(r):
    return [a.get('value') or '' for a in (r.get('answer') or [])]

def blocked(r):
    if any(v == '0.0.0.0' for v in vals(r)):
        return True
    if r.get('rules'):
        return True
    return (r.get('reason') or '') != 'NotFilteredNotFound'

# 用户手机的两个蜂窝 IP
PHONES = {'112.97.193.190', '223.104.88.173', '113.79.13.167', '113.79.13.252'}

def ts(r):
    return (r.get('time') or '')[:19].replace('T', ' ')

print('=== 11:15~11:40 期间，手机客户端未被拦截的域名（按次数）===')
agg = defaultdict(lambda: {'n': 0, 'ips': [], 'clients': set(), 'first': '', 'last': ''})
for r in rows:
    t = ts(r)
    if not ('2026-12-14 11:15' <= t <= '2026-12-14 11:40'):
        continue
    c = client(r)
    if c not in PHONES:
        continue
    if blocked(r):
        continue
    name = qh(r)
    if not name:
        continue
    a = agg[name]
    a['n'] += 1
    if vals(r) and not a['ips']:
        a['ips'] = vals(r)[:2]
    a['clients'].add(c)
    if not a['first']: a['first'] = t
    a['last'] = t

for name, a in sorted(agg.items(), key=lambda x: -x[1]['n'])[:60]:
    print(f"{a['n']:4d}  {name:<48s} {a['ips']}")
print('未拦截域名合计:', len(agg))
print()

print('=== 同期被拦截数量统计（前10）===')
blk = defaultdict(int)
for r in rows:
    t = ts(r)
    if not ('2026-12-14 11:15' <= t <= '2026-12-14 11:40'):
        continue
    if client(r) in PHONES and blocked(r):
        blk[qh(r)] += 1
for name, n in sorted(blk.items(), key=lambda x: -x[1])[:10]:
    print(f'{n:5d}  {name}')
print('拦截域名总数:', len(blk))
PY
