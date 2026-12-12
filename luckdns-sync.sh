#!/bin/bash
# LuckDNS 规则自动同步（备用 pull 链路，热刷新零中断版）：从 Release 拉精简版 750万，
# 替换本地订阅源 + 调用 refresh 热刷新，不重启 AdGuard，DNS 零中断。
# 每6小时检查；先读小 meta.json 判断是否有更新，有更新才下 163MB，失败自动回滚
set -u
# AGH 后台凭据：从环境变量/本机密钥文件读取，公开仓库不存明文密码。
AGH_PASS="${AGH_PASS:-$(cat /etc/luckdns/agh_pass 2>/dev/null)}"
AGH_AUTH="admin:${AGH_PASS:-}"
LOG=/var/log/luckdns-sync.log
BASE=/opt/luckdns-site
LAST=$BASE/last_sync_ts
TMP=/tmp/luckdns-sync
mkdir -p $TMP

log(){ echo "[$(date '+%F %T')] $*" | tee -a $LOG; }

RAWBASE="https://raw.githubusercontent.com/curtainzhc/dns-rules/main/data"
REL="https://github.com/curtainzhc/dns-rules/releases/download/full-rules/rules-lite.txt"
# 2026-12-11 审计修复：原来只走 ghfast.top 一个代理，代理挂掉整条备用链路失效。
# 改为「直连 → ghfast → gh-proxy」依次尝试。
PROXIES=("" "https://ghfast.top/" "https://gh-proxy.com/")

# 统计有效规则行（非空、非注释）。
# 不能写 `grep ... || echo 0`：grep -c 无匹配时输出 "0" 且返回 1，会拼成 "0\n0"，
# [ ] 报 integer expression，条件判假从而跳过校验。
count_non_comment(){ grep -vcE '^\s*$|^!' "$1" 2>/dev/null; }

# 多通道下载：成功返回0。$1=完整URL $2=输出
fetch_url(){
  local url="$1" out="$2" p
  for p in "${PROXIES[@]}"; do
    if curl -fsSL --retry 1 --max-time 1800 -o "$out" "${p}${url}"; then
      return 0
    fi
  done
  return 1
}

# 查询规则数（按订阅 URL 匹配 rules-lite.txt，避免订阅顺序变化时取错源）
get_count(){
  curl -s -u "$AGH_AUTH" http://127.0.0.1:3000/control/filtering/status 2>/dev/null \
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
# 只比 rules_count 会误判：旧规则同样 750 万，refresh 一返回就“达标”。
# 实测 AGH 会重写落盘文件（去掉注释头），所以 md5/首行比对无效，改用
# last_updated 变化 + 条数达标 + 缓存文件本轮被重写。
FDIR=/opt/adguardhome/work/data/filters

filter_info(){
  curl -s -m 5 -u "$AGH_AUTH" http://127.0.0.1:3000/control/filtering/status 2>/dev/null \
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

# 查询本机 DNS 是否正常解析（OK/FAIL）
get_dns(){
  python3 -c "
import socket,struct
q=b'\x12\x34\x01\x00\x00\x01\x00\x00\x00\x00\x00\x00'+b'\x05baidu\x03com\x00'+struct.pack('>HH',1,1)
s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM);s.settimeout(5)
try:
    s.sendto(q,('127.0.0.1',53));d,_=s.recvfrom(4096);print('OK' if d[3]&15==0 else 'FAIL')
except Exception: print('FAIL')" 2>/dev/null || echo FAIL
}

log "=== 检查更新开始 ==="
if [ -z "$AGH_PASS" ]; then
  log "AGH_PASS 未配置（/etc/luckdns/agh_pass 缺失），无法热刷新，本次跳过"
  exit 1
fi
# AGH 控制面预检：凭据错误时不要白下 163MB 再回滚
CODE=$(curl -s -o /dev/null -w '%{http_code}' -u "$AGH_AUTH" --max-time 10 http://127.0.0.1:3000/control/status 2>/dev/null)
[ -n "$CODE" ] || CODE=000
if [ "$CODE" != "200" ]; then
  log "AGH 控制面预检失败 HTTP=$CODE（凭据错误或服务未启动），本次跳过"
  exit 1
fi

# 1) 拉小元文件判断是否有更新
if ! fetch_url "${RAWBASE}/meta.json" "$TMP/meta.json"; then
  log "meta.json 拉取失败，本次跳过"; exit 1
fi
TS=$(python3 -c "import json;print(json.load(open('$TMP/meta.json'))['updated_ts'])" 2>/dev/null)
LT=$(python3 -c "import json;print(json.load(open('$TMP/meta.json'))['lite_total'])" 2>/dev/null)
if [ -z "$TS" ]; then log "meta 解析失败，跳过"; exit 1; fi
if [ "$LT" != "7500000" ]; then log "项目精简版条数=$LT 非750万，跳过"; exit 1; fi
OLD=$(cat "$LAST" 2>/dev/null || echo 0)
# 2026-12-11 审计修复：原判断依赖 AGH 内部缓存文件 $CACHE 是否存在，
# 该文件名是 AGH 自动生成的 filter ID，AGH 重建缓存后 ID 就变了，
# 会导致每轮都重新下载 163MB。改用站点订阅文件本身判断。
if [ "$TS" = "$OLD" ] && [ -f "$BASE/rules-lite.txt" ]; then
  log "与项目一致 (ts=$TS)，跳过"; exit 0
fi
log "项目有更新 ts=$TS (本地=$OLD)，开始同步 750万精简版"

# 2) 从 Release 拉 163MB 精简版
if ! fetch_url "$REL" "$TMP/rules-lite.txt"; then
  log "精简版下载失败，本次跳过"; exit 1
fi
LINES=$(count_non_comment "$TMP/rules-lite.txt"); LINES=${LINES:-0}
if [ "$LINES" -lt 7490000 ] || [ "$LINES" -gt 7510000 ]; then
  log "精简版行数异常 $LINES(应约750万)，跳过"; exit 1
fi
SIZE=$(stat -c%s "$TMP/rules-lite.txt" 2>/dev/null || echo 0)
if [ "$SIZE" -lt 150000000 ]; then log "文件大小异常 $SIZE 字节(<150MB)，疑似截断，跳过"; exit 1; fi
log "下载完成 $LINES 条 $SIZE 字节（赌博按价值3正常参与，不做类别剔除）"
THRESH=$((LINES * 999 / 1000))

# 3) 备份→替换订阅源→热刷新→轮询验证（不重启，DNS 零中断）
SITE=$BASE/rules-lite.txt
GOLD=/opt/adguardhome/work/data/filters/gold-750w.txt
CUR=$(count_non_comment "$SITE"); CUR=${CUR:-0}
# 原子替换：先写同目录 .tmp 再 mv，避免订阅端在 cp 中途拉到半截文件
atomic_replace(){
  cp -f "$1" "$2.tmp" && mv -f "$2.tmp" "$2"
}
# 黄金备份：仅当不存在或当前订阅源确为750万时更新，永不被坏文件覆盖
if [ ! -f "$GOLD" ] || [ "$CUR" -ge 7490000 ]; then
  atomic_replace "$SITE" "$GOLD" || log "黄金备份更新失败（继续本次同步）"
fi
atomic_replace "$SITE" "$SITE.baksync" || log "临时备份失败（继续）"

# 刷新前基线：last_updated 变化才能证明 AGH 真的完成了一轮更新
BASE_TS=$(filter_info | cut -d'|' -f3)
START_TS=$(date +%s)

if ! atomic_replace "$TMP/rules-lite.txt" "$SITE"; then
  log "替换订阅源失败（磁盘满/权限？），保留现有规则"; exit 1
fi
log "已替换订阅源文件，触发热刷新（基线 last_updated=${BASE_TS:-空}）"
RCODE=$(curl -s -o /dev/null -w '%{http_code}' -u "$AGH_AUTH" -X POST http://127.0.0.1:3000/control/filtering/refresh \
  -H "Content-Type: application/json" -d '{"force":true}' --max-time 10 2>/dev/null)
[ -n "$RCODE" ] || RCODE=000
log "refresh HTTP=$RCODE，开始轮询确认（最多 180 秒）"

# 确认判据：last_updated 变化 + 条数达标 +（有缓存文件时）缓存本轮被重写
CNT=0; OK=0; HOW=""; DNS=FAIL; ALIVE=inactive; ID=""; NEW_TS=""
for i in $(seq 1 90); do
  sleep 2
  DNS=$(get_dns); ALIVE=$(systemctl is-active adguardhome 2>/dev/null)
  [ -n "$ALIVE" ] || ALIVE=unknown
  INFO=$(filter_info)
  ID=$(echo "$INFO" | cut -d'|' -f1)
  CNT=$(echo "$INFO" | cut -d'|' -f2); CNT=${CNT:-0}
  NEW_TS=$(echo "$INFO" | cut -d'|' -f3)
  if [ "$CNT" = "0" ]; then CNT=$(get_count); CNT=${CNT:-0}; fi

  [ "$ALIVE" = "active" ] || continue
  [ -n "$NEW_TS" ] && [ "$NEW_TS" != "$BASE_TS" ] || continue
  [ "$CNT" -ge "$THRESH" ] || continue
  if [ -n "$ID" ] && [ -f "$FDIR/$ID.txt" ]; then
    MT=$(stat -c %Y "$FDIR/$ID.txt" 2>/dev/null || echo 0)
    if [ "$MT" -ge "$START_TS" ]; then OK=1; HOW="last_updated变化+条数达标+缓存已重写"; break; fi
  else
    OK=1; HOW="last_updated变化+条数达标(无缓存文件)"; break
  fi
done
ELAPSED=$(( $(date +%s) - START_TS ))
log "验证: 规则=$CNT DNS=$DNS 服务=$ALIVE 结果=${HOW:-未确认} 耗时=${ELAPSED}s"

if [ "$OK" = "1" ]; then
  echo "$TS" > "$LAST"
  rm -f "$SITE.baksync"
  log "=== 同步成功，已确认内容生效 ($HOW, ts=$TS, 热刷新零中断) ==="
else
  if [ "$ALIVE" = "active" ] && [ "$CNT" -ge "$THRESH" ]; then
    # 文件校验通过、服务正常、条数达标，只是未确认换成新内容。回滚会把已校验
    # 通过的新文件换回旧的，状态更乱；保留新文件，下次 refresh 会加载。
    rm -f "$SITE.baksync"
    log "=== 警告: 文件已替换且条数达标($CNT)，但 ${ELAPSED}s 内未能确认内容生效 (refresh HTTP=$RCODE)，保留新文件等待下次 refresh ==="
    exit 0
  fi
  if [ -f "$GOLD" ]; then
    atomic_replace "$GOLD" "$SITE" || log "回滚替换失败，需人工介入"
  else
    atomic_replace "$SITE.baksync" "$SITE" || log "回滚替换失败，需人工介入"
  fi
  curl -s -u "$AGH_AUTH" -X POST http://127.0.0.1:3000/control/filtering/refresh \
    -H "Content-Type: application/json" -d '{"force":true}' --max-time 180 >/dev/null 2>&1
  log "=== 验证失败，已从黄金备份回滚并热刷新恢复 (规则=$CNT 服务=$ALIVE refresh HTTP=$RCODE) ==="
  exit 1
fi
