#!/bin/bash
# 刷新 AGH filter 使爱奇艺广告域生效
set -u
AGH="http://127.0.0.1:3000"
AUTH="admin:$(cat /etc/luckdns/agh_pass 2>/dev/null)"

echo "=== 1. 刷新前 check_host ==="
for d in cupid.iqiyi.com t7z.cupid.iqiyi.com c.uaa.iqiyi.com; do
  echo -n "$d: "
  curl -s -m 15 -u "$AUTH" "$AGH/control/filtering/check_host?name=$d" 2>&1 | head -c 200
  echo ""
done

echo ""
echo "=== 2. 执行 refresh（最多重试3次）==="
for i in 1 2 3; do
  echo "-- 第 $i 次 --"
  CODE=$(curl -s -m 150 -o /tmp/rf.out -w "%{http_code}" -X POST -u "$AUTH" -H "Content-Type: application/json" -d '{"whitelist":false}' "$AGH/control/filtering/refresh")
  echo "HTTP $CODE | $(head -c 100 /tmp/rf.out 2>/dev/null)"
  if [ "$CODE" = "200" ]; then break; fi
  sleep 5
done

echo ""
echo "=== 3. 刷新后 check_host ==="
for d in cupid.iqiyi.com t7z.cupid.iqiyi.com c.uaa.iqiyi.com ads.game.iqiyi.com cache.video.iqiyi.com; do
  echo -n "$d: "
  curl -s -m 15 -u "$AUTH" "$AGH/control/filtering/check_host?name=$d" 2>&1 | head -c 200
  echo ""
done

echo ""
echo "=== 4. filter 状态 ==="
curl -s -m 10 -u "$AUTH" "$AGH/control/filtering/status" | python3 -c "
import sys, json
d = json.load(sys.stdin)
for f in (d.get('filters') or []):
    print(' ', f.get('id'), 'rules=', f.get('rules_count'), 'updated=', f.get('last_updated'))
" 2>&1

echo ""
echo "=== 5. DNS 实测 ==="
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
        if rt == 1 and rl == 4: out.append('.'.join(map(str, rd)))
        elif rt == 5: out.append('CNAME')
    return out
for d in ['cupid.iqiyi.com', 't7z.cupid.iqiyi.com', 'c.uaa.iqiyi.com', 'ads.game.iqiyi.com', 'cache.video.iqiyi.com']:
    try:
        r = q(d)
        print(f'{d:28s} -> {r[:4]}{" ..." if len(r) > 4 else ""}')
    except Exception as e:
        print(f'{d:28s} -> err {e}')
PY
