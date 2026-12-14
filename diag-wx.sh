#!/bin/bash
# 临时只读诊断：微信公众号文章广告抓域。不修改任何配置。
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

sub = [r for r in rows if '2026-12-14 17:30' <= ts(r) <= '2026-12-14 17:46']
print('该时段查询总数:', len(sub))

cl = defaultdict(int)
for r in sub:
    cl[client(r)] += 1
print('=== 该时段活跃客户端 ===')
for c, n in sorted(cl.items(), key=lambda x: -x[1])[:10]:
    print(f'  {n:5d}  {c}')

sub.sort(key=lambda r: ts(r))
print()
print('=== 17:30~17:46 全部查询（前 160 条）===')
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
for n, c in sorted(agg.items(), key=lambda x: -x[1])[:60]:
    print(f'{c:5d}  {n}')
print('未拦截域名数:', len(agg))
print()

print('=== 微信/广告相关（含被拦，按次数）===')
kw = ('weixin', 'wechat', 'wx.qq', 'qpic', 'sina', 'weibo', 'gdt', 'e.qq.com',
      'tanx', 'pangolin', 'bytedance', 'kuaishou', 'adservice', 'adnet', 'gdtimg', 'gtimg')
hit = defaultdict(lambda: [0, 0])
for r in sub:
    n = qh(r)
    if n and any(k in n for k in kw):
        hit[n][0 if blocked(r) else 1] += 1
for n, (b, a) in sorted(hit.items(), key=lambda x: -(x[1][0] + x[1][1]))[:40]:
    print(f'  blocked={b:3d} allow={a:3d}  {n}')
print('命中域名数:', len(hit))
PY
