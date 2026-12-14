#!/bin/bash
# 诊断 AGH 为何未加载新规则，并用多种方式强制重载
set -u
AGH="http://127.0.0.1:3000"
AUTH="admin:$(cat /etc/luckdns/agh_pass 2>/dev/null)"
FDIR=/opt/adguardhome/work/data/filters

echo "=== 1. filter 文件里 biliapi 行 ==="
for f in $FDIR/*.txt; do
  [ -f "$f" ] || continue
  echo "-- $(basename $f)  mtime=$(stat -c %y "$f" 2>/dev/null | cut -d. -f1)  size=$(stat -c %s "$f" 2>/dev/null)"
  echo -n "   biliapi 行数: "
  grep -c "biliapi" "$f" 2>/dev/null || echo 0
  grep -n "||biliapi.net^" "$f" 2>/dev/null | head -2
done

echo ""
echo "=== 2. 规则站文件 ==="
ls -la /opt/luckdns-site/rules-lite.txt
echo -n "||biliapi.net^ 行数: "
grep -c "||biliapi\.net\^" /opt/luckdns-site/rules-lite.txt 2>/dev/null || echo 0

echo ""
echo "=== 3. AGH 服务状态 ==="
systemctl is-active AdGuardHome 2>/dev/null || systemctl is-active adguardhome 2>/dev/null || echo "(未找到 systemd 服务)"
ps -o pid,etime,cmd -C AdGuardHome 2>/dev/null | head -3

echo ""
echo "=== 4. refresh 方式A：whitelist=false ==="
curl -s -m 120 -u "$AUTH" -X POST "$AGH/control/filtering/refresh" -H "Content-Type: application/json" -d '{"whitelist":false}' -w "\nHTTP %{http_code}\n" -o /tmp/rA.txt 2>&1; head -2 /tmp/rA.txt 2>/dev/null

echo ""
echo "=== 5. refresh 方式B：force ==="
curl -s -m 180 -u "$AUTH" -X POST "$AGH/control/filtering/refresh" -H "Content-Type: application/json" -d '{"force":true}' -w "\nHTTP %{http_code}\n" -o /tmp/rB.txt 2>&1; head -2 /tmp/rB.txt 2>/dev/null

echo ""
echo "=== 6. 刷新后 check_host ==="
curl -s -m 15 -u "$AUTH" "$AGH/control/filtering/check_host?name=grpc.biliapi.net" 2>&1 | head -c 300
echo ""

echo ""
echo "=== 7. 刷新后 filter 文件 ==="
for f in $FDIR/*.txt; do
  [ -f "$f" ] || continue
  echo -n "$(basename $f): biliapi="
  grep -c "biliapi" "$f" 2>/dev/null || echo 0
done

echo ""
echo "=== 8. DNS 实测 ==="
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
for d in ['grpc.biliapi.net', 'app.biliapi.net']:
    try:
        print(f'{d:28s} -> {q(d)}')
    except Exception as e:
        print(f'{d:28s} -> err {e}')
PY
