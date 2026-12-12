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

# AdGuard 把订阅内容落盘到 work/data/filters/<filterId>.txt。
# 只比对 rules_count 会误判：旧规则同样是 750 万，refresh 一返回就“达标”，
# 而 AGH 真正拉取并替换内存规则还有 2-3 分钟延迟（2026-12-11 实测）。
FDIR=/opt/adguardhome/work/data/filters

# 输出 "<filterId>|<rules_count>|<fresh>"，fresh=1 表示 last_updated 晚于参数 1 的 Unix 时间
agh_filter_info(){
  curl -s -u "$AUTH" "$AGH/control/filtering/status" 2>/dev/null \
    | python3 -c "
import sys,json,datetime
start=float(sys.argv[1]) if len(sys.argv)>1 and sys.argv[1] else 0.0
try:
    d=json.load(sys.stdin); fs=d.get('filters') or []
    pick=None
    for f in fs:
        if (f.get('url') or '').rstrip('/').endswith('rules-lite.txt'):
            pick=f; break
    if pick is None and fs: pick=fs[0]
    if not pick:
        print('||0|0'); raise SystemExit
    fresh=0
    lu=pick.get('last_updated') or ''
    if lu:
        try:
            if datetime.datetime.fromisoformat(lu.replace('Z','+00:00')).timestamp() >= start: fresh=1
        except Exception: fresh=0
    fid=pick.get('id')
    print('%s|%s|%d' % ('' if fid is None else fid, pick.get('rules_count') or 0, fresh))
except Exception:
    print('||0|0')
" "${1:-0}" 2>/dev/null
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
# 内容指纹：md5 + 首行（含本轮唯一更新时间戳），用于确认 AGH 真的换成了这一版
UP_MD5=$(md5sum "$UP" 2>/dev/null | awk '{print $1}')
UP_HEAD=$(head -1 "$UP" 2>/dev/null)
# 条数兜底阈值：留 0.1% 余量，防 AGH 解析时去重导致略少于文件行数
THRESH=$((LINES * 999 / 1000))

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
START_TS=$(date +%s)
RCODE=$(curl -s -o /dev/null -w '%{http_code}' -u "$AUTH" -X POST "$AGH/control/filtering/refresh" \
  -H "Content-Type: application/json" -d '{"force":true}' --max-time 180 2>/dev/null)
[ -n "$RCODE" ] || RCODE=000
log "refresh 返回 HTTP=$RCODE，开始等待内容真正生效（最多 6 分钟）"

# 5) 内容级验证：确认 AGH 里加载的已经是“这一版”，而不是旧的 750 万。
#    判据按可靠性排序：
#      A 缓存文件首行与上传文件一致（首行含本轮唯一时间戳，便宜且最准）
#      B 缓存文件 md5 与上传文件一致（每 5 轮算一次，避免反复读 175MB）
#      C last_updated 已刷新、规则数达标、且缓存文件本轮被重写（兜底）
CNT=0; OK=0; HOW=""; ALIVE=""; ID=""; FRESH=0
for i in $(seq 1 120); do
  sleep 3
  ALIVE=$(systemctl is-active adguardhome 2>/dev/null)
  [ -n "$ALIVE" ] || ALIVE=unknown
  INFO=$(agh_filter_info "$START_TS")
  ID=${INFO%%|*}
  REST=${INFO#*|}
  CNT=${REST%%|*}; CNT=${CNT:-0}
  FRESH=${REST##*|}; FRESH=${FRESH:-0}
  # 结构变化导致解析不到条数时，退回只取条数的接口，避免误判为 0 而回滚
  if [ "$CNT" = "0" ]; then CNT=$(rules_count); CNT=${CNT:-0}; fi

  if [ "$ALIVE" = "active" ] && [ -n "$ID" ] && [ -f "$FDIR/$ID.txt" ]; then
    CH=$(head -1 "$FDIR/$ID.txt" 2>/dev/null)
    if [ -n "$UP_HEAD" ] && [ "$CH" = "$UP_HEAD" ]; then
      OK=1; HOW="缓存首行时间戳一致"; break
    fi
    if [ "$FRESH" = "1" ] && [ $((i % 5)) -eq 0 ]; then
      CM=$(md5sum "$FDIR/$ID.txt" 2>/dev/null | awk '{print $1}')
      if [ -n "$UP_MD5" ] && [ "$CM" = "$UP_MD5" ]; then
        OK=1; HOW="缓存md5一致"; break
      fi
    fi
  fi
  # C 只在能看到缓存文件被本轮重写时才成立，避免 last_updated 早于内存加载造成误判
  if [ "$ALIVE" = "active" ] && [ "$FRESH" = "1" ] && [ "$CNT" -ge "$THRESH" ] \
     && [ -n "$ID" ] && [ -f "$FDIR/$ID.txt" ]; then
    MT=$(stat -c %Y "$FDIR/$ID.txt" 2>/dev/null || echo 0)
    if [ "$MT" -ge "$START_TS" ]; then OK=1; HOW="缓存文件已重写+条数达标"; break; fi
  fi
done
ELAPSED=$(( $(date +%s) - START_TS ))

if [ "$OK" = "1" ]; then
  atomic_replace "$UP" "$GOLD" || log "黄金备份更新失败（不影响本次生效）"
  TS=$(python3 -c "import json;print(json.load(open('/tmp/push_meta.json'))['updated_ts'])" 2>/dev/null || echo "")
  [ -n "$TS" ] && echo "$TS" > "$LAST"
  rm -f "$UP"
  log "=== 推送成功，已确认内容生效 ($HOW, 耗时${ELAPSED}s, rules=$CNT, ts=$TS, 服务全程未重启) ==="
else
  # 超时未确认。先判断是“AGH 没加载”还是“服务/规则异常”。
  ALIVE=$(systemctl is-active adguardhome 2>/dev/null)
  if [ "$ALIVE" = "active" ] && [ "$CNT" -ge "$THRESH" ]; then
    # 订阅源文件本身已通过行数+体积校验，AGH 服务正常、条数达标，只是未能确认
    # 换成了新内容。此时回滚会把已校验通过的新文件换回旧的，状态更乱，且下一轮
    # refresh 本来就会加载，因此保留新文件并明确告警。
    atomic_replace "$UP" "$GOLD" || log "黄金备份更新失败（不影响本次生效）"
    rm -f "$UP"
    log "=== 警告: 文件已替换且条数达标($CNT)，但 ${ELAPSED}s 内未能确认内容生效 (refresh HTTP=$RCODE)，保留新文件等待下次 refresh ==="
    exit 0
  fi
  # 服务异常或条数异常 → 回滚：恢复订阅源 + 再次热刷新回旧规则
  if [ -f "$ROLLBACK" ]; then
    atomic_replace "$ROLLBACK" "$SITE" || log "回滚替换失败，需人工介入"
  else
    log "回滚文件不存在，保留当前订阅源，需人工介入"
  fi
  curl -s -u "$AUTH" -X POST "$AGH/control/filtering/refresh" \
    -H "Content-Type: application/json" -d '{"force":true}' --max-time 180 >/dev/null 2>&1
  log "=== 验证失败，已回滚订阅源并热刷新恢复 (最后规则数=$CNT, 服务=$ALIVE, refresh HTTP=$RCODE) ==="
  rm -f "$UP"
  exit 1
fi
