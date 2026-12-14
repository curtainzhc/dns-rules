#!/bin/bash
# 诊断并强制刷新 AGH 过滤规则（撤销 Apple 放行后需让 filter 缓存同步）
set -u
AGH="http://127.0.0.1:3000"
AUTH="admin:$(cat /etc/luckdns/agh_pass 2>/dev/null)"

echo "=== 1. 当前 filter 状态 ==="
curl -s -m 10 -u "$AUTH" "$AGH/control/filtering/status" | python3 -c "
import sys, json
d = json.load(sys.stdin)
print('filtering_enabled:', d.get('enabled'))
print('interval:', d.get('interval'))
for f in (d.get('filters') or []):
    print(f\"  id={f.get('id')} name={f.get('name')!r} rules={f.get('rules_count')} updated={f.get('last_updated')}\")
    print(f\"    url={f.get('url')}\")
    print(f\"    enabled={f.get('enabled')}\")
" 2>&1

echo ""
echo "=== 2. 规则站文件 ==="
ls -la /opt/luckdns-site/rules-lite.txt
echo -n "aidc 行数: "
grep -c "aidc.apple.com" /opt/luckdns-site/rules-lite.txt

echo ""
echo "=== 3. AGH filter 缓存文件 ==="
for f in /opt/adguardhome/work/data/filters/*.txt; do
  [ -f "$f" ] || continue
  echo "-- $f"
  ls -la "$f" | awk '{print "   size="$5" mtime="$6" "$7" "$8}'
  echo -n "   aidc 行数: "
  grep -c "aidc.apple.com" "$f" 2>/dev/null || echo 0
done

echo ""
echo "=== 4. 强制刷新 filter ==="
curl -s -m 60 -X POST -u "$AUTH" "$AGH/control/filtering/refresh" -w "\nHTTP %{http_code}\n" 2>&1 | tail -3

echo ""
echo "=== 5. 刷新后状态 ==="
sleep 5
curl -s -m 10 -u "$AUTH" "$AGH/control/filtering/status" | python3 -c "
import sys, json
d = json.load(sys.stdin)
for f in (d.get('filters') or []):
    print(f\"  id={f.get('id')} rules={f.get('rules_count')} updated={f.get('last_updated')}\")
" 2>&1

echo ""
echo "=== 6. 刷新后 filter 缓存里 aidc ==="
for f in /opt/adguardhome/work/data/filters/*.txt; do
  [ -f "$f" ] || continue
  echo -n "$(basename $f): aidc="
  grep -c "aidc.apple.com" "$f" 2>/dev/null || echo 0
done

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
