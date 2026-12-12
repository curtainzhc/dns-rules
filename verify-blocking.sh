#!/bin/bash
# 拦截能力回归校验：任何规则改动后必须跑，FAIL 则不应上线。
# 判定：广告域必须返回 0.0.0.0 / :: / 空；业务域必须返回真实 IP（不能是 0.0.0.0）。
# 2026-12-12 收进仓库（原只在服务器，无版本管理）。
# 输出到 stdout，由调用方决定写哪个日志（pull-release 重定向到 blocking-verify.log）。
set -u

# 1) 条数基线
LITE=$(grep -vcE '^\s*$|^!' /opt/luckdns-site/rules-lite.txt 2>/dev/null)
L500=$(grep -vcE '^\s*$|^!' /opt/luckdns-site/rules-lite-500k.txt 2>/dev/null)
LITE=${LITE:-0}; L500=${L500:-0}
FAIL=0
[ "$LITE" -ge 7500000 ] || { echo "FAIL lite=$LITE < 7500000"; FAIL=1; }
[ "$L500" -ge 500000 ] || { echo "FAIL 500k=$L500 < 500000"; FAIL=1; }

# 2) 广告域必须被拦。用随机前缀规避 AGH 缓存，仍会命中父域规则。
ADS="doubleclick.net googlesyndication.com google-analytics.com ads.tiktok.com pixel.facebook.com adm.hotjar.com ads.apple.com.akadns.net searchads.lb-apple.com.akadns.net yk-ssp.ad.youku.com adx-core.youku.com oth.eve.mdt.qq.com pgdt.gtimg.cn"
n=0; AD_OK=0
for d in $ADS; do
  n=$((n+1))
  R=$(timeout 5 dig @127.0.0.1 "zz${n}q${RANDOM}.${d}" A +short +time=3 +tries=1 2>/dev/null | head -1)
  case "$R" in
    0.0.0.0|::|"") AD_OK=$((AD_OK+1));;
    *) echo "FAIL ad-not-blocked $d -> $R"; FAIL=1;;
  esac
done

# 3) 业务域必须放行
BIZ="baidu.com bag.itunes.apple.com 4-courier2.push.apple.com qq.com zhcluck.duckdns.org"
m=0; BIZ_OK=0
for d in $BIZ; do
  m=$((m+1))
  R=$(timeout 5 dig @127.0.0.1 "zz${m}q${RANDOM}.${d}" A +short +time=3 +tries=1 2>/dev/null | head -1)
  case "$R" in
    0.0.0.0|::) echo "FAIL biz-blocked $d -> $R"; FAIL=1;;
    *) BIZ_OK=$((BIZ_OK+1));;
  esac
done

TS=$(date '+%F %T')
if [ "$FAIL" -eq 0 ]; then
  echo "[$TS] PASS lite=$LITE 500k=$L500 ads=${AD_OK}/${n} biz=${BIZ_OK}/${m}"
  exit 0
else
  echo "[$TS] FAIL lite=$LITE 500k=$L500 ads=${AD_OK}/${n} biz=${BIZ_OK}/${m}"
  exit 1
fi
