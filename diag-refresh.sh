#!/bin/bash
# 诊断 aidc 仍放行的原因，并成功执行 AGH filter 重载
set -u
AGH="http://127.0.0.1:3000"
AUTH="admin:$(cat /etc/luckdns/agh_pass 2>/dev/null)"

echo "=== 1. filter 缓存里 aidc 的实际行 ==="
for f in /opt/adguardhome/work/data/filters/*.txt; do
  [ -f "$f" ] || continue
  echo "-- $(basename $f)"
  grep -n "aidc.apple.com" "$f" | head -5
done

echo ""
echo "=== 2. user_rules / whitelist ==="
curl -s -m 10 -u "$AUTH" "$AGH/control/filtering/status" | python3 -c "
import sys, json
d = json.load(sys.stdin)
print('user_rules:', d.get('user_rules'))
print('whitelist_filters:', d.get('whitelist_filters'))
for f in (d.get('filters') or []):
    print(' filter', f.get('id'), repr(f.get('name')), 'rules=', f.get('rules_count'))
" 2>&1

echo ""
echo "=== 3. check_host（刷新前）==="
echo -n "aidc: "
curl -s -m 15 -u "$AUTH" "$AGH/control/filtering/check_host?name=aidc.apple.com" 2>&1 | head -c 400
echo ""

echo ""
echo "=== 4. 强制重载 filter（放宽超时到300秒）==="
CODE=$(curl -s -m 300 -o /tmp/refresh.out -w "%{http_code}" -X POST -u "$AUTH" "$AGH/control/filtering/refresh")
echo "HTTP $CODE"
echo -n "响应: "; head -c 300 /tmp/refresh.out; echo ""

echo ""
echo "=== 5. check_host（刷新后）==="
echo -n "aidc: "
curl -s -m 15 -u "$AUTH" "$AGH/control/filtering/check_host?name=aidc.apple.com" 2>&1 | head -c 400
echo ""
echo -n "iadsdk: "
curl -s -m 15 -u "$AUTH" "$AGH/control/filtering/check_host?name=iadsdk.apple.com" 2>&1 | head -c 300
echo ""

echo ""
echo "=== 6. filter 状态 ==="
curl -s -m 10 -u "$AUTH" "$AGH/control/filtering/status" | python3 -c "
import sys, json
d = json.load(sys.stdin)
for f in (d.get('filters') or []):
    print(' ', f.get('id'), 'rules=', f.get('rules_count'), 'updated=', f.get('last_updated'))
" 2>&1

echo ""
echo "=== 7. DNS 实测 ==="
python3 - <<'PY'
import socket, struct, random
def q(domain):
    tid = random.randint(0, 65535)
    h = struct.pack('>HHHHHH', tid, 0x0100, 1, 0, 0, 0)
    qn = b''
    for p in domain.split('.'):
        qn += bytes([len(p)]) + p.encode()
    qn += b'\x00'
    pkt = h + qn + struct.pack('>HH', 1, 1)
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.settimeout(8)
    s.sendto(pkt, ('127.0.0.1', 53))
    r, _ = s.recvfrom(2048); s.close()
    an = struct.unpack('>H', r[6:8])[0]; i = 12
    while r[i] != 0: i += r[i] + 1
    i += 5; out = []
    for _ in range(an):
        if i >= len(r): break
        if r[i] & 0xC0 == 0xC0: i += 2
        else:
            while r[i] != 0: i += r[i] + 1
            i += 1
        if i + 10 > len(r): break
        rt, rc, ttl, rl = struct.unpack('>HHIH', r[i:i+10]); i += 10
        rd = r[i:i+rl]; i += rl
        if rt == 1 and rl == 4: out.append(('.'.join(map(str, rd)), ttl))
        elif rt == 5: out.append(('CNAME', ttl))
    return out
for d in ['aidc.apple.com', 'iadsdk.apple.com', 'api-adservices.apple.com']:
    try:
        print(d, '->', q(d))
    except Exception as e:
        print(d, '-> err', e)
PY
