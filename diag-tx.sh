#!/bin/bash
# 临时只读诊断：查看 querylog 原始结构与腾讯相关查询。不修改任何配置。
set -u
AGH="http://127.0.0.1:3000"
AGH_PASS="${AGH_PASS:-$(cat /etc/luckdns/agh_pass 2>/dev/null)}"

curl -s -m 40 -u "admin:${AGH_PASS}" "$AGH/control/querylog?limit=5000&response_status=all" > /tmp/ql.json
ls -la /tmp/ql.json
echo ""
echo "=== 原始结构（前600字符） ==="
head -c 600 /tmp/ql.json
echo ""
echo ""
python3 <<'PY'
import json
from collections import defaultdict

d = json.load(open('/tmp/ql.json'))
rows = d.get('data') or []
print('记录数:', len(rows))
if rows:
    print('单条字段:', list(rows[0].keys()))
    print('首条内容:', json.dumps(rows[0], ensure_ascii=False)[:800])
    print('末条内容:', json.dumps(rows[-1], ensure_ascii=False)[:500])
print()

def qh_of(r):
    for k in ('QH', 'Question', 'question', 'Domain', 'domain', 'Name'):
        v = r.get(k)
        if v:
            return str(v).lower()
    q = r.get('Question')
    if isinstance(q, dict):
        return (q.get('Name') or '').lower()
    return ''

def client_of(r):
    for k in ('IP', 'Client', 'client', 'ClientIP'):
        v = r.get(k)
        if v:
            return str(v)
    return ''

domains = defaultdict(lambda: {'n': 0, 'blocked': 0})
clients = defaultdict(int)
for r in rows:
    qh = qh_of(r)
    c = client_of(r) or '(unknown)'
    clients[c] += 1
    if qh:
        a = domains[qh]
        a['n'] += 1
        ans = r.get('Answer') or []
        if any((x.get('IP') or x.get('Value')) == '0.0.0.0' for x in ans):
            a['blocked'] += 1

print('=== 客户端（前15）===')
for c, n in sorted(clients.items(), key=lambda x: -x[1])[:15]:
    print(f'{n:6d}  {c}')
print()
print('=== 腾讯/广点通相关域名 ===')
hit = [(qh, a) for qh, a in domains.items() if any(k in qh for k in ('qq.com','gtimg','gdt','tencent','qpic'))]
for qh, a in sorted(hit, key=lambda x: -x[1]['n'])[:30]:
    tag = 'BLOCK' if a['blocked'] else 'ALLOW'
    print(f"{a['n']:5d} {tag:5s} {qh}")
print('命中数:', len(hit))
print()
print('=== 全部域名前25 ===')
for qh, a in sorted(domains.items(), key=lambda x: -x[1]['n'])[:25]:
    tag = 'BLOCK' if a['blocked'] else 'ALLOW'
    print(f"{a['n']:5d} {tag:5s} {qh}")
PY
