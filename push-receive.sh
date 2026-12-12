#!/bin/bash
# 接收最新规则并安全替换（零中断热刷新版）
# 原理：AdGuard 订阅源指向本地 http://127.0.0.1:8080/rules-lite.txt，
#       只替换订阅源文件 + 调 /control/filtering/refresh 热刷新，不重启，DNS 零中断。
#
# 验证策略（2026-12-12 定稿）：
#   只比 rules_count 会误判——旧规则同为 750 万，refresh 一返回就“达标”。
#   实测 AGH 会把订阅内容重写落盘（去掉注释头：175,074,629 -> 175,074,445 字节），
#   所以 md5 / 首行比对必然失效，改用三重确认：
#     1) last_updated 相对刷新前基线发生变化（AGH 完成了一轮更新）
#     2) 该 filter 的规则数达到上传行数的 99.9%
#     3) 缓存文件 <filterId>.txt 的 mtime 不早于本次推送开始（文件确被本轮重写）
#   3 条同时满足才判成功。拿不到缓存文件时退化为 1+2（与 12-09 线上版一致），
#   因为 last_updated 与缓存 mtime 实测同一秒更新（10:43:32）。
#
# 用法: push-receive.sh <上传的临时文件路径>
set -u
LOG=/var/log/rules-push.log
SITE=/opt/luckdns-site/rules-lite.txt
GOLD=/opt/adguardhome/work/data/filters/gold-750w.txt
LAST=/opt/luckdns-site/last_sync_ts
FDIR=/opt/adguardhome/work/data/filters
AGH="http://127.0.0.1:3000"
# 凭据：环境变量 AGH_PASS 或 /etc/luckdns/agh_pass（权限 600），公开仓库不存明文
AGH_PASS="${AGH_PASS:-$(cat /etc/luckdns/agh_pass 2>/dev/null)}"
AUTH="admin:${AGH_PASS:-}"
UP="$1"

# tee：既写服务器日志，也回传 Actions 日志。
# 12-09 版只写文件，导致 Actions 里完全看不到校验/回滚过程。
log(){ echo "[$(date '+%F %T')] $*" | tee -a "$LOG"; }

# 统计有效规则行（非空、非注释）。
# 绝不能写 `grep ... || echo 0`：grep -c 无匹配时输出 "0" 且返回 1，
# 会拼成 "0\n0"，[ ] 报 integer expression，条件判假从而跳过校验。
count_non_comment(){ grep -vcE '^\s*$|^!' "$1" 2>/dev/null; }

# 原子替换：先写同目录临时文件再 mv，避免订阅端在 cp 中途拉到半截文件
atomic_replace(){ cp -f "$1" "$2.tmp" && mv -f "$2.tmp" "$2"; }

# 输出 "<filterId>|<rules_count>|<last_updated>"。
# 按订阅 URL 匹配 rules-lite.txt，避免订阅顺序变化时取到别的过滤器（原版取 filters[0]）。
filter_info(){
  curl -s -m 5 -u "$AUTH" "$AGH/control/filtering/status" 2>/dev/null \
    | python3 -c "
import sys,json
try:
    d=json.load(sys.stdin); fs=d.get('filters') or []
    pick=None
    for f in fs:
        if (f.get('url') or '').rstrip('/').endswith('rules-lite.txt'):
            pick=f; break
    if pick is None and fs: pick=fs[0]
    if not pick:
        print('||'); raise SystemExit
    fid=pick.get('id')
    print('%s|%s|%s' % ('' if fid is None else fid, pick.get('rules_count') or 0, pick.get('last_updated') or ''))
except Exception:
    print('||')
" 2>/dev/null
}

log "=== 收到推送，开始校验 ==="
if [ -z "$UP" ] || [ ! -f "$UP" ]; then log "文件不存在"; exit 1; fi

# 0) 凭据与 AGH 可达性预检：凭据为空/错误时先替换再回滚会造成状态与日志不一致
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

# 1) 严格校验：约750万条 + 体积>=150MB
LINES=$(count_non_comment "$UP"); LINES=${LINES:-0}
SIZE=$(stat -c%s "$UP" 2>/dev/null || echo 0)
log "校验: 规则行=$LINES 字节=$SIZE"
if [ "$LINES" -lt 7490000 ] || [ "$LINES" -gt 7510000 ] || [ "$SIZE" -lt 150000000 ]; then
  log "校验失败(应约750万行/>=150MB)，拒绝替换，保留现有规则"; rm -f "$UP"; exit 1
fi
# 条数兜底阈值：留 0.1% 余量，防 AGH 解析去重导致略少于文件行数
THRESH=$((LINES * 999 / 1000))

# 2) 备份当前订阅源作为回滚点；若其本身不是750万则用黄金备份
CUR=$(count_non_comment "$SITE"); CUR=${CUR:-0}
if [ "$CUR" -ge 7490000 ]; then
  atomic_replace "$SITE" "$SITE.pre-push" && ROLLBACK="$SITE.pre-push" || ROLLBACK="$GOLD"
else
  ROLLBACK="$GOLD"
fi

# 3) 记录刷新前的过滤器时间戳，用于判定是否真的换了内存规则
BASE_TS=$(filter_info | cut -d'|' -f3)
START_TS=$(date +%s)

# 4) 替换订阅源文件，触发热刷新（短请求，不傻等 180 秒）
if ! atomic_replace "$UP" "$SITE"; then
  log "替换订阅源失败（磁盘满/权限？），保留现有规则"
  rm -f "$UP" "$SITE.tmp"; exit 1
fi
log "已替换订阅源文件，触发热刷新（基线 last_updated=${BASE_TS:-空}）"
curl -s -u "$AUTH" -X POST "$AGH/control/filtering/refresh" \
  -H "Content-Type: application/json" -d '{"force":true}' --max-time 10 >/dev/null 2>&1 \
  || log "refresh 请求 10 秒内未返回，转入轮询（AGH 加载 750 万条约 15 秒）"

# 5) 轮询确认：90 次 × 2 秒 = 180 秒
CNT=0; OK=0; NEW_TS=""; ID=""; ALIVE=""; HOW=""
for i in $(seq 1 90); do
  sleep 2
  INFO=$(filter_info)
  ID=$(echo "$INFO" | cut -d'|' -f1)
  CNT=$(echo "$INFO" | cut -d'|' -f2); CNT=${CNT:-0}
  NEW_TS=$(echo "$INFO" | cut -d'|' -f3)
  ALIVE=$(systemctl is-active adguardhome 2>/dev/null)
  [ -n "$ALIVE" ] || ALIVE=unknown

  [ "$ALIVE" = "active" ] || continue
  # 必须看到 last_updated 变化，否则只是旧规则的 750 万在“达标”
  [ -n "$NEW_TS" ] && [ "$NEW_TS" != "$BASE_TS" ] || continue
  [ "$CNT" -ge "$THRESH" ] || continue

  if [ -n "$ID" ] && [ -f "$FDIR/$ID.txt" ]; then
    MT=$(stat -c %Y "$FDIR/$ID.txt" 2>/dev/null || echo 0)
    # 缓存文件必须是本轮重写的，排除“last_updated 变了但文件还是旧的”
    if [ "$MT" -ge "$START_TS" ]; then
      OK=1; HOW="last_updated变化+条数达标+缓存已重写"; break
    fi
  else
    # 拿不到缓存文件（AGH 改布局）时退化为 last_updated + 条数，不硬卡
    OK=1; HOW="last_updated变化+条数达标(无缓存文件)"; break
  fi
done
ELAPSED=$(( $(date +%s) - START_TS ))

if [ "$OK" = "1" ]; then
  atomic_replace "$UP" "$GOLD" || log "黄金备份更新失败（不影响本次生效）"
  TS=$(python3 -c "import json;print(json.load(open('/tmp/push_meta.json'))['updated_ts'])" 2>/dev/null || echo "")
  [ -n "$TS" ] && echo "$TS" > "$LAST"
  rm -f "$UP"
  log "=== 推送成功 ($HOW, 用时约 ${ELAPSED}s, rules=$CNT, last_updated=$NEW_TS, 服务未重启) ==="
else
  ALIVE=$(systemctl is-active adguardhome 2>/dev/null)
  if [ "$ALIVE" = "active" ] && [ "$CNT" -ge "$THRESH" ]; then
    # 文件本身已通过行数+体积校验，服务正常、条数达标，只是未确认换成新内容。
    # 回滚会把已校验通过的新文件换回旧的、状态更乱；保留新文件等下次 refresh。
    atomic_replace "$UP" "$GOLD" || log "黄金备份更新失败（不影响本次生效）"
    rm -f "$UP"
    log "=== 警告: 文件已替换且条数达标($CNT)，但 ${ELAPSED}s 内未确认新内容生效 (last_updated=${NEW_TS:-空} 基线=${BASE_TS:-空})，保留新文件等待下次 refresh ==="
    exit 0
  fi
  # 服务异常或条数异常 → 回滚：恢复订阅源 + 短请求触发刷新恢复
  if [ -f "$ROLLBACK" ]; then
    atomic_replace "$ROLLBACK" "$SITE" || log "回滚替换失败，需人工介入"
  else
    log "回滚文件不存在，保留当前订阅源，需人工介入"
  fi
  curl -s -u "$AUTH" -X POST "$AGH/control/filtering/refresh" \
    -H "Content-Type: application/json" -d '{"force":true}' --max-time 10 >/dev/null 2>&1
  log "=== 验证失败，已回滚订阅源并热刷新恢复 (最后规则数=$CNT, 服务=$ALIVE, last_updated=${NEW_TS:-空}) ==="
  rm -f "$UP"
  exit 1
fi
