#!/bin/bash
# 每小时自检：服务/端口/站点/证书/磁盘/同步时效/内存。异常写 syslog，正常写滚动日志。
# 2026-12-12 收进仓库（原只在服务器，无版本管理）。
# 修正：原用 `pgrep -x agh` 判断进程，实际进程名是 AdGuardHome，会永久误报 agh-down；
#       改用 systemctl is-active，与 push-receive.sh 的判定保持一致。
set -u
LOG=/var/log/luckdns-health.log
F=""

# 1) 服务与端口
systemctl is-active --quiet adguardhome 2>/dev/null || F="$F agh-down"
ss -tln 2>/dev/null | grep -q ':53 ' || F="$F dns-53"
ss -tln 2>/dev/null | grep -q ':443 ' || F="$F doh-443"
curl -s -o /dev/null -m 5 http://127.0.0.1:8080/ 2>/dev/null || F="$F site-8080"

# 2) 证书剩余天数（低于 14 天告警）
CD=""
END=$(openssl x509 -in /opt/adguardhome/conf/tls/cert.pem -noout -enddate 2>/dev/null | cut -d= -f2)
if [ -n "$END" ]; then
  E=$(date -d "$END" +%s 2>/dev/null || echo 0)
  N=$(date +%s)
  if [ "$E" -gt 0 ]; then
    CD=$(( (E-N)/86400 ))
    [ "$CD" -lt 14 ] && F="$F cert-days-$CD"
  else
    F="$F cert-unparsable"
  fi
fi

# 3) 磁盘使用率（超过 85% 告警）
U=$(df / 2>/dev/null | awk 'NR==2{gsub("%","",$5);print $5}')
U=${U:-0}
[ "$U" -gt 85 ] && F="$F disk-$U%"

# 4) 同步时效（超过 24 小时没更新告警）
LAST=$(cat /opt/luckdns-site/last_sync_ts 2>/dev/null || echo 0)
case "$LAST" in ''|*[!0-9]*) LAST=0;; esac
AGE=$(( $(date +%s) - LAST ))
[ "$AGE" -gt 86400 ] && F="$F sync-stale-${AGE}s"

# 5) 可用内存（低于 40MB 告警）
AV=$(free -m 2>/dev/null | awk '/^Mem:/{print $7}')
AV=${AV:-0}
[ "$AV" -lt 40 ] && F="$F mem-low-${AV}M"

TS=$(date '+%F %T')
if [ -z "$F" ]; then
  echo "[$TS] OK disk=${U}% cert=${CD:-?}d mem_avail=${AV}M sync_age=$((AGE/60))m" >> "$LOG"
else
  echo "[$TS] FAIL$F" >> "$LOG"
  logger -t luckdns-health "FAIL$F"
fi

# 日志滚动：只保留最近 1000 行
tail -n 1000 "$LOG" > "$LOG.tmp" 2>/dev/null && mv "$LOG.tmp" "$LOG"
