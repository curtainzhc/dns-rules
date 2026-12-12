#!/bin/bash
# 服务器主动从 Release 拉取最新规则并热刷新（pull 自愈链路）
# 由 crontab 每分钟触发（timeout 400）：meta 有更新才下载 166MB，
# 校验通过后交给 push-receive.sh 做替换/热刷新/三重确认/回滚。
# 2026-12-12 收进仓库：此前只存在于服务器，无版本管理，服务器重建即丢失。
set -u
LOG=/var/log/rules-pull.log
BASE=/opt/luckdns-site
TMP=/tmp/rules-pull
RAW="https://raw.githubusercontent.com/curtainzhc/dns-rules/main/data/meta.json"
REL="https://github.com/curtainzhc/dns-rules/releases/download/full-rules"
# 2026-12-12：原来只走 ghfast.top 单代理，代理挂掉整条自愈链路就失效。
# 改为「ghfast → 直连」两通道；单通道 180 秒，总时长压在 crontab 的 400 秒内。
PROXIES=("https://ghfast.top/" "")
mkdir -p "$TMP"

log(){ echo "[$(date '+%F %T')] $*" >> "$LOG"; }

# 依次尝试通道下载。$1=URL 相对路径 $2=输出 $3=超时秒
fetch(){
  local rel="$1" out="$2" tmo="$3" p
  for p in "${PROXIES[@]}"; do
    if curl -fsSL --max-time "$tmo" -o "$out" "${p}${rel}?t=$(date +%s)"; then
      return 0
    fi
  done
  return 1
}

# 0) 防并发：crontab 每分钟一次，上一轮没跑完就直接跳过（不排队堆积）
exec 9>/tmp/rules-pull.lock
flock -n 9 || { log "另一轮拉取正在进行，跳过"; exit 0; }

# 1) 拉小 meta，比对 last_sync_ts
if ! curl -fsSL --max-time 60 -o "$TMP/meta.json" "${PROXIES[0]}${RAW}?t=$(date +%s)"; then
  log "meta 拉取失败，跳过"; exit 1
fi
TS=$(python3 -c "import json;print(json.load(open('$TMP/meta.json'))['updated_ts'])" 2>/dev/null)
MT=$(python3 -c "import json;print(json.load(open('$TMP/meta.json'))['updated_at'])" 2>/dev/null)
LAST=$(cat "$BASE/last_sync_ts" 2>/dev/null || echo 0)
if [ "$TS" = "$LAST" ]; then
  log "已是最新 (ts=$TS)"; exit 0
fi
log "发现新版本 ts=$TS (上次 $LAST)，开始拉取"

# 2) 并行拉两档
( fetch "${REL}/rules-lite.txt" "$TMP/rules-lite.txt" 180 ) & P1=$!
( fetch "${REL}/rules-lite-500k.txt" "$TMP/rules-lite-500k.txt" 90 ) & P2=$!
wait $P1; R1=$?
wait $P2; R2=$?
if [ "$R1" -ne 0 ] || [ "$R2" -ne 0 ]; then
  log "大文件下载失败 (750w=$R1, 500k=$R2)，保留现有规则"; exit 1
fi

# 3) 校验条数 + 文件头时间戳（防 Release 尚未传完就拉到上一版）
#    绝不能写 `grep -c ... || echo 0`：无匹配时输出 "0" 且返回 1，
#    会拼成 "0\n0"，[ ] 报 integer expression 从而跳过校验。
LINES=$(grep -vcE '^\s*$|^!' "$TMP/rules-lite.txt" 2>/dev/null)
L500=$(grep -vcE '^\s*$|^!' "$TMP/rules-lite-500k.txt" 2>/dev/null)
LINES=${LINES:-0}; L500=${L500:-0}
HEAD_TS=$(grep -m1 '更新于' "$TMP/rules-lite.txt" | sed -n 's/.*更新于 \([0-9: -]*UTC\).*/\1/p')
if [ "$LINES" -lt 7490000 ] || [ "$L500" -lt 499000 ] || [ "$HEAD_TS" != "$MT" ]; then
  log "校验失败 (750w=$LINES, 500k=$L500, 文件头=$HEAD_TS, meta=$MT)，不替换，下次重试"; exit 1
fi

# 4) 50 万档原子落位 + meta 交给 push-receive 读
if cp -f "$TMP/rules-lite-500k.txt" "$BASE/.rules-lite-500k.new" \
   && mv -f "$BASE/.rules-lite-500k.new" "$BASE/rules-lite-500k.txt"; then
  :
else
  log "50万档落位失败"; exit 1
fi
cp -f "$TMP/meta.json" /tmp/push_meta.json

# 5) 750 万交给接收脚本（校验/原子替换/热刷新/三重确认/回滚都由它负责）。
#    直接传 $TMP 里的文件，省掉一次 166MB 拷贝；脚本成功后会把该文件删掉。
log "下载校验通过，交给 push-receive 替换并热刷新"
/opt/luckdns-site/push-receive.sh "$TMP/rules-lite.txt"
RC=$?
log "本轮结束 (rc=$RC, ts=$TS)"

# 6) 拦截能力回归：新规则上线后必跑，失败留痕（拦截能力只升不降）
if [ -x /opt/luckdns-site/verify-blocking.sh ]; then
  /opt/luckdns-site/verify-blocking.sh >> /var/log/blocking-verify.log 2>&1 \
    || logger -t luckdns "拦截能力校验失败 ts=$TS"
fi
exit $RC
