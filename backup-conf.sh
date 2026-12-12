#!/bin/bash
# 每日备份关键配置（不含 166MB 规则文件），保留最近 7 份。
# 2026-12-12 收进仓库（原只在服务器，无版本管理）。
set -u
B=/opt/luckdns-backup/auto
mkdir -p "$B"
TS=$(date +%Y%m%d-%H%M)
OUT="$B/luckdns-conf-$TS.tar.gz"

# 配置文件 + 服务器侧脚本 + 凭据（tar 内保留原路径，恢复时可直接解开）
tar czf "$OUT" \
  /opt/adguardhome/conf/AdGuardHome.yaml \
  /opt/luckdns-site/server.py \
  /opt/luckdns-site/index.html \
  /opt/luckdns-site/check.html \
  /opt/luckdns-site/pull-release.sh \
  /opt/luckdns-site/push-receive.sh \
  /opt/luckdns-site/luckdns-sync.sh \
  /opt/luckdns-site/verify-blocking.sh \
  /opt/luckdns-site/health-check.sh \
  /etc/luckdns/agh_pass 2>/dev/null

if [ -f "$OUT" ]; then
  chmod 600 "$OUT"
  echo "[$(date '+%F %T')] backup $(basename "$OUT")" >> /var/log/luckdns-backup.log
else
  echo "[$(date '+%F %T')] backup FAILED" >> /var/log/luckdns-backup.log
fi

# 只保留最近 7 份
ls -t "$B"/luckdns-conf-*.tar.gz 2>/dev/null | tail -n +8 | xargs -r rm -f
tail -n 200 /var/log/luckdns-backup.log > /var/log/luckdns-backup.log.tmp 2>/dev/null \
  && mv /var/log/luckdns-backup.log.tmp /var/log/luckdns-backup.log
