#!/bin/bash
# 接收 GitHub Actions 推送的 750万规则并安全替换（零中断热刷新版）
# 原理：AdGuard 订阅源指向本地 http://127.0.0.1:8080/rules-lite.txt，
#       只替换订阅源文件 + 调用 /control/filtering/refresh 强制热刷新，
#       AdGuard 自动拉取并原子替换内存规则，全程不重启，DNS 零中断。
# 用法: push-receive.sh <上传的临时文件路径>
set -u
LOG=/var/log/rules-push.log
SITE=/opt/luckdns-site/rules-lite.txt
GOLD=/opt/adguardhome/work/data/filters/gold-750w.txt
LAST=/opt/luckdns-site/last_sync_ts
AGH="http://127.0.0.1:3000"
# AGH 后台凭据：从环境变量/本机密钥文件读取，公开仓库不存明文密码。
# 环境变量 AGH_PASS 或 /etc/luckdns/agh_pass（权限 600）。
AGH_PASS="${AGH_PASS:-$(cat /etc/luckdns/agh_pass 2>/dev/null)}"
AUTH="admin:${AGH_PASS:-}"
UP="$1"
log(){ echo "[$(date '+%F %T')] $*" | tee -a "$LOG"; }

# 统计有效规则行（非空、非注释）。
# 注意：绝不能写成 `grep ... || echo 0`——grep -c 无匹配时输出 "0" 且返回 1，
# 会拼成 "0\n0"，[ ] 报 integer expression，条件判假从而跳过校验。
count_non_comment(){ grep -vcE '^\s*$|^!' "$1" 2>/dev/null; }

rules_count(){
  curl -s -u "$AUTH" "$AGH/control/filtering/status" 2>/dev/null \
    | python3 -c "import sys,json
try:
    d=json.load(sys.stdin); fs=d.get('filters') or []
    for f in fs:
        if (f.get('url') or '').rstrip('/').endswith('rules-lite.txt'):
            print(f.get('rules_count') or 0); break
    else:
        print(fs[0].get('rules_count',0) if fs else 0)
except Exception: print(0)" 2>/dev/null
}

# 原子替换：先写同目录临时文件再 mv，避免订阅端在 cp 中途拉到半截文件
atomic_replace(){
  cp -f "$1" "$2.tmp" && mv -f "$2.tmp" "$2"
}

log "=== 收到推送，开始校验 ==="
if [ -z "$UP" ] || [ ! -f "$UP" ]; then log "文件不存在"; exit 1; fi

# 0) 凭据与 AGH 可达性预检。
# 凭据为空/错误时，旧脚本会先替换文件、再因验证失败“回滚”，
# 实际订阅源已被换掉，状态与日志不一致。这里提前拦住。
if [ -z "$AGH_PASS" ]; then
  log "AGH_PASS 未配置（/etc/luckdns/agh_pass 缺失），无法热刷新，拒绝替换"
  rm -f "$UP"; exit 1
fi
CODE=$(curl -s -o /dev/null -w '%{http_code}' -u "$AUTH" --max-time 10 "$AGH/control/status" 2>/dev/null)
[ -n "$CODE" ] || CODE=000
if [ "$CODE" != "200" ]; then
  log "AGH 控制面预检失败 HTTP=$CODE（凭据错误或服务未启动），拒绝替换"
  rm -f "$UP"; exit 1
fi

# 1) 严格校验：正好750万条 + 体积>=150MB
LINES=$(count_non_comment "$UP"); LINES=${LINES:-0}
SIZE=$(stat -c%s "$UP" 2>/dev/null || echo 0)
log "校验: 规则行=$LINES 字节=$SIZE"
if [ "$LINES" -lt 7490000 ] || [ "$LINES" -gt 7510000 ] || [ "$SIZE" -lt 150000000 ]; then
  log "校验失败(应约750万行/>=150MB)，拒绝替换，保留现有规则"; rm -f "$UP"; exit 1
fi

# 2) 备份当前订阅源(站点文件)作为回滚点；若其本身不是750万则用黄金备份
CUR=$(count_non_comment "$SITE"); CUR=${CUR:-0}
if [ "$CUR" -ge 7490000 ]; then
  cp -f "$SITE" "$SITE.pre-push" && ROLLBACK="$SITE.pre-push" || ROLLBACK="$GOLD"
else
  ROLLBACK="$GOLD"
fi

# 3) 只替换订阅源文件（不碰 AdGuard 缓存，交给 refresh 原子替换）
if ! atomic_replace "$UP" "$SITE"; then
  log "替换订阅源失败（磁盘满/权限？），保留现有规则"
  rm -f "$UP" "$SITE.tmp"; exit 1
fi
log "已替换订阅源文件，触发热刷新（不重启，DNS 零中断）"

# 4) 强制热刷新：AdGuard 从本地订阅源重新拉取并原子替换内存规则
curl -s -u "$AUTH" -X POST "$AGH/control/filtering/refresh" \
  -H "Content-Type: application/json" -d '{"force":true}' --max-time 180 >/dev/null 2>&1 \
  || log "refresh 请求超时，继续轮询验证"

# 5) 轮询验证规则数（refresh 从本地拉取约30秒，给足180秒）
CNT=0; OK=0; ALIVE=""
for i in $(seq 1 60); do
  sleep 3
  CNT=$(rules_count); CNT=${CNT:-0}
  ALIVE=$(systemctl is-active adguardhome 2>/dev/null)
  if [ "$CNT" -ge 7400000 ] && [ "$ALIVE" = "active" ]; then OK=1; break; fi
done

if [ "$OK" = "1" ]; then
  atomic_replace "$UP" "$GOLD" || log "黄金备份更新失败（不影响本次生效）"
  TS=$(python3 -c "import json;print(json.load(open('/tmp/push_meta.json'))['updated_ts'])" 2>/dev/null || echo "")
  [ -n "$TS" ] && echo "$TS" > "$LAST"
  rm -f "$UP"
  log "=== 推送成功，热刷新已生效 (ts=$TS, rules=$CNT, 服务全程未重启) ==="
else
  # 回滚：恢复订阅源 + 再次热刷新回旧规则
  if [ -f "$ROLLBACK" ]; then
    atomic_replace "$ROLLBACK" "$SITE" || log "回滚替换失败，需人工介入"
  else
    log "回滚文件不存在，保留当前订阅源，需人工介入"
  fi
  curl -s -u "$AUTH" -X POST "$AGH/control/filtering/refresh" \
    -H "Content-Type: application/json" -d '{"force":true}' --max-time 180 >/dev/null 2>&1
  log "=== 验证失败，已回滚订阅源并热刷新恢复 (最后规则数=$CNT) ==="
  rm -f "$UP"
  exit 1
fi
