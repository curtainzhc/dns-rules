#!/bin/bash
# 临时只读诊断：确认是否走 HTTPDNS 绕过系统 DNS。不修改任何配置。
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

def blocked(r):
    vals = [a.get('value') or '' for a in (r.get('answer') or [])]
    if any(v == '0.0.0.0' for v in vals):
        return True
    if r.get('rules'):
        return True
    return (r.get('reason') or '') != 'NotFilteredNotFound'

def ts(r):
    return (r.get('time') or '')[:19].replace('T', ' ')

# 1) HTTPDNS 迹象
print('=== HTTPDNS / DoH 相关域名（腾讯或其它）===')
httpdns = defaultdict(int)
for r in rows:
    n = qh(r)
    if not n:
        continue
    if 'httpdns' in n or 'doh' in n or ('dns' in n and 'qq.com' in n) or 'dns.weixin' in n:
        httpdns[n] += 1
for n, c in sorted(httpdns.items(), key=lambda x: -x[1])[:20]:
    print(f'{c:5d}  {n}')
print('命中:', len(httpdns))
print()

# 2) 11:18~11:34 用户手机全部查询（含被拦），按时间排序看打开 App 的序列
PHONES = {'112.97.193.190', '223.104.88.173', '113.79.13.167', '113.79.13.252', '14.150.43.222'}
sub = [r for r in rows if client(r) in PHONES and '2026-12-14 11:18' <= ts(r) <= '2026-12-14 11:34']
sub.sort(key=lambda r: ts(r))
print(f'=== 11:18~11:34 手机查询序列（共 {len(sub)} 条）===')
for r in sub[:120]:
    tag = 'BLOCK' if blocked(r) else 'ALLOW'
    print(f"{ts(r)[11:]}  {tag:5s} {client(r):<16s} {qh(r)}")
print()

# 3) 判断：这段时间腾讯视频App相关域有没有出现
tvkw = ('vv.video', 'v.qq.com', 'video.qq', 'qqlive', 'gtimg', 'gdt', 'sdk.e.qq')
tvhits = [r for r in sub if any(k in qh(r) for k in tvkw)]
print('该时段腾讯视频/广告相关查询条数:', len(tvhits))
for r in tvhits[:30]:
    tag = 'BLOCK' if blocked(r) else 'ALLOW'
    print(f"  {ts(r)[11:]} {tag:5s} {qh(r)}")
PY
