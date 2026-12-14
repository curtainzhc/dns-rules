#!/bin/bash
# 临时只读诊断：确认 AGH 可见的客户端与域名分布。不修改任何配置。
set -u
AGH="http://127.0.0.1:3000"
AGH_PASS="${AGH_PASS:-$(cat /etc/luckdns/agh_pass 2>/dev/null)}"

echo "=== 拉取查询日志 ==="
curl -s -m 40 -u "admin:${AGH_PASS}" "$AGH/control/querylog?limit=20000&response_status=all" > /tmp/ql.json
ls -la /tmp/ql.json
echo ""

echo "=== 统计概览 ==="
curl -s -m 20 -u "admin:${AGH_PASS}" "$AGH/control/stats" 2>/dev/null | python3 -c "
import sys, json
d = json.load(sys.stdin)
print('总查询(今日):', d.get('num_dns_queries'))
print('拦截(今日):', d.get('num_blocked_filtering'))
print('平均处理时间:', d.get('avg_processing_time'))
"

python3 <<'PY'
import json
from collections import defaultdict

d = json.load(open('/tmp/ql.json'))
rows = d.get('data') or []

clients = defaultdict(int)
domains = defaultdict(int)
tmin, tmax = '', ''
for r in rows:
    c = r.get('IP') or '(unknown)'
    clients[c] += 1
    qh = (r.get('QH') or '').rstrip('.').lower()
    if qh:
        domains[qh] += 1
    t = r.get('T') or ''
    if t:
        if not tmin or t < tmin: tmin = t
        if not tmax or t > tmax: tmax = t

print('时间范围:', tmin, '~', tmax)
print()
print('=== 客户端分布（前15）===')
for c, n in sorted(clients.items(), key=lambda x: -x[1])[:15]:
    print(f'{n:6d}  {c}')
print()
print('=== 热门域名（前20）===')
for qh, n in sorted(domains.items(), key=lambda x: -x[1])[:20]:
    print(f'{n:6d}  {qh}')
print()
qq = [qh for qh in domains if 'qq.com' in qh or 'gtimg' in qh]
print('含 qq.com/gtimg 的域名数:', len(qq), qq[:15])
PY
