#!/bin/bash
# 接收 GitHub Actions 推送的 750万规则并安全替换（零中断热刷新版）
# 原理：AdGuard 订阅源指向本地 http://127.0.0.1:8080/rules-lite.txt，
#       只替换订阅源文件 + 调用 /control/filtering/refresh 强制热刷新，
#       AdGuard 自动拉取并原子替换内存规则，全程不重启，DNS 零中断。
# 用法: push-receive.sh <上传的临时文件路径>
set -u
LOG=/var/log/rules-push.log
CACHE=/opt/adguardhome/work/data/filters/1795611427.txt
SITE=/opt/luckdns-site/rules-lite.txt
GOLD=/opt/adguardhome/work/data/filters/gold-750w.txt
LAST=/opt/luckdns-site/last_sync_ts
AGH="http://127.0.0.1:3000"
# AGH 后台凭据：从环境变量/本机密钥文件读取，公开仓库不存明文密码。
# 环境变量 AGH_PASS 或 /opt/luckdns-site/.agh_pass（权限 600）。
AGH_PASS="${AGH_PASS:-$(cat /opt/luckdns-site/.agh_pass 2>/dev/null)}"
AUTH="admin:${AGH_PASS:-}"
UP="$1"
log(){ echo "[$(date '+%F %T')] $*" | tee -a "$LOG"; }

rules_count(){
  curl -s -u "$AUTH" "$AGH/control/filtering/status" 2>/dev/null \
    | python3 -c "import sys,json
try:
 d=json.load(sys.stdin); f=d.get('filters') or []; print(f[0]['rules_count'] if f else 0)
except Exception: print(0)" 2>/dev/null || echo 0
}

log "=== 收到推送，开始校验 ==="
if [ -z "$UP" ] || [ ! -f "$UP" ]; then log "文件不存在"; exit 1; fi

# 1) 严格校验：正好750万条 + 体积>=150MB
LINES=$(grep -vcE '^\s*$|^!' "$UP" 2>/dev/null || echo 0)
SIZE=$(stat -c%s "$UP" 2>/dev/null || echo 0)
log "校验: 规则行=$LINES 字节=$SIZE"
if [ "$LINES" -lt 7490000 ] || [ "$LINES" -gt 7510000 ] || [ "$SIZE" -lt 150000000 ]; then
  log "校验失败(应约750万行/>=150MB)，拒绝替换，保留现有规则"; rm -f "$UP"; exit 1
fi

# 2) 备份当前订阅源(站点文件)作为回滚点；若其本身不是750万则用黄金备份
CUR=$(grep -vcE '^\s*$|^!' "$SITE" 2>/dev/null || echo 0)
if [ "$CUR" -ge 7490000 ]; then cp "$SITE" "$SITE.pre-push"; ROLLBACK="$SITE.pre-push"
else ROLLBACK="$GOLD"; fi

# 3) 只替换订阅源文件（不碰 AdGuard 缓存，交给 refresh 原子替换）
cp "$UP" "$SITE"
log "已替换订阅源文件，触发热刷新（不重启，DNS 零中断）"

# 4) 强制热刷新：AdGuard 从本地订阅源重新拉取并原子替换内存规则
curl -s -u "$AUTH" -X POST "$AGH/control/filtering/refresh" \
  -H "Content-Type: application/json" -d '{"force":true}' --max-time 180 >/dev/null 2>&1 \
  || log "refresh 请求超时，继续轮询验证"

# 5) 轮询验证规则数（refresh 从本地拉取约30秒，给足180秒）
CNT=0; OK=0
for i in $(seq 1 60); do
  sleep 3
  CNT=$(rules_count)
  ALIVE=$(systemctl is-active adguardhome)
  if [ "$CNT" -ge 7400000 ] && [ "$ALIVE" = "active" ]; then OK=1; break; fi
done

if [ "$OK" = "1" ]; then
  cp "$UP" "$GOLD"
  TS=$(python3 -c "import json;print(json.load(open('/tmp/push_meta.json'))['updated_ts'])" 2>/dev/null || echo "")
  [ -n "$TS" ] && echo "$TS" > "$LAST"
  rm -f "$UP"
  log "=== 推送成功，热刷新已生效 (ts=$TS, rules=$CNT, 服务全程未重启) ==="
else
  # 回滚：恢复订阅源 + 再次热刷新回旧规则
  cp "$ROLLBACK" "$SITE"
  curl -s -u "$AUTH" -X POST "$AGH/control/filtering/refresh" \
    -H "Content-Type: application/json" -d '{"force":true}' --max-time 180 >/dev/null 2>&1
  log "=== 验证失败，已回滚订阅源并热刷新恢复 (最后规则数=$CNT) ==="
  rm -f "$UP"
  exit 1
fi
