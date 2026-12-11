#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GitHub Actions 专用：拉取原项目 -> 合并去重 -> 按价值精简 -> 写入 data/。
GitHub runner 在境外，raw.githubusercontent.com 直连即可，无需代理。

==================== 维护铁律（每次更新必须遵守，不得违反）====================
1. 保证拦截能力：精简版必须保留全部高价值拦截（LITE_MUST 置顶 + 价值 1/2/3 分级）。
   - 修误伤只能从源头 BLOCK_OVERBLOCK_ROOTS 精确剔除误伤域，且必须先确认该域近期
     日志未拦到真实广告、旗下具体广告/追踪子域不受影响；
   - 同一服务可能有多条规则（整域 + 独立子域），删误伤须 grep 同源全部规则一次性
     剔除，否则残留规则复拦（2026-12-01 米家 FDS 三条规则教训）；
   - 每轮生成后核对规则总数与 FORCE_BLOCK/LITE_MUST 必保项，拦截能力不得下降。
2. 补满规则不得硬截断：LITE_TOTAL 恒为 7500000，按价值分桶递补，不是砍母集前 N 行。
   - 误伤规则从源头删除后，空位由价值队列后面的规则自然顺延递补；
   - FORCE_BLOCK 强制注入采用「置顶加入 + 尾部等量移除」，总数恒定；
   - 严禁改成对母集做硬切片来凑数——那会打乱价值排序、丢掉高价值拦截。
=============================================================================
"""
import os, re, json, time, gc, urllib.request, concurrent.futures

BASE = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(BASE, "data", "raw")
DATA = os.path.join(BASE, "data")
TARGET = None          # None = 不裁剪，输出全部去重规则
BUILD_TO = None
LITE_TOTAL = 7500000   # 精简版纯拦截条数（项目与服务器统一档：750 万，压测为稳定上限）
LITE_500K_TOTAL = 500000  # 轻量档：50 万条，供低配设备/只想拦主流广告的场景订阅（价值队列前 50 万）
SKIP_NUMS = {"15"}       # gitcode WAF 拦截页
SPECIAL_NUMS = {"18"}    # 斜杠分隔聚合格式

CAT = {
    "24":"设备原生广告","25":"设备原生广告","26":"设备原生广告","27":"设备原生广告",
    "28":"设备原生广告","29":"设备原生广告","30":"设备原生广告","31":"设备原生广告",
    "32":"设备原生广告","33":"设备原生广告","34":"设备原生广告","22":"动态DNS/威胁",
    "05":"国内广告","12":"国内广告","13":"国内广告","11":"国内广告","14":"国内广告",
    "16":"国内广告","08":"国际广告/隐私","09":"国内广告","17":"国内广告","03":"国内广告",
    "10":"隐私追踪","06":"国内广告","01":"国内广告","21":"威胁情报","19":"国内广告",
    "04":"国内广告","20":"威胁情报","23":"赌博/成人","18":"综合hosts",
    "41":"综合hosts","42":"国际广告/隐私","43":"威胁情报",
    # 47个新源(编号44-90)类别标注
    "44":"国际广告/隐私","45":"国际广告/隐私","46":"国际广告/隐私","47":"国际广告/隐私","48":"国际广告/隐私","49":"国际广告/隐私","50":"威胁情报","51":"威胁情报","52":"威胁情报","53":"威胁情报","54":"区域广告","55":"区域广告","56":"区域广告","57":"区域广告","58":"区域广告","59":"威胁情报","60":"区域广告","61":"区域广告","62":"国际广告/隐私","63":"区域广告","64":"国际广告/隐私","65":"区域广告","66":"国际广告/隐私","67":"威胁情报","68":"威胁情报","69":"国际广告/隐私","70":"补充拦截","71":"区域广告","72":"区域广告","73":"国际广告/隐私","74":"国际广告/隐私","75":"区域广告","76":"威胁情报","77":"威胁情报","78":"区域广告","79":"补充拦截","80":"补充拦截","81":"威胁情报","82":"补充拦截","83":"国际广告/隐私","84":"补充拦截","85":"区域广告","86":"国际广告/隐私","87":"补充拦截","88":"国际广告/隐私","89":"国际广告/隐私","90":"补充拦截",
}
CAP = {}               # 不限制单源，全部保留
ORDER = ["24","25","26","27","28","29","30","31","32","33","34","22",
         "05","12","13","11","14","16","08","09","17","03","10","06","01",
         "21","19","04","20","23","18",
         "41","42","43",
         "44","45","46","47","48","49","50","51","52","53","54","55","56","57","58","59","60","61","62","63","64","65","66","67","68","69","70","71","72","73","74","75","76","77","78","79","80","81","82","83","84","85","86","87","88","89","90"]   # 41 trli-Pro 超大全球黑名单（1134万），放最后：先到的源优先归属，避免抢占高价值源；42/43 新源同样后置

# ===== 精简版价值分级（数字越小越优先保留）=====
# 1 = 日常必用：国内广告 / 设备原生广告 / 主流隐私
# 2 = 安全刚需：钓鱼 / 诈骗 / 恶意托管 / 防DoH绕路 / 动态DNS威胁
# 3 = 补充拦截：威胁情报TIF / 国际广告隐私 / 综合hosts
# 赌博源(23)按价值3参与过滤，不按类别剔除；成人无独立源，不拦截
LITE_VALUE = {
    # 1 国内广告 + 设备原生 + 主流隐私
    "01":1,"03":1,"04":1,"05":1,"06":1,"09":1,"11":1,"12":1,"13":1,"14":1,
    "16":1,"17":1,"19":1,"24":1,"25":1,"26":1,"27":1,"28":1,"29":1,"30":1,
    "31":1,"32":1,"33":1,"34":1,"10":1,
    # 2 安全刚需（含新加的钓鱼/Fake/Hoster/DoH绕过）
    "37":2,"39":2,"40":2,"35":2,"20":2,"22":2,"43":2,
    # 新源安全刚需(恶意/钓鱼/诈骗/挖矿)
    "50":2,"51":2,"52":2,"53":2,"59":2,"67":2,"68":2,"76":2,"77":2,"81":2,
    # 3 补充（含赌博源23，一律按价值参与，不按类别剔除）
    "21":3,"08":3,"36":3,"38":3,"18":3,"41":3,"23":3,"42":3,
    # 新源补充拦截
    "44":3,"45":3,"46":3,"47":3,"48":3,"49":3,"54":3,"55":3,"56":3,"57":3,"58":3,"60":3,"61":3,"62":3,"63":3,"64":3,"65":3,"66":3,"69":3,"70":3,"71":3,"72":3,"73":3,"74":3,"75":3,"78":3,"79":3,"80":3,"82":3,"83":3,"84":3,"85":3,"86":3,"87":3,"88":3,"89":3,"90":3,
}
LITE_EXCLUDE = set()  # 无硬性排除；所有规则一律按价值过滤

# 强制补充拦截：源库未收录、但实测确认是纯广告素材/CDN 的域名。
# 写入精简版时置顶加入，并从价值尾部等量移除，保持 LITE_TOTAL 恒定。
# pgdt.gtimg.cn：广点通素材 CDN（CNAME pgdt.tc.qq.com），掌盟等 App 开屏广告图从这里加载；
#   与活动页域名（jcc/game.gtimg.cn → cloud.tc.qq.com）路径不同，拦截不影响活动页。
FORCE_BLOCK = {
    "||pgdt.gtimg.cn^",
    # 2026-12-02：腾讯手机管家开屏广告（麦当劳/美团券/杨枝甘露等）下发通道。
    # 广点通核心域名(api.e.qq.com/sdk.e.qq.com/ad.qq.com/pgdt.gtimg.cn/rdelivery.qq.com 等)
    # 已拦，但该广告改走 mdt.qq.com 系列下发/上报，实测 18:24 截图时刻设备正在查
    # oth.eve.mdt.qq.com(54条)/oth.str.mdt.qq.com(33条)/sq.bls.mdt.qq.com(4条)。
    # 这三个 CNAME 到 ias.tencent-cloud.net，是纯后台上报/投放通道，非用户可见功能，
    # 拦截不影响微信/QQ 正常功能（mp.weixin/wxapp.tc.qq.com/支付等仍放行）。
    "||oth.eve.mdt.qq.com^",
    "||oth.str.mdt.qq.com^",
    "||sq.bls.mdt.qq.com^",
    # 2026-12-05：优酷开屏广告（美团投放）下发通道。实测 querylog 中广告主域
    # yk-ssp.ad.youku.com / adx-core.youku.com / adx-open-service.youku.com
    # (优酷广告 SSP/交易平台) 及 dspadlogger.waimai.meituan.com(美团广告投放日志)
    # 均为 NotFilteredNotFound(漏拦)，被拦的只是事后上报域(agoo-report/umeng)。
    # 这四条源里本有 ||domain^ 规则，但价值排序在 750 万之后被裁掉，故置顶强制注入。
    # 注意：ykimg.alicdn.com 是优酷正常视频封面 CDN，绝不可拦(拦了整站图片全裂)。
    "||yk-ssp.ad.youku.com^",
    "||adx-core.youku.com^",
    "||adx-open-service.youku.com^",
    "||dspadlogger.waimai.meituan.com^",
    # 2026-12-05：HttpDNS 反劫持——强制 App 回退系统 DNS(走 AGH)，
    # 否则 App 用 HttpDNS 拿真实 IP 直连，绕过 DNS 层导致开屏广告拦不掉。
    # 清单来源：querylog 实证(阿里系3条) + 业界公认(HttpDNS.Block/ControlD/PCDNFilter 交叉验证)。
    # 只收录域名入口；IP-CIDR(语法不支持)与 Apple doh.dns.apple.com(影响Apple ID)已剔除。
    # 已在源库收录的8条不重复加；bytedance.com 因白名单父域冲突加了无效故跳过。
    # 代价：所有 App 的 CDN 调度退化为普通 DNS，个别视频/图片可能略慢；可随时删此块回退。
    # --- 阿里系(querylog实证) ---
    "||httpdns.alicdn.com^",
    "||amdc.m.youku.com^",
    "||ipv6-amdc.base.youku.com^",
    "||amdc.m.taobao.com^",
    "||httpdns-api.aliyuncs.com^",
    "||httpdns-sc.aliyuncs.com^",
    "||httpdns.danuoyi.tbcache.com^",
    # --- 腾讯/微信/微博 ---
    "||httpdns.m.qq.com^",
    "||httpdns.weixin.qq.com^",
    "||dns.weixin.qq.com^",
    "||dns.weixin.qq.com.cn^",
    "||dns.weibo.cn^",
    # --- 百度 ---
    "||httpdns.baidu.com^",
    "||httpsdns.baidu.com^",
    "||httpdns.n.shifen.com^",
    # --- 字节/火山 ---
    "||httpdns.volcengineapi.com^",
    # --- 美团/京东 ---
    "||httpdns.meituan.com^",
    # --- B站/爱奇艺/网易/快手/华为/金山云/YY ---
    "||httpdns.bilivideo.com^",
    "||dns.iqiyi.com^",
    "||doh.iqiyi.com^",
    "||dns.qiyipic.iqiyi.com^",
    "||httpdns.music.163.com^",
    "||music.httpdns.c.163.com^",
    "||httpdns.n.netease.com^",
    "||httpdns.push.oppomobile.com^",
    "||hdns.ksyun.com^",
    "||httpdns.huaweicloud.com^",
    "||httpdns.gslb.yy.com^",
    "||httpdns.kwd.inkuai.com^",
    # 2026-12-05 补全：对比 VirgilClyne/GetSomeFries 的 HTTPDNS.Block 源头全集(52域名)，
    # 上一轮29条漏掉以下17条，补齐以覆盖业界完整清单。同样只收域名入口、剔除IP-CIDR。
    "||dig.zjurl.cn^",
    "||dig-ec.bdurl.net^",
    "||dns.wechat.com^",
    "||doh.ptqy.gitv.tv^",
    "||dotserver.douyucdn.cn^",
    "||httpdns-browser.platform.dbankcloud.cn^",
    "||httpdns-sdk.n.netease.com^",
    "||httpdns.bcelive.com^",
    "||httpdns.cctv.com^",
    "||httpdns.kg.qq.com^",
    "||httpdns.platform.dbankcloud.cn^",
    "||httpdns.platform.dbankcloud.com^",
    "||httpdns.zybang.com^",
    "||httpdns1.cc.cdnhwc5.com^",
    "||httpdnsvip.meituan.com^",
    "||loacalhttpdns.caiyunapp.com^",
    "||lofter.httpdns.c.163.com^",
}

# 白名单里的广告/统计类顶级父域必须剔除：
# 这类父域会把旗下所有广告子域(google-analytics/doubleclick/facebook pixel 等)
# 一并放行，导致 AdGuard Home 实测大量广告漏拦。具体子域白名单仍保留，防误杀。
ALLOW_BAD_ROOTS = {
    "2o7.net","googlesyndication.com","googleadservices.com","doubleclick.net","google.com",
    "facebook.com","ads-twitter.com","twitter.com","linkedin.com","pinterest.com","reddit.com",
    "redditmedia.com","youtube.com","tiktok.com","yahoo.com","yandex.ru","hotjar.com","bugsnag.com",
    "amazonaws.com","apple.com","icloud.com","mzstatic.com","samsung.com","miui.com","wp.com",
    # 这几个虽是精确条目而非父域，但同属主流统计/追踪，放行会让测试与实测漏拦
    "google-analytics.com","ssl.google-analytics.com","metrics.icloud.com","metrics.mzstatic.com",
}

# 精简版必保：主流广告/统计/追踪域（测试站与实测高频命中），价值级 0 排最前
LITE_MUST = {
    "google-analytics.com","ssl.google-analytics.com","analytics.google.com",
    "adservice.google.com","pagead2.googlesyndication.com","pagead2.googleadservices.com",
    "afs.googlesyndication.com","stats.g.doubleclick.net","ad.doubleclick.net",
    "static.doubleclick.net","m.doubleclick.net","mediavisor.doubleclick.net",
    "pixel.facebook.com","an.facebook.com","ads-api.twitter.com","static.ads-twitter.com",
    "ads.linkedin.com","ads.pinterest.com","log.pinterest.com","trk.pinterest.com",
    "ads.youtube.com","events.reddit.com","events.redditmedia.com",
    "ads.tiktok.com","analytics.tiktok.com","ads-api.tiktok.com","analytics-sg.tiktok.com",
    "bat.bing.com","stats.wp.com","analytics.yahoo.com","geo.yahoo.com","udcm.yahoo.com",
    "adm.hotjar.com","script.hotjar.com","notify.bugsnag.com","api.bugsnag.com",
    "adtago.s3.amazonaws.com","analytics.s3.amazonaws.com","analyticsengine.s3.amazonaws.com",
    "advice-ads.s3.amazonaws.com","metrics.icloud.com","metrics.mzstatic.com",
    "smetrics.samsung.com","nmetrics.samsung.com","gemini.yahoo.com",
}

# 白名单里这些主流广告/统计子域条目同样是误放行，一并剔除（与 LITE_MUST 对齐）
ALLOW_BAD_ROOTS |= LITE_MUST
ALLOW_BAD_ROOTS |= {
    "s3.amazonaws.com","analyticsengine.s3.amazonaws.com","advice-ads.s3.amazonaws.com",
    "analytics-query.yahoo.com","partnerads.ysm.yahoo.com","log.fc.yahoo.com",
    "appmetrica.yandex.ru","adfstat.yandex.ru","metrika.yandex.ru","adfox.yandex.ru",
    "events.reddit.com","ads-sg.tiktok.com","analytics-api.samsung.com",
    # 测试站复核发现的误放行：这 4 个父域/精确条目放行了主流广告统计域
    "g.doubleclick.net","media.net","sentry-cdn.com","112.2o7.net",
    "static.media.net","browser.sentry-cdn.com",
    # 主流大厂父域误放行：白名单源整片放行这些父域，导致旗下所有广告子域
    # （ad.qq.com / adnet.qq.com / 抖音广告等）被放过。剔除父域放行，
    # 旗下具体业务子域白名单仍保留，避免误杀正常功能。
    "qq.com","weixin.qq.com","baidu.com","jd.com","taobao.com",
    "bytedance.com","sogou.com","163.com","sohu.com",
    # 2026-12-11 日志实证+trli对照：源02(天影ADS白名单)把这三个广告上报域写成@@放行，
    # 合并算法"白名单优先"把它们从20+黑名单源中整体剔除，导致750w一条不剩、广告漏拦。
    # 加入白名单剔除清单(ALLOW_BAD_ROOTS)后，allow_set -= ALLOW_BAD_ROOTS 会把它们
    # 从白名单集合移除，使黑名单源收录正常进入规则。仅修纯上报域；qzonestyle.gtimg.cn
    # (QQ空间静态资源)暂不处理，避免误伤。置顶注入+尾部等量移除机制保持总数恒定。
    "rmonitor.qq.com","snowflake.qq.com",
}

os.makedirs(RAW, exist_ok=True)

def load_urls():
    items = {}
    with open(os.path.join(BASE, "urls.txt"), encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#"):
                num, name, url = line.split("|", 2)
                items[num] = (name, url)
    return items

def _try_url(u, timeout=40):
    """尝试单个 URL，成功返回 bytes，失败返回 None。"""
    try:
        req = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = bytearray()
            t0 = time.time()
            while True:
                chunk = resp.read(65536)
                if not chunk:
                    break
                data.extend(chunk)
                if time.time() - t0 > timeout:
                    return None   # 慢速流整体超时，避免单个源拖死整轮更新
            data = bytes(data)
        head = data[:300].decode("utf-8", "ignore").lower()
        if "<!doctype" in head or "<html" in head or "访问被拦截" in data[:500].decode("utf-8", "ignore"):
            return None
        return data
    except Exception:
        return None

def fetch_large_range(url, out, total, parts=24, workers=12, timeout=120):
    """大文件用 HTTP Range 并行分片下载（gh-proxy 支持 206），避免慢速流整体超时。"""
    import urllib.error
    with open(out, "wb") as f:
        f.truncate(total)
    size = total // parts
    def get(i):
        s = i * size
        e = total - 1 if i == parts - 1 else (i + 1) * size - 1
        for _ in range(4):
            try:
                req = urllib.request.Request(url, headers={"Range": f"bytes={s}-{e}", "User-Agent": "Mozilla/5.0"})
                with urllib.request.urlopen(req, timeout=timeout) as resp:
                    buf = resp.read()
                if len(buf) == e - s + 1:
                    with open(out, "r+b") as f:
                        f.seek(s); f.write(buf)
                    return True
            except Exception:
                pass
        return False
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as ex:
        ok = sum(1 for r in ex.map(get, range(parts)) if r)
    return ok == parts

def fetch_one(num, name, url):
    """拉取单源：直连与代理候选并行竞速，谁先成功用谁；全失败则沿用旧缓存。"""
    out = os.path.join(RAW, f"{num}_{name}.txt")
    # 41 trli-Pro 是 247MB 超大文件，走 Range 分片下载
    if num == "41":
        proxy = "https://gh-proxy.com/" + url
        total = 258925616
        if fetch_large_range(proxy, out, total) and os.path.getsize(out) == total:
            return num, True, total
        if os.path.exists(out) and os.path.getsize(out) > 0:
            return num, False, -os.path.getsize(out)
        return num, False, 0
    candidates = [url]
    if "github.com" in url:
        candidates += ["https://gh-proxy.com/" + url,
                       "https://ghfast.top/" + url.replace("https://", "")]
    # 所有候选并行发起，取第一个成功
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(candidates)) as ex:
        futs = [ex.submit(_try_url, u) for u in candidates]
        for fut in concurrent.futures.as_completed(futs):
            data = fut.result()
            if data:
                with open(out, "wb") as f:
                    f.write(data)
                return num, True, len(data)
                # 注意：不 cancel 其他 future，让线程自然结束
    if os.path.exists(out) and os.path.getsize(out) > 0:
        return num, False, -os.path.getsize(out)   # 沿用上次缓存
    return num, False, 0

def fetch_all():
    items = load_urls()
    tasks = [(n, name, url) for n, (name, url) in items.items() if n not in SKIP_NUMS]
    results = []
    # 33 个源并发；每个源内部再并发候选，整体耗时≈最慢单源
    with concurrent.futures.ThreadPoolExecutor(max_workers=12) as ex:
        futs = [ex.submit(fetch_one, *t) for t in tasks]
        for fut in concurrent.futures.as_completed(futs):
            r = fut.result()
            results.append(r)
            tag = "OK" if r[1] else ("旧缓存" if r[2] < 0 else "失败")
            print(f"  [{r[0]}] {tag} {r[2]}", flush=True)
    return sorted(results), items

# dnshosts-all 是 AdGuard Home 的 DNS 分流配置，域名块里混入了公共 DNS 服务器地址
# （tls://dns.google:853、https://dns.nextdns.io/dns-query 等被斜杠切碎后的 hostname）。
# 这些不是广告域名，拦截它们会导致公共 DNS 解析失败，必须剔除。
DNS_SERVER_HOSTS = {
    "dns.google","dns.google.com","1dot1dot1dot1.cloudflare-dns.com","chrome.cloudflare-dns.com",
    "edge.nextdns.io","dns.nextdns.io","anycast.dns.nextdns.io","doh3.dns.nextdns.io",
    "firefox.dns.nextdns.io","dns1.nextdns.io","dns2.nextdns.io","steering.nextdns.io","nextdns.io",
    "dns-unfiltered.adguard.com","unfiltered.adguard-dns.com","adguard-dns.com","dns.adguard.com",
    "dns12.quad9.net","alpha-dns.quad9.net","dns.quad9.net","doh.opendns.com","ordns.he.net",
    "dns.twnic.tw","common.dot.dns.yandex.net","dns.mullvad.net","doh.dns.sb","dns.sb",
}
# 兜底：这些后缀/关键词基本可判定为公共 DNS 服务端，而非广告域名
DNS_SERVER_PAT = re.compile(r'(cloudflare-dns|nextdns|adguard-dns|quad9|opendns|dns\.google|dns\.twnic|dns\.mullvad|dot\.dns\.yandex)')

def is_dns_server(d):
    return d in DNS_SERVER_HOSTS or bool(DNS_SERVER_PAT.search(d))

def convert_special(num, name):
    path = os.path.join(RAW, f"{num}_{name}.txt")
    if not os.path.exists(path):
        return 0
    s = open(path, encoding="utf-8", errors="ignore").read()
    pat = re.compile(r'^[0-9a-zA-Z]([0-9a-zA-Z\-._]*[0-9a-zA-Z])?$')
    seen, out, dropped = set(), [], 0
    for x in s.split("/"):
        d = x.strip().lower().rstrip(".")
        if "." in d and " " not in d and ":" not in d and "[" not in d and "]" not in d and pat.match(d):
            if is_dns_server(d):
                dropped += 1
                continue
            if d not in seen:
                seen.add(d); out.append(f"0.0.0.0 {d}")
    if not out:
        return 0   # 转换结果为空时不覆盖缓存，避免下载异常导致该源永久失效
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(out) + "\n")
    print(f"    [{num}] 剔除 {dropped} 个公共DNS服务器地址", flush=True)
    return len(out)

re_hosts = re.compile(r'^(?:0\.0\.0\.0|127\.0\.0\.1|::1?)\s+(.+)$', re.I)
re_clean = re.compile(r'^[0-9a-zA-Z]([0-9a-zA-Z\-._]*[0-9a-zA-Z])?$')
SKIP_DOM = {"localhost","localhost.localdomain","broadcasthost","ip6-localhost","ip6-loopback","local"}

# 整域误伤保护：这类规则把整个根域全部拦掉，误伤极大、拦截价值极低。
#  1) 根域级 CDN/云服务商：Akamai/Cloudflare/AWS 等承载苹果、微软、银行、政府等海量正常服务
#  2) 国民级 App/服务主域：高德/大众点评/网易邮箱/谷歌/字节等主域，整域拦会让整个 App 不可用
# 仅剔除「整域」规则(如 ||amap.com^)，旗下具体的广告子域(如 ||adashx.ut.amap.com^)仍保留。
BLOCK_OVERBLOCK_ROOTS = {
    # 腾讯云验证码/安全验证域误伤（2026-12-08 实测）：
    # 中国联通App安全验证页报"系统或网络异常，请稍后重试"，根因是
    # turing.captcha.qcloud.com（腾讯云验证码服务）被 hagezi/1Hosts-Xtra 广告源收进
    # ||turing.captcha.qcloud.com^，导致验证码拿不到、验证失败。
    # 日志实证：23:05:48/23:03:58 该域被拦，与用户截图时刻吻合、客户端为其手机。
    # 该域是安全验证功能非广告，精确剔除单条。
    "turing.captcha.qcloud.com",
    # 腾讯云验证码实例后端 CNAME 域误伤（2026-12-09 实测，同一故障的深层原因）：
    # 只删 turing.captcha.qcloud.com 不够——该域 CNAME 到 ins-<实例>.ias.tencent-cloud.net，
    # 广告源同时收录了这些 CNAME 目标，AGH 按 CNAME 目标命中黑名单，验证码链仍被拦成 0.0.0.0。
    # 日志实证：11:24:09 turing.captcha.qcloud.com 被 ||ins-taraok4w.ias.tencent-cloud.net^ 拦截，
    # 与联通 App 安全验证失败时刻完全吻合。IAS 为验证码实例动态分配域，整族剔除；
    # 腾讯后台上报(mdt.qq.com 系列)已在入口域 FORCE_BLOCK，不依赖 CNAME 目标拦截。
    "ins-taraok4w.ias.tencent-cloud.net",
    "ins-0xt2bis9.ias.tencent-cloud.net",
    # 其余实测误伤（2026-12-09 全量体检，查询日志按 CNAME 目标被拦）：
    # configuration-lb.ls-apple.com.akadns.net：iOS 定位服务配置下发，被拦 26 次/半小时，
    #   会导致定位/查找类功能异常；init-p01md-lb.push-apple.com.akadns.net：Apple 推送初始化。
    # jtrn.is.autonavi.com.gds.alibabadns.com：Apple 地图（国内高德）瓦片/定位 CDN。
    # newloc.map.n.shifen.com：百度地图定位接口，被拦会导致依赖百度定位的 App 定位失败。
    # douyincdn.com.230b2a2545cfa773.queniubg.com：抖音直播/视频拉流 CDN（pull-tsl-*），
    #   被拦会直接导致抖音视频/直播加载失败；同族 ad.oceanengine 等广告 CNAME 仍保留。
    "configuration-lb.ls-apple.com.akadns.net",
    "init-p01md-lb.push-apple.com.akadns.net",
    "jtrn.is.autonavi.com.gds.alibabadns.com",
    "newloc.map.n.shifen.com",
    "douyincdn.com.230b2a2545cfa773.queniubg.com",
    # Apple 账户恢复 / Apple 支持诊断风控信号误伤（2026-12-09 16:09 实测）：
    # odin-signals.apple.com 被 hagezi Apple 原生追踪源收录为 ||odin-signals.apple.com^，
    # 但它是 Apple ID 验证/账户恢复/支持诊断采集设备信号的风险评估接口。
    # 日志实证：16:08:13/16:08:37 该域被拦，16:09 用户截图"验证失败·连接服务器时出现问题"；
    # 规则源 issue #4209 亦确认拦此域会导致 Apple 诊断卡在采集中间无法完成。
    # 精确剔除单条，不影响 iadsdk/api-adservices 等真广告域。
    "odin-signals.apple.com",
    # 中国联通 App 重置密码/登录失败（9999 系统或网络异常，2026-12-09 16:51 实测）：
    # msv6.wosms.cn 是联通「一键登录/本机号码认证」服务（网易易盾文档亦列为联通认证协议地址），
    # 被广告源收进 ||msv6.wosms.cn^，点"下一步"时本机号码校验拿不到 → 报 9999。
    # 日志实证：16:50:23/16:50:45 该域被拦，与截图时刻吻合；同期 loginxx/loginxhm/loginhl.10010.com 均放行。
    # 精确剔除单条，wosms.cn 主域与其他子域规则保持不变。
    "msv6.wosms.cn",
    # Apple ID 双重认证短信验证码提交失败（2026-12-09 17:45 实测）：
    # appleid.cdn-apple.com CNAME 到 com.w.kunluncan.com（网宿 CDN 通用目标），
    # 该 CNAME 目标被广告源收进 ||com.w.kunluncan.com^，AGH 按 CNAME 目标连坐拦截，
    # 验证页资源拿不到 → "验证失败·连接服务器时出现问题"。
    # 日志实证：17:44:26 appleid.cdn-apple.com 被此规则拦，同期 account.apple.com/gsa.apple.com 均放行。
    # 精确剔除单条；其他形如 *.w.kunluncan.com 的具体广告/追踪子域规则全部保留。
    "com.w.kunluncan.com",
    # Apple 设备初始化/激活链路误伤（2026-12-09 19:38 实测）：
    # init-kt.apple.com 被 hosts 式规则 0.0.0.0 init-kt.apple.com 整域拦截，
    # 与 App 更新验证失败 + Apple ID 双重认证「验证失败·连接服务器时出现问题」截图时刻完全吻合。
    # 该域属于 Apple init/激活配置服务（同源 init-kt-prod.ess.apple.com 为设备初始化配置入口），
    # 同期 gsa-gpk / gateway.icloud / bag.itunes / configuration.ls 等均正常放行，仅此一条被拦。
    # 精确剔除单条，iadsdk/api-adservices 等 Apple 广告域保持拦截。
    "init-kt.apple.com",
    # AWS CloudFront 东京节点 IP 误伤（2026-12-05 实测）：
    # Apple 播客音频域 file.cdn.firstory.me → CNAME media.cdn.firstory.me
    # → d3mww1g1pfq2pt.nrt57-p6.cloudfront.net → 3.169.5.57/81/93/102。
    # 威胁情报源把 3.169.5.57 收进 ||IP^ 黑名单，导致该节点被解析成 0.0.0.0，
    # 音频间歇性连不上、Apple 播客卡在"正在载入"。该 IP 为 AWS 共享 CDN 节点，
    # 精确剔除单条（同段 81/93/102 本就未被收录，无需处理）。
    "3.169.5.57",
    # CDN / 云服务商
    "akadns.net","akadns6.net","akamaized.net","akamai.net","akamaiedge.net",
    "edgekey.net","edgesuite.net","cloudflare.net","cloudfront.net",
    "amazonaws.com","azureedge.net","azurefd.net","fastly.net","fastlylb.net",
    # 国民级 App / 服务主域
    "amap.com","autonavi.com","dianping.com","126.com","google.com","bytedance.com",
    # 百度主站 CDN：a.shifen.com 是 www.baidu.com 的 CNAME 目标，整域拦截会误伤百度主站
    # (旗下精确广告/追踪子域如 hm.e.shifen.com / collector.n.shifen.com 不受影响)
    "a.shifen.com",
    # 腾讯游戏活动页：jcc.qq.com 解析到 cloud.tc.qq.com/legopic2.tdnsv6.com 腾讯CDN，
    # 掌盟等"发现-活动"H5 依赖它，整域拦会导致活动页 -1000 打不开。
    # (旗下具体广告/追踪子域如 gdt.qq.com / beacon.qq.com 不受影响)
    "jcc.qq.com",
    # AI 模型跑分评测站 artificialanalysis.ai 裸域被 hosts 式规则 0.0.0.0 误拦、打不开。
    "artificialanalysis.ai",
    # AI 模型竞技场 arena.ai（原 lmarena.ai）裸域被 hosts 式规则 0.0.0.0 误拦、打不开。
    # 旗下具体广告/追踪子域不受影响。
    "arena.ai",
    "lmarena.ai",
    # DeepSeek 官方服务被 ||deepseek.com^ 整域误拦：chat.deepseek.com（主 API）、
    # hif-*.deepseek.com（推理域）全部打不开、App 对话加载失败。主域下无广告子域，整域放行安全。
    "deepseek.com",
    # 七牛 CDN 通用调度域 allcdn.lv2.qnydns.com 被整域误拦，导致 CNAME 到七牛的正常图片域
    # （如 image.xiaobaoming.com，微信小程序影视资源）连坐解析成 0.0.0.0、提示"网络不稳定"。
    # 该规则近期日志只命中这一张图片域、未拦到任何广告，属低效+误伤规则，整域剔除。
    "allcdn.lv2.qnydns.com",
    # 小米 FDS 图片/文件 CDN api.xiaomi.com 被 ||api.xiaomi.com^ 整域误拦：
    # cnbj1.fds.api.xiaomi.com / cdn.fds.api.xiaomi.com 是米家 App 设备照片/图标 CDN，
    # 被连坐解析成 0.0.0.0，设备照片加载不出全是灰色占位图。
    # 该规则近期日志只命中 api.xiaomi.com 本身与照片 CDN、未拦到任何广告，属低效+误伤，整域剔除。
    # (小米具体广告/追踪子域如 sdkconfig.ad.xiaomi.com / sentry.d.xiaomi.net 不受影响)
    "api.xiaomi.com",
    # 小米 FDS 图片/文件 CDN 的独立子域规则，同为米家设备照片/缩略图来源，均未拦到广告。
    "cdn.fds.api.xiaomi.com",
    "cdn-thumb.fds.api.xiaomi.com",
    "awssgp0-files.fds.api.xiaomi.com",
    # 百度 boxer.baidu.com CNAME 到 mbd.n.shifen.com，该百度 CDN 子域被整域误拦导致打不开。
    # (shifen 家族具体广告/追踪子域如 hm.e.shifen.com / collector.n.shifen.com 不受影响)
    "mbd.n.shifen.com",
}

def norm(d): return d.strip().lower().rstrip(".")
def valid(d): return "." in d and "*" not in d and re_clean.match(d) is not None

def atomic_write(path, content):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(content)
    os.replace(tmp, path)

def write_change(meta, old_meta, items):
    """对比更新前后的 meta，生成本次变更摘要 data/change.json。"""
    old = old_meta if isinstance(old_meta, dict) else {}
    def delta(key):
        nv, ov = meta.get(key, 0), old.get(key, 0)
        return nv - ov if isinstance(nv, (int, float)) and isinstance(ov, (int, float)) else 0
    ev = os.environ.get("GITHUB_EVENT_NAME", "")
    event = "定时" if ev == "schedule" else ("手动" if ev == "workflow_dispatch" else "本地")
    # 北京时间（runner 多为 UTC，这里手动 +8 避免时区误差）
    ts_bj = time.strftime("%Y-%m-%d %H:%M", time.gmtime(time.time() + 8 * 3600))
    old_ps, new_ps = old.get("per_src", {}), meta.get("per_src", {})
    src_changed = []
    for num in set(list(old_ps) + list(new_ps)):
        d = new_ps.get(num, 0) - old_ps.get(num, 0)
        if d:
            src_changed.append({"num": num, "name": items.get(num, (num,))[0],
                                "old": old_ps.get(num, 0), "new": new_ps.get(num, 0), "delta": d})
    src_changed.sort(key=lambda x: -abs(x["delta"]))
    change = {
        "time": ts_bj, "event": event, "first": not bool(old),
        "total": {"new": meta.get("total", 0), "old": old.get("total", 0), "delta": delta("total")},
        "lite": {"new": meta.get("lite_total", 0), "old": old.get("lite_total", 0), "delta": delta("lite_total")},
        "allow": {"new": meta.get("allow", 0), "old": old.get("allow", 0), "delta": delta("allow")},
        "src_changed": src_changed,
    }
    atomic_write(os.path.join(DATA, "change.json"), json.dumps(change, ensure_ascii=False, indent=2))


# ===== 2026-12-09 全量还原（按用户要求关闭全部人工干预）=====
# 下面四个集合全部清空：
#   FORCE_BLOCK            原 54 条置顶强制拦截（8 广告 + 46 HttpDNS）
#   BLOCK_OVERBLOCK_ROOTS  原 45 条整域误伤放行 + *.ias.tencent-cloud.net 后缀族
#   ALLOW_BAD_ROOTS        原人工"防止源白名单整片放过广告父域"的修正
#   LITE_MUST              原人工必保清单
# 保留：LITE_VALUE 价值分级、源自带 @@ 白名单、格式归一/去重/价值排序逻辑。
# 主流广告域：源白名单会放过这些根域，强制置顶注入全量与两档精简。
AD_FORCE = {
    "doubleclick.net", "googleadservices.com", "googlesyndication.com",
    "pgdt.gtimg.cn", "iadsdk.apple.com", "api-adservices.apple.com",
    "oth.eve.mdt.qq.com", "oth.str.mdt.qq.com", "sq.bls.mdt.qq.com",
    "yk-ssp.ad.youku.com", "adx-core.youku.com",
    # 2026-12-10 补充：精简版按价值裁剪时漏掉的国际广告/分析/社交追踪端点。
    # 依据 turtlecute Ad Blocker Test 的 Host 全集逐条核对（750 万档实测漏 58 条，
    # 拦截率 68% vs 理论满分 97%）。这些域均为纯广告/遥测端点，不含主域业务。
    "adtago.s3.amazonaws.com", "analyticsengine.s3.amazonaws.com",
    "analytics.s3.amazonaws.com", "advice-ads.s3.amazonaws.com",
    "adservice.google.com", "analytics.google.com",
    "google-analytics.com", "ssl.google-analytics.com",
    "adm.hotjar.com", "identify.hotjar.com", "insights.hotjar.com",
    "script.hotjar.com", "surveys.hotjar.com", "careers.hotjar.com",
    "stats.wp.com",
    "notify.bugsnag.com", "sessions.bugsnag.com", "api.bugsnag.com", "app.bugsnag.com",
    "pixel.facebook.com", "an.facebook.com",
    "ads.linkedin.com", "analytics.pointdrive.linkedin.com",
    "events.reddit.com", "events.redditmedia.com",
    "ads-api.tiktok.com", "analytics.tiktok.com", "ads-sg.tiktok.com",
    "analytics-sg.tiktok.com", "business-api.tiktok.com", "ads.tiktok.com",
    "static.ads-twitter.com", "ads-api.twitter.com",
    "ads.pinterest.com", "log.pinterest.com", "trk.pinterest.com",
    "ads.youtube.com",
    "ads.yahoo.com", "analytics.yahoo.com", "geo.yahoo.com", "udcm.yahoo.com",
    "analytics.query.yahoo.com", "partnerads.ysm.yahoo.com", "log.fc.yahoo.com",
    "gemini.yahoo.com",
    "appmetrica.yandex.ru", "adfstat.yandex.ru", "metrika.yandex.ru", "adfox.yandex.ru",
    "metrics.icloud.com", "metrics.mzstatic.com",
    "books-analytics-events.apple.com", "weather-analytics-events.apple.com",
    # 2026-12-11 日志实证漏拦：酷安信息流/开屏广告走腾讯优量汇(GDT)。
    # 该批域来自综合hosts(价值3)，按价值取750万时被挤出导致漏拦。
    # 置顶强制注入，尾部等量移除最低价值域，总数恒定、拦截能力不下降。
    # 均为纯广告投放/上报域，不含 QQ/微信业务(mp.weixin/wxapp/支付等均不在其中)。
    "gdt.qq.com", "e.qq.com", "ad.qq.com", "adnet.qq.com", "rdelivery.qq.com",
    "notes-analytics-events.apple.com",
    "tracking.rus.miui.com",
    "smetrics.samsung.com", "nmetrics.samsung.com", "samsung-com.112.2o7.net",
}
FORCE_BLOCK = {f"||{d}^" for d in AD_FORCE}
# 2026-12-10 17:48 实测误伤（本轮唯一人工剔除项，其余仍全部清空）：
#   akadns.net —— Akamai CDN 调度根域，广告源收录为 ||akadns.net^。
#     Apple 大量域名（bag/fpinit/play/init/librarydaap.itunes.apple.com、
#     s.mzstatic.com、amp-api.music.apple.com 等）CNAME 到 *.akadns.net，
#     AGH 按 CNAME 目标命中黑名单 → 90 分钟内连带拦截 Apple 域名 536 次，
#     表现为 Apple Music、播客「一直转圈、加载不出来、不报错」。
#     只剔整域规则，旗下 ad 类 CNAME 子域仍保留。
#   ocsp.digicert.com / ocsp.edge.digicert.com —— DigiCert 证书吊销检查（OCSP），
#     被拦后 iOS TLS 握手卡在证书校验，同样表现为请求挂起。
BLOCK_OVERBLOCK_ROOTS = {
    "akadns.net",
    "ocsp.digicert.com",
    "ocsp.edge.digicert.com",
    # 2026-12-10 17:39-17:47 实测：Apple 业务子域的 Akamai CNAME 目标被连坐拦截。
    # 日志实证：
    #   *-courier2.push.apple.com → courier-push-apple.com.akadns.net 被拦 8 次
    #     （推送通道，被拦则 iMessage/邮件/第三方推送延迟或收不到）
    #   lcdn-locator.apple.com → lcdn-locator-usuqo.apple.com.akadns.net 被拦
    # 只剔业务类子域；iadsdk / ads.apple / searchads / cstat-lb 等广告类 CNAME 仍保留拦截。
    "courier-push-apple.com.akadns.net",
    "courier-sandbox-push-apple.com.akadns.net",
    "lcdn-locator-usuqo.apple.com.akadns.net",
    "diagnostics.apple.com.akadns.net",
    "diagassets-lb.apple.com.akadns.net",
    "idiagnostics.apple.com.akadns.net",
    "gs-loc.ls-apple.com.akadns.net",
    "iphone-ld.origin-apple.com.akadns.net",
    "partiality.itunes-apple.com.akadns.net",
    "radarsubmissions.apple.com.akadns.net",
    "iphonesubmissions.apple.com.akadns.net",
    # 2026-12-10 20:05 复核：news.iad-apple 属 iAd 广告平台（iad-apple.com），
    # 从剔除清单移除、恢复拦截；只保留上面 11 条非广告业务子域。
    # 同日 20:05 补充（hosts 格式规则，原清单遗漏，日志实证）：
    #   configuration.ls.apple.com 被 0.0.0.0 configuration-lb.ls-apple.com.akadns.net 拦 3 次
    #     → Apple 定位/查找配置下发
    #   init-p01md/p01st/s01st-lb.push-apple.com.akadns.net → Apple 推送通道初始化
    #   pancake-cn.cdn-apple.com.akadns.net → Apple 中国区 CDN（App 下载/更新）
    "configuration-lb.ls-apple.com.akadns.net",
    "init-p01md-lb.push-apple.com.akadns.net",
    "init-p01st-lb.push-apple.com.akadns.net",
    "init-s01st-lb.push-apple.com.akadns.net",
    "pancake-cn.cdn-apple.com.akadns.net",
    # Apple 地图定位（国内走高德 CNAME）：gsp85-cn-ssl.ls.apple.com 被
    # ||jtrn.is.autonavi.com.gds.alibabadns.com^ 拦 6 次，仅剔该 CNAME 目标，
    # ||autonavi.com^ 整域与高德广告子域不受影响。
    "jtrn.is.autonavi.com.gds.alibabadns.com",
    # 抖音直播/视频拉流 CDN：pull-tsl-vr-l3/spe-l3.douyincdn.com 被 CNAME 目标
    # ||douyincdn.com.230b2a2545cfa773.queniubg.com^ 拦 6 次，直接导致视频加载失败。
    # 已确认该 CNAME 目标无父域整族规则，剔除单条有效；同族 ad.oceanengine 等仍保留。
    "douyincdn.com.230b2a2545cfa773.queniubg.com",
    # 注：友盟推送（aspect-upush / utoken）本次不放行。
    # 原因是规则源存在整族规则 0.0.0.0 umeng.com.gds.alibabadns.com，
    # 拦掉全部 *.umeng.com 的 CNAME 解析；只剔推送子域无效，
    # 要修必须剔整族，等于放行友盟统计/日志（广告追踪），得不偿失。
    # 华为智慧生活 App「无法连接服务器」（2026-12-10 22:44 实测）：
    #   hwid.platform.hicloud.com 被拦 8 次 —— 华为账号登录/鉴权；
    #   iothome-drcn.things.dbankcloud.cn 被拦 3 次 —— IoT 设备接入与控制；
    #   grs.dbankcloud.{cn,com,asia,eu} / grs.platform.dbankcloud.ru 各 3 次 ——
    #     GRS 全局路由服务，App 启动时靠它定位最近服务器，拦了直接"连不上"；
    #   contentcenter-drcn.dbankcdn.com（父域 ||dbankcdn.com^）—— 设备图标/主题资源。
    # 遥测类 metrics1.data.dbankcloud.cn / data.dbankcloud.cn 继续拦截。
    "hwid.platform.hicloud.com",
    "iothome-drcn.things.dbankcloud.cn",
    "grs.dbankcloud.cn",
    "grs.dbankcloud.com",
    "grs.dbankcloud.asia",
    "grs.dbankcloud.eu",
    "grs.platform.dbankcloud.ru",
    "contentcenter-drcn.dbankcdn.com",
}
ALLOW_BAD_ROOTS = set()
LITE_MUST = set()

def build():
    items = load_urls()
    old_meta = None
    _mp = os.path.join(DATA, "meta.json")
    if os.path.exists(_mp):
        try:
            old_meta = json.load(open(_mp, encoding="utf-8"))
        except Exception:
            old_meta = None
    allow_set, allow_wild = set(), []
    for num in ("02", "07"):
        name = items.get(num, (str(num),))[0]
        p = os.path.join(RAW, f"{num}_{name}.txt")
        if not os.path.exists(p):
            continue
        for line in open(p, encoding="utf-8", errors="ignore"):
            s = line.strip()
            if not s or s.startswith(("!", "#")) or "##" in s or not s.startswith("@@"):
                continue
            core = s[2:].replace("‖", "||")
            m = re_hosts.match(core)
            if m:
                for raw_d in m.group(1).split():
                    d = norm(raw_d)
                    if valid(d): allow_set.add(d)
                continue
            if core.startswith("||"):
                c = core[2:].split("^")[0].split("/")[0]
                if "*" in c: allow_wild.append(s)
                else:
                    d = norm(c)
                    if valid(d): allow_set.add(d)

    # 剔除广告/统计类顶级父域的放行，避免旗下广告子域被整片放过
    allow_set -= ALLOW_BAD_ROOTS
    allow_set -= AD_FORCE  # 广告强制域不得被源白名单放过

    def has_allowed_parent(d):
        parts = d.split(".")
        for i in range(1, len(parts) - 1):
            if ".".join(parts[i:]) in allow_set:
                return True
        return False

    cand = {}          # d -> (outfmt, cat)
    # 内存优化：源用位掩码(int)记录，41 个源 = 41 位，每域名一个 int 而非一个 set。
    # 1134 万条 trli 域名下，set 会吃 2-3GB 直接撑爆 8GB cgroup；int 仅 ~28B/个。
    def bit(n): return 1 << int(n)
    src_mask = {}      # d -> 收录它的源位掩码
    src_of = {}        # d -> 价值最优的源编号（精简版按此排价值）
    LITE_EXCLUDE_MASK = sum(bit(n) for n in LITE_EXCLUDE)
    # 每个源编号对应的价值，用于 refresh 时按位取最优。
    # 注意 LITE_VALUE 的键是字符串（"01"），src_of 必须存字符串编号，
    # 否则 LITE_VALUE.get(int, 3) 永远命中不了、全部退回默认值 3，价值排序失效。
    NUM_VALUE = [(int(n), n, LITE_VALUE.get(n, 3)) for n in sorted(items)]  # (int编号, 字符串编号, 价值)
    per_src = {}
    def add(d, outfmt, cat, num):
        m = bit(num)
        src_mask[d] = src_mask.get(d, 0) | m
        # 整域误伤保护：剔除 CDN 根域 + 国民级App主域的粗暴整域拦截
        # (旗下具体广告子域不受影响，仍正常收录)
        if d in BLOCK_OVERBLOCK_ROOTS:
            return False
        if d in cand or d in allow_set or has_allowed_parent(d):
            return False
        cand[d] = (outfmt, cat)
        src_of[d] = num
        return True
    def refresh_src_of():
        # 每个域名取「收录它的源里价值最小」的那个，供精简版排序；按位扫描避免存 set
        for d, mask in src_mask.items():
            if d not in cand:
                continue
            best, bestv = None, 99
            for n_int, n_str, v in NUM_VALUE:
                if (mask >> n_int) & 1 and v < bestv:
                    best, bestv = n_str, v   # 存字符串编号，与 LITE_VALUE 键类型一致
                    if bestv == 0:
                        break
            if best is not None:
                src_of[d] = best

    for num in ORDER + [n for n in sorted(items) if n not in ORDER and n not in SKIP_NUMS]:
        if num in SKIP_NUMS or num not in items:
            continue
        name = items[num][0]
        p = os.path.join(RAW, f"{num}_{name}.txt")
        if not os.path.exists(p):
            per_src[num] = 0
            continue
        added = 0
        with open(p, encoding="utf-8", errors="ignore") as fh:
            for line in fh:
                s = line.strip()
                if not s or s.startswith(("!", "#", "[")) or "##" in s:
                    continue
                body = s.replace("‖", "||")
                if body.startswith("@@"):
                    continue
                cat = CAT.get(num, "其他")
                m = re_hosts.match(body)
                if m:
                    for raw_d in m.group(1).split():
                        d = norm(raw_d)
                        if d in SKIP_DOM or not valid(d):
                            continue
                        if add(d, f"0.0.0.0 {d}", cat, num): added += 1
                    continue
                if body.startswith("||"):
                    core = body[2:]
                    if "$" in core or "/" in core or "*" in core:
                        continue
                    d = norm(core.split("^")[0].split("$")[0].split("/")[0])
                    if valid(d) and add(d, f"||{d}^", cat, num): added += 1
                    continue
                # 41 trli-Pro 用单竖线 |域名^ 格式（AdGuard Home 风格）
                if body.startswith("|") and body.endswith("^"):
                    core = body[1:-1]
                    if "$" in core or "/" in core or "*" in core:
                        continue
                    d = norm(core)
                    if valid(d) and add(d, f"||{d}^", cat, num): added += 1
                    continue
                d = norm(body)
                if valid(d) and add(d, f"0.0.0.0 {d}", cat, num): added += 1
        per_src[num] = added

    refresh_src_of()   # 重算每个域名的最优价值来源
    # src_mask 用完即弃：1147万条 × int 约占 400MB，及时释放降低峰值
    src_mask.clear(); del src_mask; gc.collect()

    net_domains = {d for d, (v, _) in cand.items() if v.startswith("||")}
    removed = 0
    for d in list(cand):
        if not cand[d][0].startswith("0.0.0.0 "):
            continue
        parts = d.split(".")
        for i in range(1, len(parts)):
            if ".".join(parts[i:]) in net_domains:
                del cand[d]; removed += 1; break

    _have = set(cand)
    for _d in sorted(AD_FORCE):
        if _d not in _have:
            cand[_d] = (f"||{_d}^", "广告")
    final_items = list(cand.items())
    final_rules = sorted(v for d, (v, _) in final_items)
    cat_count = {}
    for d, (v, c) in final_items:
        cat_count[c] = cat_count.get(c, 0) + 1

    # 精简版：纯拦截 LITE_TOTAL 条（不含白名单）。
    # 一律按价值过滤，不按类别做硬剔除：
    # LITE_MUST（酷安/微信/抖音等主流 App 广告、主流统计追踪域）置顶；
    # 其余按 LITE_VALUE 分级：1 必用（国内广告/设备原生/隐私）> 2 安全 > 3 补充（含赌博）。
    # 类别只作标注，不参与筛选；赌博源价值3，与威胁情报/综合hosts同级，按价值自然参与。
    # 成人内容无独立源订阅，天然不拦截。
    # 按价值分桶取（等价全量排序后取前 N，但避免一次对千万条做 sorted，显著降内存）
    n_allow = len(allow_set) + len(allow_wild)
    lite_buckets = {}
    for kv in final_items:
        lvl = 0 if kv[0] in LITE_MUST else LITE_VALUE.get(src_of.get(kv[0]), 3)
        lite_buckets.setdefault(lvl, []).append(kv)
    lite_items = []
    for lvl in sorted(lite_buckets):
        lite_items.extend(lite_buckets[lvl])
        if len(lite_items) >= LITE_TOTAL:
            break
    del lite_buckets; gc.collect()
    lite_items = lite_items[:LITE_TOTAL]
    # 强制补充拦截：置顶加入，尾部等量移除，总数保持 LITE_TOTAL 不变
    force_list = sorted(FORCE_BLOCK)
    force_set = set(force_list)
    base_lite = sorted(v for d, (v, _) in lite_items if v not in force_set)
    lite_rules = force_list + base_lite
    lite_rules = lite_rules[:LITE_TOTAL]   # 尾部被挤掉等量条数，总数恒定
    lite_cat = {}
    for d, (v, c) in lite_items:
        lite_cat[c] = lite_cat.get(c, 0) + 1

    # 轻量档 50 万：复用同一价值队列的前 50 万条（价值最高），
    # 同样把 FORCE_BLOCK 54 条置顶并尾部等量移除，总数恒定 50 万。
    # lite_items 已按价值分级排序，取前 50 万即高价值优先；不含白名单。
    items_500k = lite_items[:LITE_500K_TOTAL]
    base_500k = sorted(v for d, (v, _) in items_500k if v not in force_set)
    lite_500k_rules = force_list + base_500k
    lite_500k_rules = lite_500k_rules[:LITE_500K_TOTAL]

    ts = time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime())
    # 全量版纯拦截：不再内置白名单，白名单由独立的 allow.txt 提供，
    # 订阅时需与 rules.txt 同时导入（AGH 中 allow.txt 优先级最高）。
    rule_text = (f"! 全量订阅规则 | 更新于 {ts}\n"
                 f"! 纯拦截 {len(final_rules):,} 条 | 不含白名单，请同时订阅 allow.txt\n"
                 + "! " + "=" * 58 + "\n\n" + "\n".join(final_rules) + "\n")
    allow_text = (f"! 放行白名单 | 需与全量版 rules.txt 同时订阅，优先级最高\n"
                  f"! 纯域名 {len(allow_set)} + 通配符 {len(allow_wild)}\n"
                  + "! " + "=" * 58 + "\n\n"
                  + "\n".join(f"@@||{d}^" for d in sorted(allow_set)) + "\n"
                  + "\n".join(sorted(allow_wild)) + "\n")
    lite_text = (f"! 精简版订阅规则 | 更新于 {ts}\n"
                 f"! 纯拦截 {len(lite_rules):,} 条 | 不含白名单 | 高价值优先\n"
                 + "! " + "=" * 58 + "\n\n" + "\n".join(lite_rules) + "\n")
    lite_500k_text = (f"! 轻量版订阅规则（50万）| 更新于 {ts}\n"
                 f"! 纯拦截 {len(lite_500k_rules):,} 条 | 不含白名单 | 价值队列前50万+强制拦截\n"
                 + "! " + "=" * 58 + "\n\n" + "\n".join(lite_500k_rules) + "\n")
    atomic_write(os.path.join(DATA, "rules.txt"), rule_text)
    atomic_write(os.path.join(DATA, "rules-lite.txt"), lite_text)
    atomic_write(os.path.join(DATA, "rules-lite-500k.txt"), lite_500k_text)
    atomic_write(os.path.join(DATA, "allow.txt"), allow_text)
    meta = {"updated_at": ts, "updated_ts": int(time.time()), "total": len(final_rules),
            "lite_total": len(lite_rules), "lite_allow": 0,
            "lite_sum": len(lite_rules), "lite_cat": lite_cat,
            "lite_500k_total": len(lite_500k_rules),
            "allow": len(allow_set) + len(allow_wild), "removed_sub": removed,
            "cat": cat_count, "per_src": per_src}
    atomic_write(os.path.join(DATA, "meta.json"), json.dumps(meta, ensure_ascii=False, indent=2))
    write_change(meta, old_meta, items)
    return meta

if __name__ == "__main__":
    t0 = time.time()
    fetch_res, items = fetch_all()
    ok = sum(1 for n, s, b in fetch_res if s)
    for num in SPECIAL_NUMS:
        name = items.get(num, (str(num),))[0]
        print(f"  [{num}] {name} 转换 {convert_special(num, name)} 条", flush=True)
    meta = build()
    print(f"更新完成: 源 {ok}/{len(fetch_res)} 成功, 规则 {meta['total']:,}, 耗时 {time.time()-t0:.0f}s", flush=True)
