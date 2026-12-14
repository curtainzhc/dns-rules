#!/bin/bash
# 刷新 AGH filter 使 biliapi 放行生效，并验证
set -u
AGH="http://127.0.0.1:3000"
AUTH="admin:$(cat /etc/luckdns/agh_pass 2>/dev/null)"

echo "=== 1. 刷新前状态 ==="
curl -s -m 10 -u "$AUTH" "$AGH/control/filtering/status" | python3 -c "
import sys, json
d = json.load(sys.stdin)
for f in (d.get('filters') or []):
    print(' ', f.get('id'), 'rules=', f.get('rules_count'), 'updated=', f.get('last_updated'))
" 2>&1

echo ""
echo "=== 2. 刷新前 check_host ==="
echo -n "grpc.biliapi.net: "
curl -s -m 15 -u "$AUTH" "$AGH/control/filtering/check_host?name=grpc.biliapi.net" 2>&1 | head -c 300
echo ""

echo ""
echo "=== 3. 执行 refresh（带 JSON body）==="
CODE=$(curl -s -m 300 -o /tmp/rf.out -w "%{http_code}" -X POST -u "$AUTH" -H "Content-Type: application/json" -d '{"whitelist":false}' "$AGH/control/filtering/refresh")
echo "HTTP $CODE"
head -c 200 /tmp/rf.out; echo ""

echo ""
echo "=== 4. 刷新后 check_host ==="
echo -n "grpc.biliapi.net: "
curl -s -m 15 -u "$AUTH" "$AGH/control/filtering/check_host?name=grpc.biliapi.net" 2>&1 | head -c 300
echo ""
echo -n "app.biliapi.net: "
curl -s -m 15 -u "$AUTH" "$AGH/control/filtering/check_host?name=app.biliapi.net" 2>&1 | head -c 300
echo ""

echo ""
echo "=== 5. filter 状态 ==="
curl -s -m 10 -u "$AUTH" "$AGH/control/filtering/status" | python3 -c "
import sys, json
d = json.load(sys.stdin)
for f in (d.get('filters') or []):
    print(' ', f.get('id'), 'rules=', f.get('rules_count'), 'updated=', f.get('last_updated'))
" 2>&1

echo ""
echo "=== 6. DNS 实测 ==="
python3 <<'PY'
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
for d in ['grpc.biliapi.net', 'app.biliapi.net', 'hw-v2-web-player-tracker.biliapi.net']:
    try:
        print(f'{d:38s} -> {q(d)}')
    except Exception as e:
        print(f'{d:38s} -> err {e}')
PY
