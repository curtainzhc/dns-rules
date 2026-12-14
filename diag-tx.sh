#!/bin/bash
# 临时只读诊断：腾讯视频开屏广告抓域。不修改任何配置。
set -u
AGH="http://127.0.0.1:3000"
AGH_PASS="${AGH_PASS:-$(cat /etc/luckdns/agh_pass 2>/dev/null)}"

echo "=== 拉取最近查询日志 ==="
curl -s -m 40 -u "admin:${AGH_PASS}" "$AGH/control/querylog?limit=10000&response_status=all" > /tmp/ql.json
ls -la /tmp/ql.json
echo ""

python3 - "$@" <<'PY'
import json
from collections import defaultdict

d = json.load(open('/tmp/ql.json'))
rows = d.get('data') or []
kw = ('qq.com', 'gtimg', 'gdt', 'tencent', 'qpic')

def ips_of(r):
    out = []
    for a in (r.get('Answer') or []):
        v = a.get('IP') or a.get('Value') or ''
        if v:
            out.append(v)
    return out

agg = defaultdict(lambda: {'n': 0, 'blocked': 0, 'ips': [], 'clients': set(), 'last': ''})
for r in rows:
    qh = (r.get('QH') or '').rstrip('.').lower()
    if not qh:
        continue
    if not any(k in qh for k in kw):
        continue
    ips = ips_of(r)
    blocked = any(x == '0.0.0.0' for x in ips)
    a = agg[qh]
    a['n'] += 1
    if blocked:
        a['blocked'] += 1
    if ips and not a['ips']:
        a['ips'] = ips[:3]
    a['clients'].add(r.get('IP') or '')
    a['last'] = r.get('T') or a['last']

print('日志总条数:', len(rows))
print('腾讯相关域名数:', len(agg))
print()

unb = [(qh, a) for qh, a in agg.items() if a['blocked'] == 0]
print('=== 未拦截的腾讯相关域名（按查询次数，前40）===')
for qh, a in sorted(unb, key=lambda x: -x[1]['n'])[:40]:
    print(f"{a['n']:5d}  {qh:45s} -> {a['ips']}  clients={sorted(a['clients'])[:3]}")
print('未拦截域名合计:', len(unb))
print()

print('=== 已拦截的（前20，确认拦截仍生效）===')
for qh, a in sorted(agg.items(), key=lambda x: -x[1]['n'])[:20]:
    if a['blocked'] > 0:
        print(f"{a['n']:5d}  {qh:45s} blocked={a['blocked']}/{a['n']}")
PY
