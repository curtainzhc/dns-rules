#!/bin/bash
# 临时只读诊断：查看服务器上的 DNS 描述文件配置与有效期
set -u

echo "=== 1. 查找 mobileconfig ==="
find /opt /var/www /srv /etc -maxdepth 5 -iname "*.mobileconfig" 2>/dev/null | head -20

echo ""
echo "=== 2. 逐个查看关键字段 ==="
for f in $(find /opt /var/www /srv /etc -maxdepth 5 -iname "*.mobileconfig" 2>/dev/null); do
  echo "--- $f ---"
  ls -la "$f" 2>/dev/null
  python3 - "$f" <<'PY'
import sys, plistlib
p = sys.argv[1]
try:
    with open(p, 'rb') as fh:
        d = plistlib.load(fh)
    def walk(obj, depth=0):
        if isinstance(obj, dict):
            for k, v in obj.items():
                if k in ('PayloadDisplayName','PayloadIdentifier','PayloadUUID','PayloadType',
                         'PayloadExpirationDate','PayloadRemovalDisallowed','PayloadOrganization',
                         'PayloadDescription','PayloadVersion'):
                    print('   ', '  '*depth + f'{k}: {v}')
                elif isinstance(v, (dict, list)):
                    walk(v, depth+1)
        elif isinstance(obj, list):
            for x in obj:
                if isinstance(x, (dict, list)):
                    walk(x, depth)
    walk(d)
except Exception as e:
    print('   plist 解析失败:', e)
PY
  echo "   -- 原始文本关键字段 --"
  grep -a -o -E "PayloadExpirationDate|PayloadRemovalDisallowed|RemovalDate" "$f" 2>/dev/null | sort | uniq -c
done

echo ""
echo "=== 3. 站点页面里描述文件链接 ==="
grep -rl "mobileconfig" /opt/luckdns-site/ 2>/dev/null | head -10
for h in $(grep -rl "mobileconfig" /opt/luckdns-site/ 2>/dev/null | head -5); do
  echo "--- $h ---"
  grep -a -o -E 'href="[^"]*mobileconfig[^"]*"' "$h" 2>/dev/null | head -5
done

echo ""
echo "=== 4. 描述文件签名证书（若有） ==="
for f in $(find /opt /var/www /srv -maxdepth 5 -iname "*.mobileconfig" -o -maxdepth 5 -iname "*.crt" -o -maxdepth 5 -iname "*.pem" 2>/dev/null | head -10); do
  echo "--- $f ---"
  openssl x509 -in "$f" -noout -subject -dates 2>/dev/null || echo "   (非PEM证书或需从mobileconfig提取签名)"
done
