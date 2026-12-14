#!/bin/bash
# 临时只读诊断：掌上英雄联盟开屏广告抓域。不修改任何配置。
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

PHONES = {'112.97.193.190', '223.104.88.173', '113.79.13.167', '113.79.13.252', '14.150.43.222'}
sub = [r for r in rows if client(r) in PHONES and '2026-12-14 13:05' <= ts(r) <= '2026-12-14 13:20']
sub.sort(key=lambda r: ts(r))
print(f'=== 13:05~13:20 手机查询（共 {len(sub)} 条）===')
for r in sub[:160]:
    tag = 'BLOCK' if blocked(r) else 'ALLOW'
    print(f"{ts(r)[11:]} {tag:5s} {client(r):<16s} {qh(r)}")
print()

print('=== 该时段未拦截域名（按次数）===')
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

print('=== 微博 / 广告相关（含被拦）===')
kw = ('weibo', 'sina', 'wbimg', 'weibocdn', 'gdt', 'e.qq.com', 'tanx', 'pangolin', 'bytedance', 'kuaishou', 'adservice', 'adnet')
hit = defaultdict(lambda: [0, 0])
for r in sub:
    n = qh(r)
    if n and any(k in n for k in kw):
        hit[n][0 if blocked(r) else 1] += 1
for n, (b, a) in sorted(hit.items(), key=lambda x: -(x[1][0] + x[1][1]))[:30]:
    print(f'  blocked={b:3d} allow={a:3d}  {n}')
print('命中域名数:', len(hit))
PY
