#!/bin/bash
# 临时只读诊断：腾讯视频开屏广告相关域名的真实拦截状态。不修改任何配置。
set -u
AGH="http://127.0.0.1:3000"
AGH_PASS="${AGH_PASS:-$(cat /etc/luckdns/agh_pass 2>/dev/null)}"

curl -s -m 40 -u "admin:${AGH_PASS}" "$AGH/control/querylog?limit=20000&response_status=all" > /tmp/ql.json
ls -la /tmp/ql.json
echo ""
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
    rs = r.get('rules') or []
    for x in rs:
        t = (x.get('text') or '') if isinstance(x, dict) else str(x)
        if t:
            return True
    reason = (r.get('reason') or '')
    return reason in ('FilteredBlackList', 'FilteredBlockedService', 'FilteredSafeBrowsing', 'FilteredParental')

times = [r.get('time') or '' for r in rows if r.get('time')]
print('时间范围:', min(times)[:19] if times else '-', '~', max(times)[:19] if times else '-', '| 记录数:', len(rows))
print()

agg = defaultdict(lambda: {'n': 0, 'blk': 0, 'ip': '', 'clients': set(), 'reason': '', 'last': ''})
for r in rows:
    name = qh(r)
    if not name:
        continue
    a = agg[name]
    a['n'] += 1
    if blocked(r):
        a['blk'] += 1
    if not a['ip'] and vals(r):
        a['ip'] = vals(r)[0]
    a['clients'].add(client(r))
    a['reason'] = r.get('reason') or a['reason']
    a['last'] = r.get('time') or a['last']

# 广告相关关键词（腾讯系 + 常见广告网络）
adkw = ('gdt', 'e.qq.com', 'mdt.qq.com', 'tanx', 'pangolin', 'gromore', 'bytedance',
        'adservice', 'adnet', 'ads.', 'ad.', 'splash', 'pgdt', 'gtimg.cn/ad')
print('=== 广告类域名（腾讯广点通/穿山甲/Tanx 等） ===')
print(f"{'域名':<42s} {'次数':>5s} {'拦截':>5s} {'占比':>6s}  首次IP / reason")
hit = []
for name, a in agg.items():
    if any(k in name for k in adkw):
        hit.append((name, a))
for name, a in sorted(hit, key=lambda x: -x[1]['n'])[:40]:
    pct = f"{a['blk']*100//max(a['n'],1)}%"
    print(f"{name:<42s} {a['n']:5d} {a['blk']:5d} {pct:>6s}  {a['ip']} / {a['reason']}")
print('广告类域名合计:', len(hit))
print()

print('=== 腾讯系全部域名（含视频/播放，按次数前35） ===')
tq = [(n, a) for n, a in agg.items() if ('qq.com' in n or 'gtimg' in n or 'qpic' in n or 'tencent' in n)]
for name, a in sorted(tq, key=lambda x: -x[1]['n'])[:35]:
    pct = f"{a['blk']*100//max(a['n'],1)}%"
    print(f"{name:<42s} {a['n']:5d} {a['blk']:5d} {pct:>6s}  {a['ip']} / {a['reason']}")
print('腾讯系域名合计:', len(tq))
print()

print('=== 完全未被拦截的广告类域名（重点） ===')
for name, a in sorted(hit, key=lambda x: -x[1]['n']):
    if a['blk'] == 0:
        print(f"{name:<42s} {a['n']:5d}  IP={a['ip']}  clients={sorted(a['clients'])[:3]}")
PY
