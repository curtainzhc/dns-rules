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
import os, re, json, time, gc, sys, hashlib, urllib.request, concurrent.futures

BASE = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(BASE, "data", "raw")
DATA = os.path.join(BASE, "data")
TARGET = None          # None = 不裁剪，输出全部去重规则
BUILD_TO = None
LITE_TOTAL = 7500000   # 精简版纯拦截条数（项目与服务器统一档：750 万，压测为稳定上限）
LITE_500K_TOTAL = 500000  # 轻量档：50 万条，供低配设备/只想拦主流广告的场景订阅（价值队列前 50 万）
LITE_200K_TOTAL = 200000  # 超轻量档：20 万条，供更低配设备/只想拦主流广告的场景订阅（价值队列前 20 万）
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
    # 2026-12-12 审计：白名单源把国家级公共后缀与营销云根域写成 @@ 放行，
    # 导致旗下整片子域规则被"白名单优先"丢弃（实测 co.kr 一个就丢 4,224 条）。
    # 国家级后缀绝不能被单个白名单条目整体放行。
    "co.kr","exacttarget.com","qualtrics.com",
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

def _head_meta(url, timeout=25):
    """HEAD 取 Content-Length / Last-Modified，失败返回 (None, None)。

    存在的意义：大源站每次发布都会改文件体积，任何把 total 写死在代码里的做法
    都会在源站一更新后永久下载失败（2026-12-05 → 12-11 的 41 源事故就是这么来的：
    total 写死 258925616，源站实际 250778148，最后一片永远超界，6 天没更新）。
    """
    try:
        req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            cl = resp.headers.get("Content-Length")
            lm = resp.headers.get("Last-Modified") or ""
            return (int(cl) if cl and str(cl).isdigit() else None), lm
    except Exception:
        return None, None

def fetch_large_range(url, out, total, parts=24, workers=12, timeout=120):
    """大文件 Range 并行分片下载：先写 .part，全片成功才原子替换。

    关键约束（勿改）：绝不能先 open(out,'wb') 清空再下。
    一旦某片失败，旧缓存会被留成半截零字节文件，下轮"沿用旧缓存"就把垃圾当规则用。
    改为临时文件 + os.replace，失败等于什么都没发生。
    """
    tmp = out + ".part"
    try:
        with open(tmp, "wb") as f:
            f.truncate(total)
    except Exception:
        return False
    size = total // parts
    def get(i):
        s = i * size
        e = total - 1 if i == parts - 1 else (i + 1) * size - 1
        for _ in range(3):
            try:
                req = urllib.request.Request(url, headers={"Range": f"bytes={s}-{e}", "User-Agent": "Mozilla/5.0"})
                with urllib.request.urlopen(req, timeout=timeout) as resp:
                    buf = resp.read()
                if len(buf) == e - s + 1:
                    with open(tmp, "r+b") as f:
                        f.seek(s); f.write(buf)
                    return True
            except Exception:
                pass
        return False
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as ex:
        ok = sum(1 for r in ex.map(get, range(parts)) if r)
    if ok == parts and os.path.getsize(tmp) == total:
        os.replace(tmp, out)          # 原子替换，到这一刻旧缓存才被覆盖
        return True
    try:
        os.remove(tmp)
    except OSError:
        pass
    return False

def fetch_one(num, name, url):
    """拉取单源：直连与代理候选并行竞速，谁先成功用谁；全失败则沿用旧缓存。"""
    out = os.path.join(RAW, f"{num}_{name}.txt")
    # 41 trli-Pro 是 240MB+ 超大文件，走 Range 分片下载
    if num == "41":
        # 体积与时间戳必须现取，不许写死（写死=源站一更新就永久失败）
        total, lastmod, src = None, "", ""
        for cand in (url, "https://gh-proxy.com/" + url, "https://ghfast.top/" + url):
            t, lm = _head_meta(cand)
            if t and t > 10_000_000:
                total, lastmod, src = t, lm, cand
                break
        if not total:
            if os.path.exists(out) and os.path.getsize(out) > 0:
                return num, False, -os.path.getsize(out)
            return num, False, 0
        # 版本戳一致就直接跳过：缓存恢复后，源站没更新时这里 2 秒结束，不再重下 240MB
        stamp = f"{total}|{lastmod}"
        meta_p = os.path.join(RAW, "41.version")
        if (os.path.exists(out) and os.path.getsize(out) == total
                and os.path.exists(meta_p)
                and open(meta_p, encoding="utf-8").read().strip() == stamp):
            return num, True, total
        if fetch_large_range(src, out, total):
            with open(meta_p, "w", encoding="utf-8") as f:
                f.write(stamp)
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

def compute_input_fingerprint():
    """计算本轮「输入」指纹：所有源文件内容 + 脚本自身 + 源清单。
    三者任一变化都会让指纹改变 → 触发重新生成。
    - 源内容变化：上游规则更新了，必须重新生成
    - 脚本自身变化：改了误杀放行/拦截等配置，必须重新生成
    - urls.txt 变化：增删了规则源，必须重新生成
    只有三者都没变，才认为是「无变化」可跳过。"""
    h = hashlib.sha256()
    # 源文件内容（按文件名排序，保证稳定）
    for fn in sorted(os.listdir(RAW)):
        p = os.path.join(RAW, fn)
        if not os.path.isfile(p):
            continue
        h.update(fn.encode("utf-8"))
        with open(p, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
    # 脚本自身（配置改动）
    with open(os.path.abspath(__file__), "rb") as f:
        h.update(f.read())
    # 源清单（增删源）
    urls_p = os.path.join(BASE, "urls.txt")
    if os.path.exists(urls_p):
        with open(urls_p, "rb") as f:
            h.update(f.read())
    return h.hexdigest()

STATE_PATH = os.path.join(DATA, "sync-state.json")

def load_state():
    try:
        with open(STATE_PATH, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}

def save_state(fp):
    st = load_state()
    st["fingerprint"] = fp
    st["last_build_ts"] = int(time.time())
    atomic_write(STATE_PATH, json.dumps(st, ensure_ascii=False, indent=2))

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
def valid(d):
    # 2026-12-11 审计修复：纯 IPv4（如 1.0.218.230）不是域名，AGH 无法按 hosts 规则加载。
    # 原实现会把它当域名收进产物（750 万档实测 937 条无效规则，白占配额）。
    if re.fullmatch(r'[0-9.]+', d):
        return False
    return "." in d and "*" not in d and re_clean.match(d) is not None

def atomic_write(path, content):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(content)
    os.replace(tmp, path)

def atomic_write_stream(path, header, lines):
    """流式写：header + 逐行 lines。避免 join 出 276MB 大字符串再复制一份。
    8GB cgroup 下，原 join 写法峰值 6.8GB 再加复制会直接 OOM（exit 137）。"""
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(header)
        for line in lines:
            f.write(line)
            f.write("\n")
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

    # 每轮更新详情用中文写到 更新记录.txt（一次更新一段人话，永久保留，不被覆盖）。
    # change.json 仍只放最近一轮，供站点/脚本消费；这里单独成档，方便人直接看。
    hist_path = os.path.join(DATA, "更新记录.txt")

    def _cn_num(n):
        return f"{n:,}"

    def _cn_delta(n):
        if n > 0:
            return f"增加 {_cn_num(n)} 条"
        if n < 0:
            return f"减少 {_cn_num(-n)} 条"
        return "无变化"

    # 组装这一轮的中文描述
    lines = []
    lines.append(f"【{change['time']} {event}更新】")
    lines.append(
        f"全量规则 {_cn_num(change['total']['new'])} 条，较上次{_cn_delta(change['total']['delta'])}；"
        f"精简版 {_cn_num(change['lite']['new'])} 条，{_cn_delta(change['lite']['delta'])}；"
        f"放行白名单 {_cn_num(change['allow']['new'])} 条，{_cn_delta(change['allow']['delta'])}。"
    )
    if src_changed:
        top = src_changed[:8]
        parts = [f"{s['name']}{_cn_delta(s['delta'])}" for s in top]
        txt = "、".join(parts)
        more = f"，另有 {len(src_changed) - len(top)} 个源小幅变动" if len(src_changed) > len(top) else ""
        lines.append(f"本次 {len(src_changed)} 个规则源有变化：{txt}{more}。")
    else:
        lines.append("本次各规则源均无变化。")
    block = "\n".join(lines)

    existing = ""
    if os.path.exists(hist_path):
        try:
            with open(hist_path, "r", encoding="utf-8") as _f:
                existing = _f.read()
        except Exception:
            existing = ""
    # 幂等：同一轮（开头标题一致）重跑则整段替换，不重复添加。
    header = lines[0]
    blocks = [b for b in existing.split("\n\n") if b.strip()]
    replaced = False
    for i, b in enumerate(blocks):
        if b.splitlines() and b.splitlines()[0] == header:
            blocks[i] = block
            replaced = True
            break
    if not replaced:
        blocks.append(block)
    # 时间新的排前面（按标题时间降序，与文件现有顺序无关，避免重跑时反复翻转）
    blocks.sort(key=lambda b: b.splitlines()[0], reverse=True)
    with open(hist_path, "w", encoding="utf-8") as _f:
        _f.write("\n\n".join(blocks) + "\n")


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
    # 2026-12-14 18:22 用户反馈爱奇艺 App 影片详情页横幅广告（途游斗地主）未拦截：
    # 爱奇艺广告平台 Cupid 系列域被源收录（cupid/ t7z.cupid/ msga.cupid/ api.cupid
    # / c.uaa.iqiyi / ad.m.iqiyi 等），但精简版按价值裁剪时整族被淘汰，线上 750 万
    # 规则里一条都没有。强制置顶保进精简版；均为纯广告/追踪端点，不含播放与会员业务。
    "cupid.iqiyi.com", "cupid.qiyi.com", "c.uaa.iqiyi.com",
    "ad.iqiyi.com", "ads.game.iqiyi.com",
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
    # 2026-12-11 实测漏拦：拼多多广告投放域。父域 pinduoduo.com 在源白名单里，
    # 子域 ads.pinduoduo.com 被父域连带放行（服务器实测返回 121.5.84.15）。
    # 只加这一条精确子域：拼多多购物/支付/物流主域全部照常放行，不受影响。
    "ads.pinduoduo.com",
    # 2026-12-17 补强：京东 App 风控上报/推送通道。下午 querylog 与实时 check_host
    # 状态不一致，其中三条当前为 NotFilteredNotFound(未拦)。均为纯后台风控上报域，
    # 不含京东购物/支付/商品图业务，置顶强制拦截确保稳定生效。
    "anti-sdk-report.m.jd.com", "blackhole.m.jd.com", "jpushsc.m.jd.com",
}
# ===== 用户反馈「误杀」专用放行清单（最高优先级）=====
# 误杀 = 正常网站被误拦 → 往这里加域名，规则生成时强制放行。
# 与 AD_FORCE（漏拦 → 强制拦截）方向相反，千万别加反。
# 加入这里的域：
#   1) 不进入任何拦截输出（全量 / 750万 / 50万 / 20万）
#   2) 写入 allow.txt，全量+白名单订阅者同样放行
#   3) 若同时出现在 AD_FORCE 中，以此清单为准（放行优先）
# 例：USER_ALLOW = {"example.com", "static.example.com"}
# 2026-12-11 用户反馈高德地图误杀（App 报「设备网络不畅」「没有合适的方案」）：
#   restapi.amap.com   高德路线规划/POI 核心 API
#   restsdk.amap.com   高德 SDK 接口
#   store.is.autonavi.com  应用分发
# 这 3 个被源02/17 明确按业务域 @@ 放行，但被自动扫描误判为「白名单污染」
# 补进了拦截清单（BAD_ALLOW_CONFLICT），导致路线规划全废。
# 仅放行这 3 个精确域，绝不放 amap.com 父域：
#   optimus-ads / logs / adashx / adiu 等广告统计子域继续拦截。
USER_ALLOW = {"restapi.amap.com", "restsdk.amap.com", "store.is.autonavi.com"}
# 2026-12-13 19:27 用户反馈彩云天气「降雨云图」加载不出来（两个精确功能域被误拦）：
#   gather.colorfulclouds.net     彩云天气降雨云图数据聚合接口（真实 A 180.184.81.87）
#   meteorology.caiyuncdn.com     降雨云图气象切片 CDN（CNAME 到 *.w.kunluncan.com，
#                                 拦截发生在查询域名层，非 CNAME 目标连坐）
# 线上 DoT 实测两域均返回 0.0.0.0；本地源：meteorology 由 01天影ADS/14_HG 两源以
# ||meteorology.caiyuncdn.com^ 精确收录，gather 由线上近期源新增精确规则拦截。
# 根域 colorfulclouds.net / caiyuncdn.com 实测均正常，属精确域误杀，只放这两个精确子域，
# 不放父域，旗下广告/统计子域规则照常保留。
USER_ALLOW |= {"gather.colorfulclouds.net", "meteorology.caiyuncdn.com"}
# 2026-12-14 15:46 用户反馈 iOS 国际版 bilibili 视频详情页「简介和评论区加载很久」：
# grpc.biliapi.net 是 B 站国际版 gRPC 接口（简介/评论数据）。天影白名单源已 @@ 放行，
# 但本文件 _ABR_RESTORE_TXT 把它当广告父域剔除，导致天影拦截源 ||biliapi.net^ 整域生效。
# 客户端实测 427 次请求被拦，用户加白后秒加载。精确放行单条，biliapi.net 其余广告子域照常拦。
USER_ALLOW |= {"grpc.biliapi.net"}
# 2026-12-16 12:32 用户反馈微信群二维码扫码后「网络出错」。querylog 实测：
# minorshort.weixin.qq.com（微信短链，群邀请跳转）、support.weixin.qq.com 被拦返回 0.0.0.0，
# 带地区前缀的 sz/shminorshort 此前已放行，唯独裸域漏掉。GOODBYEADS/666rules 拦截源收录，
# 天影/GOODBYEADS 白名单源本已 @@ 放行但被拦截源压过。均为微信官方精确子域，只放这两条，
# 不碰 weixin.qq.com 父域，其余广告子域照常拦。
USER_ALLOW |= {"minorshort.weixin.qq.com", "support.weixin.qq.com"}
# 2026-12-11 审计修复：此处原为 `=`，把第 75 行 41 条 HttpDNS 强制拦截整体覆盖，
# 使"App 用 HttpDNS 绕过 DNS 层"的兜底失效（当前这些域靠源收录仍在产物里，
# 但源一旦移除就会静默漏拦）。改为 |= 并集，41 条 HttpDNS + AD_FORCE 派生域全部置顶。
FORCE_BLOCK |= {f"||{d}^" for d in AD_FORCE - USER_ALLOW}
# 2026-12-10 17:48 实测误伤（本轮唯一人工剔除项，其余仍全部清空）：
#   akadns.net —— Akamai CDN 调度根域，广告源收录为 ||akadns.net^。
#     Apple 大量域名（bag/fpinit/play/init/librarydaap.itunes.apple.com、
#     s.mzstatic.com、amp-api.music.apple.com 等）CNAME 到 *.akadns.net，
#     AGH 按 CNAME 目标命中黑名单 → 90 分钟内连带拦截 Apple 域名 536 次，
#     表现为 Apple Music、播客「一直转圈、加载不出来、不报错」。
#     只剔整域规则，旗下 ad 类 CNAME 子域仍保留。
#   ocsp.digicert.com / ocsp.edge.digicert.com —— DigiCert 证书吊销检查（OCSP），
#     被拦后 iOS TLS 握手卡在证书校验，同样表现为请求挂起。
# 2026-12-11 审计修复：此处原为 `=`，把上面 45 条整域保护整体覆盖成 30 条，
# 导致以下保护全部失效、下一轮生成必复发误杀：
#   turing.captcha.qcloud.com / ins-*.ias.tencent-cloud.net（腾讯验证码，历史真实故障）
#   newloc.map.n.shifen.com（百度地图定位）、msv6.wosms.cn（联通一键登录）
#   com.w.kunluncan.com（Apple ID CDN）、odin-signals.apple.com（Apple 诊断）
# 改为 |= 合并：两处清单取并集，后续新增只增不减。
BLOCK_OVERBLOCK_ROOTS |= {
    # 2026-12-12 审计：co.kr 是韩国国家级公共后缀，exacttarget/qualtrics 是
    # 营销云/问卷平台的公司根域。它们必须同时做两件事：
    #   1) 进 ALLOW_BAD_ROOTS —— 不能整片放行（否则旗下广告子域规则全被丢弃）
    #   2) 进本清单 —— 不能整域拦截（||co.kr^ 会让所有韩国站点无法解析）
    # 两边都做，才能只保留具体子域规则、放行正常站点。缺一边都会出事。
    "co.kr",
    "exacttarget.com",
    "qualtrics.com",
    "akadns.net",
    "ocsp.digicert.com",
    "ocsp.edge.digicert.com",
    # 2026-12-12 实测补充：mob.com 整域规则（11 个源收录 ||mob.com^）。
    # MobTech 主业是短信验证（code.sms.mob.com / sdkapi.sms.mob.com）与 ShareSDK，
    # 整域拦截会让接入方的短信验证码收不到。只剔整域规则，
    # ad.mob.com 等具体广告子域仍按各自规则拦截。
    "mob.com",
    # 2026-12-11 审计补充：证书吊销与 Apple 推送根域。
    # 源里有 ||ocsp.apple.com^ / ||push.apple.com^ 整域规则，拦了会导致
    # iOS/macOS TLS 握手卡在证书校验、iMessage/邮件/第三方推送延迟或收不到。
    # 目前仅靠源02白名单显式放行兜底，缺代码级保护，此处补上。
    "ocsp.apple.com",
    "push.apple.com",
    # 2026-12-11 高德地图误杀（App 报「设备网络不畅」「没有合适的方案」）：
    #   750 万规则里有一条 ||amap.com^，AdGuard 的 || 语法自动匹配所有子域，
    #   把 restapi.amap.com（路线规划/POI 核心 API）、m5.amap.com（地图瓦片）、
    #   www.amap.com、restsdk.amap.com、store.is.autonavi.com 全部连坐成 0.0.0.0。
    #   实证：随机子域 zzztest.restapi.amap.com 也返回 0.0.0.0，确认是整域通配规则。
    #   整域只剔这一条；optimus-ads / logs / adashx / adiu / cgicol 等广告统计子域继续拦截。
    #   注：本集合在「全量还原」时被清空重定义，此处恢复 amap.com（原始设计本就包含）。
    "amap.com",
    # 2026-12-11 高德/Apple 地图 CDN 误伤（store.is.autonavi.com 仍解析为 0.0.0.0）：
    #   store.is.autonavi.com → CNAME 到 jtrn.is.autonavi.com.gds.alibabadns.com，
    #   该 CNAME 目标被规则 ||jtrn.is.autonavi.com.gds.alibabadns.com^ 拦截。
    #   12-09 已修过一次（见 CHANGELOG），「全量还原」时被清掉，此处补回。
    #   该域是 Apple 地图 / 高德共用的 CDN 调度目标，拦截会导致地图类 App 数据加载异常。
    #   同类广告/统计子域（optimus-ads / logs / adashx 等）不受影响，继续拦截。
    "jtrn.is.autonavi.com.gds.alibabadns.com",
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
    # 2026-12-14 B 站国际版（bilibili.tv）视频详情页「简介/评论区加载很久」：
    # 天影拦截源收录 ||biliapi.net^ 整域规则，把 grpc.biliapi.net（gRPC 简介/评论接口）
    # 连坐拦截。客户端请求日志实测该域被拦 427 次，用户加白后秒加载。
    # 只剔整域规则；旗下精确子域规则（app / tracker / pcdn 等）继续保留拦截。
    "biliapi.net",
}
# ===== 2026-12-11 修复 ABR 被清空bug + 全改2338域 =====
# 原ABR含 qq.com/miui.com 等父域被"全量还原"段 =set() 清空，
# 旗下广告子域经 has_allowed_parent 整片放行（rmonitor/snowflake 漏拦真因）。
# 恢复父域剔除 + 白名单@@放行却多源拉黑的全改清单；已剔除支付/登录/实名/静态CDN核心域。
_ABR_RESTORE_TXT = """
112.2o7.net
163.com
2o7.net
ads-twitter.com
amazonaws.com
apple.com
baidu.com
bugsnag.com
bytedance.com
doubleclick.net
facebook.com
google-analytics.com
google.com
googleadservices.com
googlesyndication.com
hotjar.com
icloud.com
jd.com
linkedin.com
media.net
metrics.icloud.com
metrics.mzstatic.com
miui.com
mzstatic.com
pinterest.com
qq.com
reddit.com
redditmedia.com
s3.amazonaws.com
samsung.com
sogou.com
sohu.com
ssl.google-analytics.com
taobao.com
tiktok.com
twitter.com
weixin.qq.com
wp.com
yahoo.com
yandex.ru
youtube.com
"""
_CONFLICT_TXT = """
07c225f3.online
112.2o7.net
122.2o7.net
1337x.st
1sapp.com
2345.com
2mdn.net
2o7.net
360kuai.com
3975.com
3gimg.qq.com
3rdupgrade.pandora.xiaomi.com
40017.cn
4shared.com
4strokemedia.com
520click.com
5gvci.com
5w8.fun
79423.analytics.edgekey.net
8s8.eu
999d.com
a-ads.com
a-fds.youborafds01.com
a.alimama.cn
a.bf-ad.net
a.exosrv.com
a.klaviyo.com
a.magsrv.com
a.pemsrv.com
a.pub.network
a.realsrv.com
a.vdo.ai
a.visualrevenue.com
a0.app.xiaomi.com
a1.itc.cn
a1.mzstatic.com
aa.online-metrix.net
aax-eu.amazon-adsystem.com
aax-us-east.amazon-adsystem.com
aax.amazon-adsystem.com
ab.blogs.es
aboluowang.com
abt.nike.com
abt.s3.yandex.net
abtest.alibaba.com
abtest3-misc-lf.zijieapi.com
abtestvm.bytedance.com
ac.dun.163yun.com
acacdn.com
accaii.com
acceptable.a-ads.com
access1.tpns.tencent.com
accscdn.m.taobao.com
accscdn4public.m.taobao.com
acdn.adnxs.com
acgbenzi.com
acs.m.taobao.com
acs.youku.com
acs4baichuan.m.taobao.com
acs4public.m.taobao.com
acscdn.com
act.vip.iqiyi.com
action.metaffiliation.com
activity.browser.intl.miui.com
activity.tuiapple.com
ad-api-v01.uliza.jp
ad-cdn.bilgin.pro
ad-delivery.net
ad-doge.com
ad-emea.doubleclick.net
ad-log-upload.mihoyo.com
ad-maven.com
ad.10010.com
ad.12306.cn
ad.3.cn
ad.71i.de
ad.a-ads.com
ad.admitad.com
ad.adriver.ru
ad.adverticum.net
ad.altervista.org
ad.amgdgt.com
ad.atdmt.com
ad.atown.jp
ad.cityu.edu.hk
ad.crwdcntrl.net
ad.de.doubleclick.net
ad.doubleclick.net
ad.ettoday.net
ad.linksynergy.com
ad.lkqd.net
ad.mail.ru
ad.mcloud.139.com
ad.ourgame.com
ad.plus
ad.smartmediarep.com
ad.thsi.cn
ad13.adfarm1.adition.com
ad3.adfarm1.adition.com
ad4.on.cc
ad4m.at
adap.tv
adash-emas.cn-hangzhou.aliyuncs.com
adashx.m.taobao.com
adashx.ut.dingtalk.com
adbeat.com
adblockanalytics.com
adconsole.ch
addthis.com
adengine.rt.ru
adfurikun.jp
adjust.com
adligature.com
adm.10jqka.com.cn
adm.fwmrm.net
adm.shinobi.jp
admedia.com
admin.dable.io
admob.google.com
adnade.net
adnet.pravda.com
adnet.qq.com
adnxs.com
adnz.co
ado.delfi.ee
adobe.tt.omtrdc.net
adobedc.demdex.net
adobedtm.com
adobetag.com
adocean.pl
adoto.net
adroll.com
ads-api.twitter.com
ads-static.conde.digital
ads-twitter.com
ads.95516.com
ads.adthrive.com
ads.aiir.net
ads.api.24ur.si
ads.ayads.co
ads.burdadigital.cz
ads.cdn.tvb.com
ads.colombiaonline.com
ads.creative-serving.com
ads.delfi.lv
ads.dygdigital.com
ads.exoclick.com
ads.farakav.com
ads.google.com
ads.host-cdn.net
ads.imprezzer.com
ads.juicyads.com
ads.microsoft.com
ads.midwayusa.com
ads.mxhnkn.pro
ads.nextday.media
ads.openai.com
ads.pinterest.com
ads.privacy.qq.com
ads.programattik.com
ads.projectagoraservices.com
ads.pubmatic.com
ads.reddit.com
ads.roblox.com
ads.rubiconproject.com
ads.sber.ru
ads.snapchat.com
ads.spotify.com
ads.taboola.com
ads.themoneytizer.com
ads.tiktok.com
ads.twitter.com
ads.viralize.tv
ads.vk.com
ads.x.com
ads.yandex.com
ads.youtube.com
ads.zw.pl
ads2.contentabc.com
ads2.opensubtitles.org
adsafeprotected.com
adsales.snidigital.com
adsatt.espn.starwave.com
adsco.re
adsdk.microsoft.com
adserver.pandora.com
adserver.rhombusads.com
adserver.skiresort-service.com
adservice.google.com
adservice.google.com.tr
adservice.google.pl
adserving.unibet.com
adshnk.com
adshostnet.com
adshrink.it
adsninja.ca
adspirit.de
adspremium.it
adstats.tencentmusic.com
adsterra.com
adswizz.com
adtech.de
adtng.com
adtraction.com
adv.ccb.com
adv.sec.miui.com
adv.wp.pl
adv.yandex.com
adv.yandex.ru
advert.vg.no
advertisement.vg.no
advertising.aol.com
advertising.yahoo.com
adverts.1foo.com
advertserve.com
adwords.google.com
adworkmedia.com
adx.adform.net
adx.yiche.com
aegis.qq.com
aeventlog.beacon.qq.com
aff.bstatic.com
affluentarmyequator.com
affyun.com
afi-b.com
ag.innovid.com
aider-res.meizu.com
aii.sh
aipebel.com
airfind.com
ak.sail-horizon.com
aka-cdn.adtechus.com
ali2.a.yximgs.com
alimama.com
alissl.ucdl.pp.uc.cn
alkalimetricsink-pa.clients6.google.com
allcdn.china.qiniu.qnydns.com
allmath.com
als.baidu.com
alwingulla.com
amazon-adsystem.com
amazoncustomerservice.d2.sc.omtrdc.net
amdc.m.taobao.com
amdcopen.m.taobao.com
amenrecorder.com
amplitude.com
an.facebook.com
an.yandex.ru
analysis.chatglm.cn
analysys.cn
analytics-sdk.yle.fi
analytics-static.ugc.bazaarvoice.com
analytics.163.com
analytics.amplitude.com
analytics.analytics-egain.com
analytics.cibc.com
analytics.digitalpfizer.com
analytics.disneyinternational.com
analytics.edgekey.net
analytics.freetubeapp.io
analytics.google.com
analytics.prensaiberica.es
analytics.tiktok.com
analytics.twitter.com
analytics.yinxiang.com
android.bugly.qq.com
android.clients.google.com
android.googleapis.com
androidadult.com
androiddownload.net
aniview.com
anquan.org
anymind360.com
anythinktech.com
apd-pcdnwxnat.teg.tencent-cloud.net
apd-pcdnwxstat.teg.tencent-cloud.net
api-cn.cdo.heytapmobi.com
api-e189.21cn.com
api-game.meizu.com
api-js.datadome.co
api-push.meizu.com
api-shoulei-ssl.xunlei.com
api-unionid.meituan.com
api.ads.tvb.com
api.airpush.com
api.amplitude.com
api.chartbeat.com
api.comm.miui.com
api.cxense.com
api.developer.xiaomi.com
api.device.xiaomi.net
api.fw.tv
api.g.micloud.xiaomi.net
api.ipinfodb.com
api.iplay.163.com
api.jr.mi.com
api.karte.io
api.kingdata.ksyun.com
api.kuaishouzt.com
api.kwaizt.com
api.lab.amplitude.com
api.micloud.xiaomi.net
api.mindbox.ru
api.open.uc.cn
api.sec.intl.miui.com
api.sec.miui.com
api.smoot.apple.com
api.sprig.com
api.taboola.com
api.ts.feedback.qy.net
api.tuisong.baidu.com
api.tv.sohu.com
api.union.vip.com
api.useinsider.com
api.xmpush.global.xiaomi.com
api.xmpush.xiaomi.com
api2.branch.io
api4.tuisong.baidu.com
api5-normal-lq.toutiaoapi.com
apis.google.com
apiservices.krxd.net
apiwz.midukanshu.com
apmebf.com
apmplus.volces.com
app-api.smzdm.com
app-measurement.com
app-sjf.marketo.com
app.adjust.com
app.adjust.io
app.adjust.net.in
app.appsflyer.com
app.chat.xiaomi.net
app.medyanetads.com
app.xiaomi.com
appapi.inspsearchapi.com
appcenter.ms
appcfg.v.qq.com
appcloud.zhihu.com
appcloud2.zhihu.com
appconf.heytapdownload.com
appdownload.alicdn.com
appdynamics.com
appex-rf.msn.com
appldnld.apple.com
applog.lc.quark.cn
appmetrica.yandex.com
appnee.com
appspot.com
appstore.pandora.xiaomi.com
appsupport.qq.com
appupdates.189.cn
apv-launcher.minute.ly
as.inbox.com
as.sourceforge.net
as.weixin.qq.com
asadcdn.com
ashrafidoria.com
asia-cota.vivoglobal.com
asia-st-exappupgrade.vivoglobal.com
asia-timesync.vivoglobal.com
asset.pagefair.com
assets-jpcust.jwpsrv.com
assets.bilsyndication.com
assets.connatix.com
assets.customer.io
assets.msn.cn
assets.revcontent.com
assets.vlitag.com
assets1.gio.com.au
assetsconfigcdn.org
assoc-amazon.com
astonishlandmassnervy.com
astrategy.beacon.qq.com
at.adtech.redventures.io
at.umeng.com
at.vodafone.de
atanx.alicdn.com
atdmt.com
aticdn.net
attservicesinc.tt.omtrdc.net
audid-api-sg.taobao.com
audid-api.taobao.com
audience.io
authedmine.com
autocomplete.clearbit.com
awaps.yandex.net
aweme.snssdk.com
awempire.com
awin1.com
ay.delivery
az416426.vo.msecnd.net
b.bdstatic.com
b.scorecardresearch.com
b1-data.ads.heytapmobi.com
b90.yahoo.co.jp
b92.yahoo.co.jp
baikebcs.bdimg.com
baixing.com
bam.nr-data.net
banner-hiroba.com
bannersnack.com
bapi.adsafeprotected.com
bat.bing.com
bbcdn.go.eu.bbelements.com
bbs-static.miyoushe.com
bc.marfeelcache.com
bc.vc
bce.baidu.com
bdash-cloud.com
bea4.v.fwmrm.net
beacon-api.aliyuncs.com
beacon.cdn.qq.com
beian.miit.gov.cn
belgium.wolterskluwer.com
bestcripto.xyz
bestlistofporn.com
bet365.com
betaprofiles.com
bid.g.doubleclick.net
bidder.criteo.com
biddr.brealtime.com
bigcrunch.com
biggestplayer.cachefly.net
bilder-a.akamaihd.net
bit.ly
bitly.com
bitsumactivationserver.com
biv.gazeta.pl
bj.bcebos.com
bjfesdk.douyucdn.cn
blockadblock.com
blueconic.net
bluehost.com
bluekai.com
bnc.lt
boobausauhipsa.net
bootcdn.net
bootcss.com
bordeaux.futurecdn.net
bossaudioandcomic-1252317822.image.myqcloud.com
brfiles.com
browser-intake-datadoghq.com
browser-intake-datadoghq.eu
browser.covatic.io
browser.events.data.microsoft.com
browser.events.data.msn.com
browser.pipe.aria.microsoft.com
browser.sentry-cdn.com
bs.nakanohito.jp
bs.serving-sys.com
bsync3-normal.zijieapi.com
btg.mtvnservices.com
btloader.com
bts-la.ucweb.com
bucket-ynote-online-cdn.note.youdao.com
bugsnag.com
businessclick.ch
buysellads.net
bvr.ast.snva.jp
c.ad6media.fr
c.adsco.re
c.amazon-adsystem.com
c.betrad.com
c.duomai.com
c.evidon.com
c.fa.jd.com
c.gdt.qq.com
c.gj.qq.com
c.lytics.io
c.mipcdn.com
c.pc.qq.com
c.webengage.com
c.youdao.com
cache2.delvenetworks.com
cadsecs.com
callback.58.com
cat.telia.no
cbjs.baidu.com
cbox.ws
cbu01.alicdn.com
cc.map.qq.com
cd.adition.com
cd.connatix.com
cdn-a.yieldlove.com
cdn-gl.imrworldwide.com
cdn-magiclinks.trackonomics.net
cdn-net.com
cdn-pci.optimizely.com
cdn.ad.plus
cdn.ad4game.com
cdn.adapex.io
cdn.adligature.com
cdn.adpushup.com
cdn.adsafeprotected.com
cdn.adsninja.ca
cdn.adspirit.de
cdn.adswizz.com
cdn.advertserve.com
cdn.afp.ai
cdn.almamedia.tech
cdn.amplitude.com
cdn.appdynamics.com
cdn.ark.qq.com
cdn.bannersnack.com
cdn.betrad.com
cdn.bluebillywig.com
cdn.blueconic.net
cdn.boomtrain.com
cdn.bootcss.com
cdn.branch.io
cdn.broadstreetads.com
cdn.concert.io
cdn.confiant-integrations.net
cdn.consentmanager.net
cdn.cookielaw.org
cdn.cpex.cz
cdn.cpmstar.com
cdn.cquotient.com
cdn.crowdtwist.com
cdn.cxense.com
cdn.deviceinf.com
cdn.dimml.io
cdn.dynamicyield.com
cdn.ex.co
cdn.exmarketplace.com
cdn.facil-iti.app
cdn.flashtalking.com
cdn.flurry.com
cdn.fuseplatform.net
cdn.georiot.com
cdn.getblueshift.com
cdn.gigya.com
cdn.heapanalytics.com
cdn.intergi.com
cdn.intergient.com
cdn.jsdelivr.net
cdn.jwplayer.com
cdn.kaizenplatform.net
cdn.krxd.net
cdn.matomo.cloud
cdn.membrana.media
cdn.mxpnl.com
cdn.optimizely.com
cdn.orangeclickmedia.com
cdn.perfops.net
cdn.permutive.app
cdn.permutive.com
cdn.petametrics.com
cdn.playwire.com
cdn.polarbyte.com
cdn.prod.uidapi.com
cdn.qgraph.io
cdn.retailrocket.ru
cdn.rhombusads.com
cdn.run-syndicate.com
cdn.runative-syndicate.com
cdn.scarabresearch.com
cdn.segment.com
cdn.segmentify.com
cdn.siftscience.com
cdn.snigelweb.com
cdn.sophi.io
cdn.springserve.com
cdn.stat-rock.com
cdn.static.zdbb.net
cdn.stroeerdigitalgroup.de
cdn.taboola.com
cdn.tagcommander.com
cdn.treasuredata.com
cdn.tt.omtrdc.net
cdn.usefathom.com
cdn.vidible.tv
cdn.viglink.com
cdn.wazimo.com
cdn.wwads.cn
cdn.ynuf.aliapp.org
cdn.yyb.gtimg.com
cdnlivetv.is
cdntrf.com
ced-ns.sascdn.com
ced.sascdn.com
cedexis.com
certona.net
cf.http.anno.channel4.com
cfg.imtt.qq.com
changyan.sohu.com
channels.weixin.qq.com
chartbeat.com
cheaterboss.com
check.ddos-guard.net
choice.microsoft.com
chpadblock.com
cj.dotomi.com
cl-eu4.k5a.io
clarins.com.cn
clarity.ms
clb.yahoo.co.jp
cleverpush.com
click.aliexpress.com
click.aliyun.com
click.allkeyshop.com
click.alternate.de
click.discord.com
click.dji.com
click.em.blizzard.com
click.email.sonos.com
click.icptrack.com
click.justwatch.com
click.linksynergy.com
click.mailing.ticketmaster.com
click.mz.simba.taobao.com
click.pstmrk.it
click.redditmail.com
click.simba.taobao.com
click.uol.com.br
click.virt.exacttarget.com
click.zoom.us
clickcease.com
clickdimensions.com
clickiocdn.com
clicks.pipaffiliates.com
clickserve.dartsearch.net
clicktale.net
client-uc.heytapmobi.com
client.video.ucweb.com
clientlog3.music.163.com
clients4.google.com
clk.asia
clk.tradedoubler.com
clksite.com
cloud.roistat.com
clouderrorreporting.googleapis.com
cloudflareinsights.com
cm.g.doubleclick.net
cmp.inmobi.com
cmp.osano.com
cmp.telerama.fr
cms.ucweb.com
cmshow.gtimg.cn
cmts.iqiyi.com
cn.app.chat.xiaomi.net
cname-asia-st-exappupgrade.vivoglobal.com
cnbj1.fds.api.xiaomi.com
cnlogs.umengcloud.com
cnnic.net.cn
cnzz.com
co-cota.vivoglobal.com
co-timesync.vivoglobal.com
code.adsales.snidigital.com
code.bdstatic.com
code.etracker.com
code.jquery.com
code.sms.mob.com
codicebusiness.shinystat.com
codicefl.shinystat.com
cohesionapps.com
coinadster.com
coinpayu.com
coinzillatag.com
collect.hupu.com
collect.igodigital.com
collector.appconsent.io
collector.leaddyno.com
collector.wawlabs.com
comcastresidentialservices.tt.omtrdc.net
comeresaprensasl.tt.omtrdc.net
concert.io
concertads-configs.vox-cdn.com
conf.hpplay.cn
conn1.oppomobile.com
connatix.com
connect-drru.hispace.dbankcloud.cn
connect-drru.hispace.dbankcloud.ru
connect.facebook.net
consent.cookiefirst.com
consentmanager.net
console.cloud.google.com
contacts.google.com
content-autofill.googleapis.com
content-thumbnail.cxpublic.com
content.canadiantire.ca
content.ingbank.pl
content.s8bbs.com
contextual.media.net
convertexperiments.com
cookielaw.emea.fcagroup.com
coremetrics.com
corneey.com
cota-service-sg.allawnos.com
count.mail.163.com
count.video.sina.com.cn
cpmlink.net
cpro.baidu.com
cpro.baidustatic.com
cpt.geniee.jp
cpu.baidu.com
cpucdn.baidu.com
cqcounter.com
cre.dp.sina.cn
creative.wwwpromoter.com
criteo.com
criteo.net
crowdscience.com
crwdcntrl.net
csdata1.com
cse.google.com
csi.gstatic.com
csm.cxpublic.com
css-load.com
ctcdwm.com
cxense.com
cxpublic.com
d-h.st
d.bilibili.com
d.tailtarget.com
d.toutiao.com
d13nu0oomnx5ti.cloudfront.net
d192r5l88wrng7.cloudfront.net
d1z2jf7jlzjs58.cloudfront.net
d2dq2ahtl5zl1z.cloudfront.net
d2kv6n94eruxg9.cloudfront.net
d2na2p72vtqyok.cloudfront.net
d2o03z2xnyxlz5.cloudfront.net
d2qnx6y010m4rt.cloudfront.net
d2r1yp2w7bby2u.cloudfront.net
d2wy8f7a9ursnm.cloudfront.net
d31j93rd8oukbv.cloudfront.net
d3lppnezw695ey.cloudfront.net
d41.co
d81mfvml8p5ml.cloudfront.net
da.mgtv.com
da.mmarket.com
dashboard.tinypass.com
data.adxcel-ec2.com
data.bilibili.com
data.digital.costco.ca
data.digital.costco.com
data.email.premierleague.com
data.flurry.com
data.mistat.intl.xiaomi.com
data.mistat.xiaomi.com
data.notify.macys.com
data.orders.costco.ca
data.orders.costco.com
data.promo.timhortons.ca
data.reactandshare.com
data.sec.miui.com
datadoghq-browser-agent.com
datadome.garena.com.first-party-js.datadome.co
dataprajna.net
dc.ads.linkedin.com
dc.services.visualstudio.com
dcbbwymp1bhlf.cloudfront.net
dcf.espn.com
dcinfos.abtasty.com
dcintl.push.heytapmobi.com
dcms.1688.com
dd.auspost.com.au
dd.blackhawknetwork.com.first-party-js.datadome.co
dd.qwant.com.first-party-js.datadome.co
dd.subito.it.first-party-js.datadome.co
dd.thetrainline.com.first-party-js.datadome.co
dd6zx4ibq538k.cloudfront.net
ddzswov1e84sp.cloudfront.net
de.pandora.xiaomi.com
defaultts.tc.qq.com
deliver.vkcdnservice.com
delivery-cdn-cf.adswizz.com
delivery.consentmanager.net
deloplen.com
des.smartclip.net
destyy.com
detectadblock.com
deteql.net
dev.visualwebsiteoptimizer.com
device-api.urbanairship.com
device-ups.push.heytapmobi.com
dfdgfruitie.xyz
dftoutiao.com
diagassets.apple.com
dig.lianjia.com
dig.zjurl.cn
dimg04.c-ctrip.com
dingit.tv
dir.minigame.qq.com
direct.wap.zol.com.cn
discover.tt.omtrdc.net
discuz.gtimg.cn
display.ad.daum.net
dj.1688.com
djnf6e5yyirys.cloudfront.net
dl.360safe.com
dl.reg.163.com
dldir3.qq.com
dlhd.dad
dlswbr.baidu.com
dm.toutiao.com
dmp.im-apps.net
dmp.theadex.com
dn0qt3r0xannq.cloudfront.net
dnet.mb.qq.com
dns.weixin.qq.com
dns.weixin.qq.com.cn
docodoco.jp
docomo-analytics.com
dogus-ads-cdn.dygdigital.com
doh.dns.apple.com
dood.watch
dood.yt
dorangesource.alicdn.com
dotomi.com
doubleclick.net
doubleclickbygoogle.com
down.360safe.com
downmobile.kugou.com
dpbolvw.net
dpm.demdex.net
dragate-cn.dc.heytapmobi.com
dragate.dc.oppomobile.com
dreport.meituan.net
ds.serving-sys.com
dsp.fcbox.com
dss0.bdstatic.com
dss2.bdstatic.com
dt.adsafeprotected.com
du.163.com
duapps.com
duiba.com.cn
duote.com
dvdgayonline.com
dw.cbsi.com
dw.com.com
dwebwj8qthne8.cloudfront.net
dygassets.dygdigital.com
dynamicyield.com
dz9qn8fh4jznm.cloudfront.net
e-hentai.org
e.cn.miaozhen.com
e.cquotient.com
e.customeriomail.com
e.weather.com.cn
e.zg-api.com
ebayrtm.com
ec.atdmt.com
ecard.shenzhentong.com
ecma.bdimg.com
ecmb.bdimg.com
eco.taobao.com
ecombdapi.com
edge.adobedc.net
ee.hit.gemius.pl
effect.snssdk.com
egb.com
ehtracker.org
eloqua.com
embed.ex.co
embed.fbsbx.com
embed.sendtonews.com
embeddedanalytics.com
emjcd.com
ename.com.cn
ename.net
enrichgw.10010.com
ens.nzz.ch
ensighten.com
entitlements.jwplayer.com
epnt.ebay.com
ereg.adobe.com
err.taobao.com
errlog.umeng.com
errnewlog.umeng.com
et.twyn.com
ethn.io
etl-xlmc-ssl.sandai.net
ets2.gr
eu-cota.vivoglobal.com
eu-timesync.vivoglobal.com
eu.spgo.io
ev.tpocdm.com
event-collector.prd.data.s.joyn.de
events-collector.spot.im
events.data.microsoft.com
events.jianshu.io
everestjs.net
evergage.com
everydayporn.co
evolution-x.org
evtubescms.phncdn.com
exbulletin.com
exoclick.com
exosrv.com
experience.ninetailed.co
extreme-ip-lookup.com
eye.swfchan.com
ezodn.com
ezoic.net
f-cashloan.snssdk.com
f-tra.com
f.monetate.net
f10.baidu.com
f11.baidu.com
fandango.com
fastly-analytics.com
fastssh.com
fc-lc.com
fc3tn.baidu.com
fc5tn.baidu.com
fcount-api.webapp.163.com
fdj.fr
featureassets.org
feed-image.baidu.com
feedback-pa.clients6.google.com
feedback.miui.com
feedburner.com
festyy.com
fexclick.baidu.com
file-intl-push.heytapdl.com
file-upload.net
file.market.xiaomi.com
filecr.com
fileditchfiles.me
findapi.micloud.xiaomi.net
fingahvf.top
fingerprintjs.com
firebase-settings.crashlytics.com
firebase.google.com
firebase.googleapis.com
firebaseremoteconfig.googleapis.com
flag.lab.amplitude.com
flash.sec.intl.miui.com
flash.sec.miui.com
fls.doubleclick.net
fm.p0y.cn
fonts.googleapis.com
forecast.lemonde.fr
forexprostools.com
forms.anthology.com
foundation.youdao.com
fourier-videoclip-eu.allawnos.com
fourier-videoclip-in.allawnos.com
fp-it.fengkongcloud.com
fp-upload.dun.163.com
fp.tongdun.net
fpnpmcdn.net
fpt.microsoft.com
fpyf8.com
fr-api.xmpush.global.xiaomi.com
fr-register.xmpush.global.xiaomi.com
fraudmetrix.cn
freebitco.in
freegeoip.net
freehostedscripts.net
freeiphone.fr
freevpn.us
freevpn4you.net
friendbuy.com
frodo.douban.com
frontier.tiktokv.com
frosmo.com
ftuapps.dev
ftuapps.io
fundingchoicesmessages.google.com
fuseplatform.net
fwmrm.net
g.adspeed.net
g.doubleclick.net
g.msn.com
g2crowd.com
gahu.hit.gemius.pl
gambar123.com
game.bilibili.com
game.eve.mdt.qq.com
game.html5.qq.com
game.qidian.com
game.res.meizu.com
game.weixin.qq.com
gamedrive.org
gamma.cachefly.net
gapl.hit.gemius.pl
gapt.hit.gemius.pl
gateway.kugou.com
gator.volces.com
gatr.hit.gemius.pl
gchat.qpic.cn
gdfp.gifshow.com
gdown.baidu.com
gecko.snssdk.com
gecko.zijieapi.com
gemhu.adocean.pl
gemini.yahoo.com
gemius.pl
genshuixue.com
geo.query.yahoo.com
geoip-db.com
geoplugin.net
gestyy.com
get.optad360.io
get.s-onetag.com
get.shouji.sogou.com
get.x-link.pl
getclicky.com
getintopc.com
getjad.io
getpublica.com
ggpht.com
gia.jd.com
gift.douyucdn.cn
gigya.com
giraff.io
gj.mmstat.com
gk.sina.cn
gl.zle.com
glancecdn.net
global.ketchcdn.com
global.proper.io
globalssh.net
glookup.info
gm.mmstat.com
gma.alicdn.com
gmail.com
gnar.grammarly.com
go-mpulse.net
go.admost.com
go.affec.tv
go.bebi.com
go.eu.bbelements.com
go.ezodn.com
go.onelink.me
go.rakuten.com
go.redirectingat.com
go.trvdp.com
go.xlirdr.com
google-analytics.com
google.com
google.com.tr
google.de
google.es
google.fr
google.it
google.pl
google.pn
google.ps
google.rs
google.ru
google.sn
google.so
googleads.g.doubleclick.net
googleads.github.io
googleads4.g.doubleclick.net
googleadservices.com
googleapis.com
googleoptimize.com
googlesyndication.com
googletagmanager.com
googletagservices.com
googlevideo.com
gorillanation.com
grapeshot.co.uk
grinx.designboom.com
gsp0.baidu.com
gsp1.baidu.com
gstatic.com
guanjia.qq.com
guid.tpns.tencent.com
gurgle.zdbb.net
gvt1.com
gvt2.com
gx-target-experiments-frontend-api.gx.nvidia.com
gxh.material.qq.com
h-adashx.ut.dingtalk.com
h-adashx.ut.taobao.com
h-cast.jp
h.imedia.cz
h5.hpplay.com.cn
h5.mse.360.cn
hangouts.google.com
haohuo.snssdk.com
haokoubei.top
havenclick.com
hb.afl.rakuten.co.jp
hb.improvedigital.com
hb.vntsm.com
hdbkell.com
hdns.ksyun.com
heardaccumulatebeans.com
heatmap.it
hectorstatic.baidu.com
heimdall.hearstapps.com
hello.myfonts.net
hermes.hupu.com
heyi-acs.cp31.ott.cibntv.net
highperformanceformat.com
hit.gemius.pl
hit.interia.pl
hit.stat24.com
hk.napi.ucweb.com
hlok.qertewrt.com
hlserve.com
hm.baidu.com
hm732.com
hmrz.wo.cn
holmesmind.com
hopto.org
hosting24.com
hot.browser.intl.miui.com
hot.browser.miui.com
hotjar.com
howsmyssl.com
hqq.tv
href.li
hsforms.net
htlb.casalemedia.com
htlbid.com
html-load.com
httpdns.push.oppomobile.com
hub5btmain.sandai.net
hub5btmain.v6.shub.sandai.net
hub5emu.sandai.net
hub5idx.v6.shub.sandai.net
hub5pn.wap.sandai.net
hugelog.fcbox.com
huichuan-mc.sm.cn
huichuan.sm.cn
i.onthe.io
i.snssdk.com
i.xiaomi.com
iask.cn
ib.adnxs.com
ib.snssdk.com
ibf.tw
ic.snssdk.com
ichnaea-web.netflix.com
icota-eu.coloros.com
icota-service-eu.allawnos.com
icota-service-in.allawnos.com
icu.newsroom.bi
icws.jb51.net
id.cxense.com
id.push.heytapmobi.com
id6.me
identity.mparticle.com
identitytoolkit.googleapis.com
idm.hit.gemius.pl
idmb.register.xmpush.global.xiaomi.com
ietheivaicai.com
iface2.iqiyi.com
iflow.uczzd.cn
iis1.deliver.ifeng.com
im-x.jd.com
images.google.com
images.taboola.com
imasdk.googleapis.com
img-w.kuaishou.com
img.ak.impact-ad.jp
img.blesk.cz
img.shouji.sogou.com
img.ssl.msdk.qq.com
img1.360buyimg.com
img14.360buyimg.com
img3.126.net
imgadult.com
imgs.signifyd.com
imgx.mediav.com
imk.neweggimages.com
imop.com
improvedigital.com
imrworldwide.com
imwx.com
in-cota.vivoglobal.com
in-page-push.com
in-timesync.vivoglobal.com
in.appcenter.ms
in.getclicky.com
in.treasuredata.com
indexhu.adocean.pl
infectiousmedia.com
info.seek.com
infotop.jp
infusionsoft.app
infusionsoft.com
ingest.sentry.io
inklinkor.com
inpref.com
inpref.s3.amazonaws.com
input.shouji.sogou.com
insight.adsrvr.org
inskinmedia.com
inspsearchapi.com
instreamvideo.ru
integrations.fitanalytics.com
intercom-clicks.com
interest.mix.sina.com.cn
interia.hit.gemius.pl
iocdn.coremetrics.com
ios.bugly.qq.com
ip.taobao.com
ipinfo.io
ipqualityscore.com
ipstatp.com
ipw.cn
is-hl.snssdk.com
is.snssdk.com
isdspeed.qq.com
isee.weishi.qq.com
isite.baidu.com
issuecdn.baidupcs.com
iv6.gtimg.cn
ivwbox.de
ivwextern.prosieben.de
iwa.iplsc.com
iwa3.hit.interia.pl
j.wit.qq.com
jadserve.postrelease.com
jagoanssh.com
javhoho.com
jdoqocy.com
jiathis.com
jiayuan.com
jimdo.com
jinritemai.com
jits5.heytapdownload.com
jnn-pa.googleapis.com
jokerly.com
jpush.cn
js-agent.newrelic.com
js-cdn.dynatrace.com
js-sec.indexww.com
js.adsrvr.org
js.agkn.com
js.appboycdn.com
js.datadome.co
js.juicyads.com
js.monitor.azure.com
js.revsci.net
js.sentry-cdn.com
js.spotx.tv
js.wpadmngr.com
jsc.adskeeper.co.uk
jsc.adskeeper.com
jsc.idealmedia.io
jscdn.greeter.me
jsrdn.com
jssdkcdns.mparticle.com
juejin.cn
jumpluna.58.com
jupiter.intl.sys.miui.com
jupiter.rus.sys.miui.com
jupiter.sys.miui.com
jwpcdn.com
jxdown.com
kameleoon.eu
kameleoon.io
karte.io
kataweb.it
kdpic.pchome.com.tw
keytiles.com
kiplinger.112.2o7.net
knet.cn
konhaber.com
kqzyfj.com
kropka.onet.pl
ksapisrv.com
kumo.network-n.com
kwurl.ucweb.com
kz-cota.vivoglobal.com
kz-st-exappupgrade.vivoglobal.com
kz-timesync.vivoglobal.com
l.logly.co.jp
l.qq.com
ladsp.com
laomaotao.net
lcs.naver.com
leadpages.io
leanplum.com
leechall.com
leechpremium.link
levexis.com
lewd.ninja
lf-ad-convert-feedback.oceanengine.com
lf-cdn-tos.bytescm.com
lf-fe.fqnovelstatic.com
lf1-cdn-tos.bytegoofy.com
lf3-cdn-tos.bytegoofy.com
lf3-data.volccdn.com
lf3-reading.fqnovelpic.com
lf3-reading.fqnovelstatic.com
lghellovision.net
lib.wtg-ads.com
libgen.li
libs.baidu.com
lightning.bleacherreport.com
lightning.cnn.com
link1s.com
linkbucks.com
linkconnector.com
linkonclick.com
linksynergy.com
linkvertise.com
litvp.com
live-trace.bilibili.com
live.primis.tech
live.rezync.com
live.simcitybuildit.com
liveadexchanger.com
liveapi.cleverpush.com
livejasmin.com
livenation.122.2o7.net
liverail.com
livere.com
livew.l.qq.com
livezombymil.com
llvpn.com
lmlicenses.wip4.adobe.com
lngtd.com
load.sumome.com
loader-cdn.azureedge.net
loadus.exelator.com
log-api.pangolin-sdk-toutiao-b.com
log-sdk.ksapisrv.com
log-upload.mihoyo.com
log.go.com
log.mmstat.com
log.snssdk.com
log.strm.yandex.ru
log.tpns.tencent.com
log000.goo.ne.jp
log5-applog.fqnovel.com
logentries.com
logger.eigene.io
logi5.xiti.com
logly.co.jp
logs.game.qq.com
logs1242.xiti.com
looker.com
lp.longtailvideo.com
lp.pinduoduo.com
lp.sophos.com
lpcdn.pinduoduo.com
lr-ingest.io
lv.adocean.pl
m.qpic.cn
m.uczzd.cn
m2.da.mgtv.com
ma.zijieapi.com
macan-native.com
maccms.com
magento-recs-sdk.adobe.net
magiccandles.eu
mahimeta.com
mairuan.com
mam.netease.com
manhua.acimg.cn
mapi.m.jd.com
marketing.dropbox.com
marketing.net.idealo-partner.com
marketingautomation.services
marketo.com
marketplace.ofeminin.pl
mars.jd.com
martech.condenastdigital.com
masterconn2.qq.com
material.io
matomo.moeci.com
maxmind.com
mazu.m.qq.com
mb.yidianzixun.com
mbid.marfeelrev.com
mboxedge34.tt.omtrdc.net
mboxedge35.tt.omtrdc.net
mboxedge37.tt.omtrdc.net
mc.yandex.ru
mcdn.bilivideo.cn
mcs.snssdk.com
mcs.zijieapi.com
mdt.qq.com
measure.medpex.de
med-fe.cdn.bcebos.com
media.fastclick.net
media.oadts.com
media.richrelevance.com
media.trafficjunky.net
mediaplex.com
mediation.adnxs.com
mediav.com
mega-debrid.eu
mega-p2p.net
mega.nz
meiqia.com
metok.sys.miui.com
metrics.apple.com
metrics.bangbros.com
metrics.bitdefender.com
metrics.brooksbrothers.com
metrics.consumerreports.org
metrics.corus.ca
metrics.el-mundo.net
metrics.foxnews.com
metrics.icloud.com
metrics.mzstatic.com
metrics.nationwide.co.uk
metrics.nissanusa.com
metrics.target.com
metrics.ticketmaster.com
metrics.us.playstation.com
metrics1-drcn.dt.dbankcloud.cn
mgbsdk.matrix.netease.com
miaozhen.com
mibi.api.xiaomi.com
micro.rubiconproject.com
midas.gtimg.cn
middleware.p7s1.io
migrate.driveapi.micloud.xiaomi.net
mime.baidu.com
mini2015.qq.com
miniapp.bilibili.com
miniapp.gtimg.cn
minigame.gtimg.cn
minigame.zijieapi.com
minorshort.weixin.qq.com
mipcache.bdstatic.com
mivideo.g.mi.com
mix.sina.com.cn
mixdrop.ps
mixer.sina.cn
mixpanel.com
mm-syringe.com
mm.maxthon.cn
mmgame.qpic.cn
mmstat.com
mmvideocdn.com
moat.com
moatads.com
mobappconfig.securities.eastmoney.com
mobile-collector.newrelic.com
mobile.appchina.com
mobile.controller.duokanbox.com
mobile.eum-appdynamics.com
mobile.launchdarkly.com
mobile.pipe.aria.microsoft.com
mobilelog.kugou.com
modetour.com
modulous.huffpost.com
modyolo.com
mon.isnssdk.com
mon.snssdk.com
monetate.net
monetize-static.viralize.tv
mongoosemetrics.com
monsetting.toutiao.com
mos.m.taobao.com
mparticle.com
mparticle.uc.cn
mps.nbcuni.com
mpsnare.iesnare.com
mpush-api.aliyun.com
ms.bdimg.com
msdk.qq.com
msg.douyu.com
msg.video.qiyi.com
msg.youku.com
msn.wrating.com
mssdk.volces.com
mssdk3-normal-lf.zijieapi.com
mssl.fwmrm.net
mstm.motorsport.com
mtcs.nhk-ondemand.jp
mtvnetworks.tt.omtrdc.net
mum.alibabachengdun.com
mum.alibabachengdun.net
munchkin.marketo.net
mvconf.f.360.cn
mx-cota.vivoglobal.com
mx-timesync.vivoglobal.com
mxpnl.com
myadcash.com
myao.adocean.pl
mybuys.com
mycleverpush.com
myfamilycominc.tt.omtrdc.net
na1r.services.adobe.com
na61-na62.wagbridge.advertisement.tanx.com
naiadsystems.com
nakanohito.jp
native.sharethrough.com
nav.browser.miui.com
nbcume.sc.omtrdc.net
nebula-cdn.kampyle.com
nekostream.site
nelo2-col.navercorp.com
neobux.com
netcoresmartech.com
newclient.map.baidu.com
newrelic.com
news-l.play.aiseet.atianqi.com
newscgp.com
ngastatic.com
nhentai.net
ninja.onap.io
nishub1.10010.com
nitropay.com
novelapp.fqnovelvod.com
nr-op.elemecdn.com
nsclick.baidu.com
nstool.netease.com
ntv.io
nyaa.net
o2o.api.xiaomi.com
oaphoace.net
obus-cn.dc.heytapmobi.com
obus-dc20058-cn.heytapmobi.com
odb.outbrain.com
ojrq.net
om-ssl.consorsbank.de
omappapi.com
omniture.walmart.com
omns.americanexpress.com
oms.dowjoneson.com
omsc.kpn.com
omtrdc.net
one.one.one.one
onesignal.com
onetag-sys.com
online-metrix.net
onlinestarten.net
ooyala.com
open.gtimg.cn
opencdnpddpic2.cdn.vsjwtcdn.com
opencloud.wostore.cn
openfpcdn.io
openx.net
oppo.yidianzixun.com
optimatic.com
optimizely.com
optimost.com
optimove.net
orange-dc.alibaba.com
orbit.jd.com
oss-asq-static.11222.cn
oth.eve.mdt.qq.com
oth.str.mdt.qq.com
otheve.beacon.qq.com
ott.cibntv.net
outbrain.com
outbrainimg.com
ovh.webshark.pl
ow.pubmatic.com
p-l.play.aiseet.atianqi.com
p.liadm.com
p.typekit.net
p1-lm.adukwai.com
p11.techlab-cdn.com
p2-lm.adukwai.com
p26.douyinpic.com
p2p.huya.com
p3-novel.byteimg.com
p3-tt.byteimg.com
p3-webcast.douyinpic.com
p3.dcarimg.com
p4-ad.adukwai.com
p6-novel.byteimg.com
p6-reading-sign.fqnovelpic.com
pacaio.match.qq.com
pagead.l.doubleclick.net
pagead2.googleadservices.com
pagead2.googlesyndication.com
parked-content.godaddy.com
parsely.com
partner-api.jobbio.com
partner.googleadservices.com
partnerads.ysm.yahoo.com
partners2.das-onlinespiel.de
patchedfiles.com
paywall-ad-bucket.s3.amazonaws.com
pccomponentes.tt.omtrdc.net
pcvideoaliyun.titan.mgtv.com
pcworldcommunication.d2.sc.omtrdc.net
pdc.micloud.xiaomi.net
pddugc.com
penta.a.one.impact-ad.jp
pepperjamnetwork.com
pepsico.com.cn
personaclick.com
personalization.bloomberg.com
pgpartner.com
phonesubmissions.apple.com
piano.io
pic.rmb.bdstatic.com
pic6.ajkimg.com
pic640.weishi.qq.com
ping.hellobar.com
pingfore.qq.com
pinghot.qq.com
pingjs.qq.com
pingma.qq.com
pingomatic.com
pingtas.qq.com
pingtcss.qq.com
pitaya.bytedance.com
piwik.pro
pix04.revsci.net
pix2.services.tvn.pl
pixel.adsafeprotected.com
pixel.facebook.com
pixel.quantserve.com
pixel.sitescout.com
pjtra.com
places.mercedes-benz.com
pladform.ru
plausible.io
play.googleapis.com
player-feedback-v1.glomex.com
player.aniview.com
player.anyclip.com
player.avplayer.com
player.ex.co
playwire.com
pleisty.com
plus.google.com
pntrac.com
pntrs.com
po.funshion.com
polarbyte.com
polaris.zijieapi.com
policy.jd.com
policy.video.iqiyi.com
pool.admedo.com
popads.net
popin.cc
porkbun.com
port.sec.miui.com
portable4pc.com
pos.baidu.com
powerad.ai
poweredby.jads.co
powv1deo.cc
pp.lp4.io
pp.myapp.com
pq-direct.revsci.net
prd.jwpltx.com
prebid.adnxs.com
primis.tech
pro.bugly.qq.com
pro.hit.gemius.pl
prod.fennec.atp.fox
promo-visits.site
promo.awempire.com
propellerads.com
proper.io
protagcdn.com
proto2ad.durasite.net
protoawe.com
prscripts.com
ps.eyeota.net
pub.doubleverify.com
pub.idqqimg.com
pub.network
pub.pixels.ai
pubads.g.doubleclick.net
pubdirecte.com
public.profitwell.com
publish-pic-cpu.baidu.com
publisher-network.com
puds.ucweb.com
pull-flv-l11.douyincdn.com
push.m.youku.com
push2check.com
pushpushgo.com
pv.sohu.com
pvtag.yahoo.co.jp
px-cdn.net
px.a8.net
px.moatads.com
px.ucweb.com
px.wpk.quark.cn
py.qlogo.cn
py2.qlogo.cn
qappcenterv6.3g.qq.com
qm.redbull.com
qr.cp31.ott.cibntv.net
quantcast.com
quantserve.com
query.petametrics.com
query1.petametrics.com
quge5.com
qzs.qq.com
rad.msn.com
rcm-na.amazon-adsystem.com
rddywd.com
reactandshare.com
reader.browser.miui.com
reallyfreegeoip.org
recmd.html5.qq.com
recommender.scarabresearch.com
recs.richrelevance.com
redditmedia.com
redefine.hit.stat24.com
refer.discover.com
referrer.disqus.com
regapi.37.com
register.xmpush.global.xiaomi.com
rek.www.wp.pl
relap.io
relevant-digital.com
remote-data.urbanairship.com
report.taptapdada.com
res-x.com
res.imtt.qq.com
res.mall.10010.cn
res.mi.baidu.com
res.openinstall.com
researchintel.com
reseguiden.se
resolver.gslb.mi-idc.com
resolver.msg.xiaomi.net
resources.crowdtwist.com
responder.wt-safetag.com
restapi.amap.com
restsdk.amap.com
retcode.taobao.com
rfksrv.com
richrelevance.com
rm.redbull.com
rm.sina.com.cn
rmf.hit.gemius.pl
rmonitor.qq.com
rollbar.com
rollercoin.com
rootzaffiliates.com
rover.ebay.co.uk
rscdn.cxense.com
rt.rtoaster.jp
rtoaster.jp
ru-api.xmpush.global.xiaomi.com
ru-cota.vivoglobal.com
ru-register.xmpush.global.xiaomi.com
ru-st-exappupgrade.vivoglobal.com
ru-timesync.vivoglobal.com
rubiconproject.com
rumcdn.geoedge.be
runative-syndicate.com
s.206ads.com
s.amazon-adsystem.com
s.click.taobao.com
s.go-mpulse.net
s.img.mix.sina.com.cn
s.jsrdn.com
s.magsrv.com
s.nitropay.com
s.ntv.io
s.optnx.com
s.trvdp.com
s.vi-serve.com
s.visilabs.net
s.w.org
s.yjtag.jp
s0.2mdn.net
s1.adform.net
s2.adform.net
s3t3d2y8.afcdn.net
s4.histats.com
s79.research.de.com
sa.tuisong.baidu.com
sadeempc.com
safe.ucweb.com
safeframe.googlesyndication.com
sail-horizon.com
sams.11freunde.de
sams.spiegel.de
sarapbeh.com
sascdn.com
sax.sina.com.cn
sb.scorecardresearch.com
sc.omtrdc.net
scdn.cxense.com
scorecardresearch.com
scriptcdn.net
sdk-analytics-web.cloud.itau.com.br
sdk.mrf.io
sdk.open.talk.gepush.com
sdk.ptqy.gitv.tv
sdk.split.io
sdkapi.sms.mob.com
se.360.cn
se.monetate.net
se3.360simg.com
sea.napi.ucweb.com
sealserver.trustwave.com
search.spotxchange.com
sec-cdn.static.xiaomi.net
sec.levexis.com
sec.resource.xiaomi.net
seccdn-gl.imrworldwide.com
secure-assets.rubiconproject.com
secure-dcr.imrworldwide.com
secure-it.imrworldwide.com
secure.adnxs.com
secure.quantserve.com
securemetrics.apple.com
securepubads.g.doubleclick.net
securepubads.shareus.io
securetoken.googleapis.com
sedge.nfl.com
segmentify.com
sellpoint.net
sentry.ftshp.xyz
sentry.zhuanzhuan.com
seosprint.net
servedby.flashtalking.com
servedbyadbutler.com
server.cpmstar.com
service.hotstar.com
service.maxymiser.net
service.videoplaza.tv
services.bilsyndication.com
services.brid.tv
services.vlitag.com
serving-sys.com
setplay.shop
settings-win.data.microsoft.com
sexkbj.com
sf.ezoiccdn.com
sf0.market.xiaomi.com
sf3-pitaya-tos.pstatp.com
sfp.safe.baidu.com
sfsapi.micloud.xiaomi.net
sgp-api.xmpush.global.xiaomi.com
sgtm.farmasave.it
sgtm.ipekyol.com.tr
sgtm.viking.de
share.9cdn.net
share.baidu.com
shareasale.com
sharethis.com
sharethrough.com
shorterall.com
shouji.360.cn
shouji.sougou.com
show.g.mediav.com
showheroes.com
simba.taobao.com
simg.sinajs.cn
simpleanalyticsexternal.com
siteanalytics.compete.com
siteapps.com
siteintercept.qualtrics.com
sixinpic.kuaishou.com
sjarvis.taobao.com
sjh.baidu.com
sk.adocean.pl
sl.hpplay.cn
slike.indiatimes.com
smallseotools.com
smartadserver.com
smartclip.net
smartop-sdkapi.jiguang.cn
smetrics.aa.com
smetrics.airmiles.ca
smetrics.blackberry.com
smetrics.nintendo.com
smetrics.target.com
smetrics.ticketmaster.com
snigelweb.com
snowfl.com
snowflake.qq.com
snowplow.swm.digital
snssdk.com
sobot.com
sofire.baidu.com
sofire.bdstatic.com
soft.tbs.imtt.qq.com
som.aeroplan.com
sonar.viously.com
sonic-ui.highereducation.com
sophi.io
soup.v.qq.com
sourl.cn
sovrn.com
sp0.baidu.com
sp1.baidu.com
sp2.baidu.com
speedcurve.com
spir.hit.gemius.pl
spolecznosci.net
spotops.spot.im
spxl.socy.es
sqdd.myapp.com
srv.clickfuse.com
srv.sec.miui.com
srv.tunefindforfans.com
srvr.dmvs-apac.com
srvtrck.com
sshkit.com
ssl-cdn.static.browser.mi-img.com
ssl.google-analytics.com
ssl.msdk.qq.com
ssp.rambler.ru
sstats.omahasteaks.com
st-eu.dynamicyield.com
st.bebi.com
st.dynamicyield.com
st.todesk.com
st.top100.ru
stat-rock.com
stat.api.4399.com
stat.funshion.com
stat.okko.tv
stat.safeway.com
stat.sports.ru
stat.sputnik.ru
stat.tiara.kakao.com
statcounter.com
static-cdn.hotjar.com
static-res.qq.com
static-s.iqiyi.com
static.3001.net
static.ads-twitter.com
static.adsafeprotected.com
static.airbridge.io
static.atgsvcs.com
static.biligame.com
static.chartbeat.com
static.clmbtech.com
static.cloudflareinsights.com
static.criteo.net
static.doubleclick.net
static.h-bid.com
static.hotjar.com
static.leaddyno.com
static.media.net
static.mediav.com
static.parsely.com
static.pddpic.com
static.popads.net
static.qiyi.com
static.telegraph.co.uk
static.tieba.baidu.com
static.trafficjunky.com
static.trbo.com
static.yieldmo.com
static.yximgs.com
static.ziffdavis.com
staticsns.cdn.bcebos.com
staticxx.facebook.com
stats.g.doubleclick.net
stats.gc.apple.com
stats.pusher.com
stats.wp.com
statsig.com
statusapi.micloud.xiaomi.net
staty.portalradiowy.pl
steelseries.zendesk.com
stippleit.com
storage.googleapis.com
store.is.autonavi.com
storedl1.nearme.com.cn
stpd.cloud
str.hit.gemius.pl
streamtape.com
stvkr.com
subscription.iqiyi.com
succeedscene.com
sug.browser.miui.com
sugar.zhihu.com
sugs.m.sm.cn
sumologic.com
sundaysky.com
suo.im
superflixapi.pro
survey.g.doubleclick.net
sv.map.baidu.com
svtrd.com
swap.qth.com
swasc.homedepot.com
swiftstream.top
switch.atdmt.com
synchrobox.adswizz.com
syndication.exosrv.com
syndication.realsrv.com
sysdk.cl2009.com
szbdyd.com
szlong.weixin.qq.com
t.adcell.com
t.cn
t.co
t.uc.cn
t1.market.xiaomi.com
t10.baidu.com
t11.baidu.com
t12.baidu.com
t2.hulu.com
t2.market.xiaomi.com
t3.market.xiaomi.com
t4.market.xiaomi.com
t5.market.xiaomi.com
t7.baidu.com
t7z.cupid.iqiyi.com
t8.baidu.com
t9.baidu.com
taboola.com
tag.aticdn.net
tag.perfectaudience.com
tag.perx.ru
tag.search.sensefuel.live
tag.vlitag.com
tagan.adlightning.com
tagcommander.com
tagger.opecloud.com
tagmanager.google.com
tags.bkrtx.com
tags.bluekai.com
tags.crwdcntrl.net
tags.news.com.au
tags.stepstone.com
tags.t.tailtarget.com
tags.tiqcdn.com
tags.w55c.net
tagtic.cn
tailscale.com
tajs.qq.com
tam.cdn-go.cn
tangram.e.qq.com
tanx.com
taplytics.com
target.my.com
tataunistore.tt.omtrdc.net
tawk.to
tbsone.imtt.qq.com
tcbox.baidu.com
tce.alicdn.com
tcpvpn.com
tdid.m.qq.com
tdn.da-services.ch
team-rec.jp
techlab-cdn.com
technical-service.net
telemetry.stytch.com
telize.com
tenor.googleapis.com
terrarium.com.pl
tg1.aniview.com
th7.cn
thaudray.com
theglobeandmail.com
themes.googleusercontent.com
thepiratebay.org
thisiswaldo.com
thm.market.xiaomi.com
tianshu.gtimg.cn
tianyancha.com
tieba-ares.cdn.bcebos.com
tii.la
tinypass.com
tipico.de
tkqlhce.com
tm.jsuol.com.br
tm.r-ad.ne.jp
tm.regions.com
tms.capitalone.com
tms.delta.com
tms.oracle.com
tnc16-platform-useast1a.tiktokv.com
tns-counter.ru
tobapplog.ctobsnssdk.com
tobapplog.volceapplog.com
toblog.volceapplog.com
tools.services.tvn.pl
top-shop.ru
top.list.ru
torimochi.line-apps.com
torproject.org
tourism.visitorlando.com
tpc.googlesyndication.com
tpstelemetry.tencent.com
tr-cota.vivoglobal.com
tr-st-sysupgrade.vivoglobal.com
tr-sysupgrade-api.vivoglobal.com
tr-timesync.vivoglobal.com
tr.rdrtr.com
track.adform.net
track.adtraction.com
track.ksta.de
track.nzz.ch
track.sendlane.com
track.sohu.com
track.webgains.com
trackad.cz
trackcmp.net
trackdesk.com
tracker.ai.xiaomi.com
tracker.didistatic.com
tracker.mattel.com
tracking.atreemo.com
tracking.immobilienscout24.de
tracking.miui.com
trackjs.com
tracklog.58.com
trackonomics.net
trade-acs.m.taobao.com
traffichaus.com
trafficmanager.anyclip.com
transfermarkt.pl
trc-events.taboola.com
trc.gpcdn.pl
trc.taboola.com
trc.taboolasyndication.com
treasuredata.com
tremormedia.com
trj.valuecommerce.com
tru.am
try.abtasty.com
tsis.jpush.cn
tsyndicate.com
tt.omtrdc.net
ttmetrics.faz.net
tubeninja.net
tunion-api.m.taobao.com
turnip.cdn.turner.com
tvapp.hpplay.cn
tvepg.pandora.xiaomi.com
tvid.in
tvn.adocean.pl
tvn.hit.gemius.pl
tvppl.hit.gemius.pl
tw.netcore.co.in
twincdn.com
tz.sec.xiaomi.com
u.oppomobile.com
u1.img.mobile.sina.cn
u3.ucweb.com
uc.ucweb.com
uc9.ucweb.com
ucoz.net
ucsec.ucweb.com
ucsec1.ucweb.com
uczzd.cn
udpolimenew.baidu.com
ue.flipboard.com
uee.me
ugdturner.com
uim.tifbs.net
uk-script.dotmetrics.net
uk-timesync.vivoglobal.com
ukw.jp
ultimedia.com
umeng.com
umengjmacs.m.taobao.com
umiwi.com
unpkg.com
unreshiramor.com
unsubscribe.email.premierleague.com
up.cm.ksmobile.com
update.360safe.com
update.appstore.vivo.com.cn
update.miui.com
upgrade.pandora.xiaomi.com
upgrade.ptmi.gitv.tv
upos-sz-static.bilivideo.com
upos-sz-staticcos.bilivideo.com
uptobox.com
uri6.com
useinsider.com
user.userguiding.com
userid.xiaomi.com
userreport.com
utoken.umeng.com
uxip.meizu.com
uzzf.com
v.fwmrm.net
v.gdt.qq.com
v.miguvideo.com
v.poki-cdn.com
v2-tube.adukwai.com
v4-tube.adukwai.com
v5-gz-a.douyinvod.com
v6-novelapp-nxyd.fqnovelvod.com
v95-bjb.douyinvod.com
v95-zjb-a.douyinvod.com
v95-zjb-b.douyinvod.com
v96.douyinvod.com
valf.atm.youku.com
vali-dns.cp31.ott.cibntv.net
vali-g1.cp31.ott.cibntv.net
valuecommerce.com
vast.livejasmin.com
vcs.snssdk.com
vcs.zijieapi.com
vd.l.qq.com
vertamedia.com
vi-serve.com
vid.springserve.com
video.adsninja.ca
video.da.mgtv.com
video.kts.g.mi.com
video.oms.eu
video.unrulymedia.com
videoplaza.tv
videosvc.ezoic.com
vidhidevip.com
vidoza.net
vidtech.cbsinteractive.com
viglink.com
vip-api.xmpush.global.xiaomi.com
vip-api.xmpush.xiaomi.com
visiblemeasures.com
visilabs.net
vitacost.122.2o7.net
vivocha.com
vkcdnservice.com
vlm-ads.aimatch.com
volces.com
voyeurhit.com
vv.video.qq.com
w.pandora.xiaomi.com
w1.kskwai.com
w2.kskwai.com
w8.com.cn
w88.espn.com
w88.go.com
waapdg.jd.com
waaw.to
wan.douyu.com
wap3.ucweb.com
was.vodafone.de
wazimo.com
wbapp.mobile.sina.cn
wbilvnmool.com
wbox.sinaimg.cn
wcdnga.com
wcoforever.net
we-stats.com
web-ads.pulse.weatherbug.net
web-sdk.urbanairship.com
web.vip.miui.com
webcache.googleusercontent.com
webcast-open.douyin.com
webgains.com
webminepool.com
webstat.channel4.com
webtrends.com
webtrendslive.com
weby.aaas.org
wf.typesquare.com
wfpscripts.webspectator.com
wgo.mmstat.com
whirlpool.tt.omtrdc.net
whoami.akamai.net
whoson.com
widget.1688.com
widget.fitanalytics.com
widget.playoncenter.com
widget.trustpilot.com
widget.weibo.com
widgets.jobbio.com
widgets.outbrain.com
widgets.trustedshops.com
widgets.wp.com
wipe.de
wl.jd.com
wmflabs.org
woniu.com
woocall.sina.com.cn
world.qpic.cn
worldgravity.com
worldwide.sogou.com
wpfc.ml
wpnrtnmrewunrtok.xyz
ws-p2p.pull.yximgs.com
ws.mmstat.com
wtradv.market.xiaomi.com
wurfl.io
ww251.smartadserver.com
wwads.cn
www.aboluowang.com
www.blogger.com
www.chemdraw.com.cn
www.datadoghq-browser-agent.com
www.googleadservices.com
www.googletagmanager.com
www.jdoqocy.com
www.kanjiantu.com
www.mairuan.com
www.secretchina.com
www.statcounter.com
www3.doubleclick.net
wxapp.lvyadx.cn
wxsnsdy.wxs.qq.com
wyhifdpatl.com
wzrkt.com
x.sare25.com
x6img.com
xg4ken.com
xhcdn.com
xhwide5.com
xiaoshuo.wtzw.com
xifuquan.com
xj.gtimg.cn
xlivesex.com
xn--mes358aby2apfg.com
xp-cdn.apple.com
xp.apple.com
xxxxx520.com
yads.c.yimg.jp
yandex.ru
yandex.st
yastatic.net
yhd.com
yield-op-idsync.live.streamtheworld.com
yieldlove.com
yiqifa.com
yixiu-abtest.alicdn.com
yjtag.yahoo.co.jp
ylog.huya.com
yospace.com
youtu.be
youtube-nocookie.com
youtube.com
youtube.googleapis.com
youtubei.googleapis.com
youvisit.com
ytimg.com
yule.sohu.com
yunjiasu.com
yybadaccess.3g.qq.com
z-na.amazon-adsystem.com
z.moatads.com
zasc-timesync.vivoglobal.com
zazhipu.com
zconfig.alibabausercontent.com
zdbb.net
zergnet.com
zhanzhang.toutiao.com
zhihu-web-analytics.zhihu.com
zhwnlapi.etouch.cn
ziffdavis.com
zlavomat.sk
zplan.gtimg.cn
ztgame.com
"""
# restore=41 roots, conflict=2338 domains
ALLOW_BAD_ROOTS |= set(_ABR_RESTORE_TXT.split())
BAD_ALLOW_CONFLICT = set(_CONFLICT_TXT.split())
# 2026-12-11 审计修复：2338 条冲突清单由自动扫描生成、未经人工审核，
# 混入了大量"源白名单显式放行 + 黑名单源收录"的正常业务域。这些域一旦从白名单剔除，
# 就会直接进入全量/750万/50万/20万拦截清单。已实测高德三域（restapi/restsdk/store.is.autonavi）
# 因此全废；下面这批同属核心功能，按价值分级必进 750 万（多数也进 50 万）：
#   短信/验证码：code.sms.mob.com、sdkapi.sms.mob.com（Mob 短信验证）、ac.dun.163yun.com（网易易盾）
#   推送/云服务：access1.tpns.tencent.com（腾讯推送）、api.xmpush*.xiaomi.com（小米推送）、
#               api.micloud.xiaomi.net / api.g.micloud.xiaomi.net / api.device.xiaomi.net（小米云）
#   应用商店/金融：app.xiaomi.com、3rdupgrade.pandora.xiaomi.com、api.jr.mi.com
#   图片/API 网关：3gimg.qq.com（QQ 图片 CDN）、acs.m.taobao.com、acs.youku.com
#   投屏/IoT：connect-drru.hispace.dbankcloud.cn
# 处理：从冲突清单中移出，并并入 USER_ALLOW 做最高优先级放行；广告子域仍按黑名单拦截。
CONFLICT_KEEP = {
    "code.sms.mob.com", "sdkapi.sms.mob.com",
    "ac.dun.163yun.com",
    "access1.tpns.tencent.com",
    "api.xmpush.xiaomi.com", "api.xmpush.global.xiaomi.com",
    "api.micloud.xiaomi.net", "api.g.micloud.xiaomi.net", "api.device.xiaomi.net",
    "app.xiaomi.com", "3rdupgrade.pandora.xiaomi.com", "api.jr.mi.com",
    "3gimg.qq.com", "acs.m.taobao.com", "acs.youku.com",
    "connect-drru.hispace.dbankcloud.cn",
}
BAD_ALLOW_CONFLICT -= CONFLICT_KEEP
ALLOW_BAD_ROOTS |= BAD_ALLOW_CONFLICT
USER_ALLOW |= CONFLICT_KEEP
# 2026-12-11 审计修复：此处原为 `= set()`，把第 171 行 45 条必保清单清空。
# 其中 36 条与 AD_FORCE 重合、8 条被父域规则覆盖，仅 bat.bing.com 真正失保；
# 仍恢复原清单，避免后续调整 AD_FORCE 时再次失守。

def build(fetch_res=None):
    """构建全部产物。fetch_res 为 fetch_all() 的返回，用于写入源健康度。"""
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
    # 用户反馈「误杀」：最高优先级强制放行，必须放在上面所有剔除之后，
    # 否则会被 ALLOW_BAD_ROOTS / AD_FORCE 反向覆盖。
    allow_set |= USER_ALLOW
    # 2026-12-11 审计修复：源 02 的 @@ 通配行有重复，原来直接 append 会让
    # allow.txt 多出 402 行重复（9325 实际 vs 9727 计数）。去重后计数与文件一致。
    allow_wild = list(dict.fromkeys(allow_wild))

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
        # 2026-12-12 审计结论（勿改）：曾尝试把同域的 hosts 格式升级为 `||d^`
        # 以覆盖子域，但源里存在大量「误收整域」，升级会把它们放大成灾难——
        # 实测 ||googleapis.com^ / ||youtube.com^ / ||akamaitechnologies.com^ /
        # ||firebaseio.com^ 均来自源误收，升级后 Google API、YouTube、Akamai CDN、
        # Firebase 整域不可用。故保持「首次出现格式优先」，严禁全局升级。
        # 确实需要某域覆盖子域时，把它显式加进 AD_FORCE，逐条评估。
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

    # 顶置注入强制拦截域：排除用户已反馈误杀（USER_ALLOW）的域，放行优先
    # 注：不要为判断存在性再建 set(cand)，1190 万条会多吃约 1GB；dict 查找本就是 O(1)
    for _d in sorted(AD_FORCE - USER_ALLOW):
        if _d not in cand:
            cand[_d] = (f"||{_d}^", "广告")
    final_items = list(cand.items())
    cat_count = {}
    for d, (v, c) in final_items:
        cat_count[c] = cat_count.get(c, 0) + 1
    final_rules = sorted(v for d, (v, _) in final_items)

    ts = time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime())
    # 全量版纯拦截：不再内置白名单，白名单由独立的 allow.txt 提供，
    # 订阅时需与 rules.txt 同时导入（AGH 中 allow.txt 优先级最高）。
    # 2026-12-11 审计修复：原写法 header + "\n".join(全部规则) 会再复制一份 276MB
    # 大字符串，峰值 6.8GB 再叠加复制直接触发 8GB cgroup OOM（实测 exit 137）。
    # 改为流式逐行写，写完立即释放 final_rules（约 1GB）再做精简版。
    atomic_write_stream(
        os.path.join(DATA, "rules.txt"),
        (f"! 全量订阅规则 | 更新于 {ts}\n"
         f"! 纯拦截 {len(final_rules):,} 条 | 不含白名单，请同时订阅 allow.txt\n"
         + "! " + "=" * 58 + "\n\n"),
        final_rules)
    del final_rules
    # 释放候选字典的哈希表（约 1GB）；final_items 已持有全部 key/value 引用，
    # 后续精简版构建只读 final_items，不再需要 cand。
    del cand; gc.collect()

    # 精简版：纯拦截 LITE_TOTAL 条（不含白名单）。
    # 一律按价值过滤，不按类别做硬剔除：
    # LITE_MUST（酷安/微信/抖音等主流 App 广告、主流统计追踪域）置顶；
    # 其余按 LITE_VALUE 分级：1 必用（国内广告/设备原生/隐私）> 2 安全 > 3 补充（含赌博）。
    # 类别只作标注，不参与筛选；赌博源价值3，与威胁情报/综合hosts同级，按价值自然参与。
    # 成人内容无独立源订阅，天然不拦截。
    # 按价值分桶取（等价全量排序后取前 N，但避免一次对千万条做 sorted，显著降内存）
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
    # src_of 只在按价值分桶时用到，之后释放（约 1GB）
    del src_of; gc.collect()
    lite_items = lite_items[:LITE_TOTAL]
    # 递补说明（不可破坏此顺序）：
    #   USER_ALLOW（误杀放行）在 add() 阶段就已排除，不在 final_items 里，
    #   因此这里按价值取满 LITE_TOTAL 时会自动向后递补——放行 N 条就补 N 条，
    #   总数恒定 750 万，不会因为放行而缩水。50 万档同理。
    #   严禁改成"先取满 LITE_TOTAL 再删放行域"，那样总数必然变少。
    # 强制补充拦截：置顶加入，尾部等量移除，总数保持 LITE_TOTAL 不变
    force_list = sorted(FORCE_BLOCK)
    # 2026-12-11 审计修复：同一域可能以 hosts 格式 `0.0.0.0 d` 存在于 lite_items，
    # 只按 `||d^` 过滤会漏掉，导致同域两种格式并存、白占配额（750 万档实测 14 条）。
    _force_doms = {v[2:-1] for v in force_list if v.startswith("||") and v.endswith("^")}
    force_set = set(force_list) | {f"0.0.0.0 {d}" for d in _force_doms}
    base_lite = sorted(v for d, (v, _) in lite_items if v not in force_set)
    lite_rules = force_list + base_lite
    lite_rules = lite_rules[:LITE_TOTAL]   # 尾部被挤掉等量条数，总数恒定
    lite_cat = {}
    # 注意：不要在这里 {d for d,_ in lite_items} 建 750 万字符串的 set，
    # 那会在峰值上再加 1GB，直接把 8GB cgroup 撑爆（实测 exit 137）。
    # 只记录 123 个强制域是否出现过，内存可忽略。
    _force_seen = set()
    for d, (v, c) in lite_items:
        lite_cat[c] = lite_cat.get(c, 0) + 1
        if d in _force_doms:
            _force_seen.add(d)
    # 强制注入中原本不在价值队列里的域，统一计入「广告」，避免元数据漏计
    if len(_force_seen) < len(_force_doms):
        lite_cat["广告"] = lite_cat.get("广告", 0) + (len(_force_doms) - len(_force_seen))

    # 轻量档 50 万：复用同一价值队列的前 50 万条（价值最高），
    # 同样把 FORCE_BLOCK 置顶并尾部等量移除，总数恒定 50 万。
    # lite_items 已按价值分级排序，取前 50 万即高价值优先；不含白名单。
    items_500k = lite_items[:LITE_500K_TOTAL]
    base_500k = sorted(v for d, (v, _) in items_500k if v not in force_set)
    lite_500k_rules = force_list + base_500k
    lite_500k_rules = lite_500k_rules[:LITE_500K_TOTAL]

    # 超轻量档 20 万：复用同一价值队列的前 20 万条（价值最高），
    # 同样把 FORCE_BLOCK 置顶并尾部等量移除，总数恒定 20 万。
    # lite_items 已按价值分级排序，取前 20 万即高价值优先；不含白名单。
    items_200k = lite_items[:LITE_200K_TOTAL]
    base_200k = sorted(v for d, (v, _) in items_200k if v not in force_set)
    lite_200k_rules = force_list + base_200k
    lite_200k_rules = lite_200k_rules[:LITE_200K_TOTAL]

    atomic_write_stream(
        os.path.join(DATA, "rules-lite.txt"),
        (f"! 精简版订阅规则 | 更新于 {ts}\n"
         f"! 纯拦截 {len(lite_rules):,} 条 | 不含白名单 | 高价值优先\n"
         + "! " + "=" * 58 + "\n\n"),
        lite_rules)
    atomic_write_stream(
        os.path.join(DATA, "rules-lite-500k.txt"),
        (f"! 轻量版订阅规则（50万）| 更新于 {ts}\n"
         f"! 纯拦截 {len(lite_500k_rules):,} 条 | 不含白名单 | 价值队列前50万+强制拦截\n"
         + "! " + "=" * 58 + "\n\n"),
        lite_500k_rules)
    atomic_write_stream(
        os.path.join(DATA, "rules-lite-200k.txt"),
        (f"! 超轻量版订阅规则（20万）| 更新于 {ts}\n"
         f"! 纯拦截 {len(lite_200k_rules):,} 条 | 不含白名单 | 价值队列前20万+强制拦截\n"
         + "! " + "=" * 58 + "\n\n"),
        lite_200k_rules)
    del lite_rules, lite_500k_rules, lite_200k_rules, base_lite, base_500k, base_200k, items_500k, items_200k

    allow_text = (f"! 放行白名单 | 需与全量版 rules.txt 同时订阅，优先级最高\n"
                  f"! 纯域名 {len(allow_set)} + 通配符 {len(allow_wild)} | 其中用户误杀放行 {len(USER_ALLOW)} 个\n"
                  + "! " + "=" * 58 + "\n\n"
                  + "\n".join(f"@@||{d}^" for d in sorted(allow_set)) + "\n"
                  + "\n".join(sorted(allow_wild)) + "\n")
    atomic_write(os.path.join(DATA, "allow.txt"), allow_text)
    meta = {"updated_at": ts, "updated_ts": int(time.time()),
            "total": sum(cat_count.values()),
            "lite_total": LITE_TOTAL, "lite_allow": 0,
            "lite_sum": LITE_TOTAL, "lite_cat": lite_cat,
            "lite_500k_total": LITE_500K_TOTAL,
            "lite_200k_total": LITE_200K_TOTAL,
            "allow": len(allow_set) + len(allow_wild), "removed_sub": removed,
            "cat": cat_count, "per_src": per_src}

    # === 源健康度 ===
    # 记录每个源本轮是「新下载」还是「沿用旧缓存」，并跨轮累计连续失败次数。
    # 动机：41 号源曾因体积写死连续 6 天拉取失败，但每轮都"成功结束"，
    # 没有任何地方能看出它已经 6 天没更新。stale_rounds >= 3 必须显式告警。
    if fetch_res:
        prev_src = (old_meta or {}).get("sources", {}) if isinstance(old_meta, dict) else {}
        src_health = {}
        for num, ok, size in fetch_res:
            nm = items.get(num, (str(num),))[0]
            pv = prev_src.get(num) or {}
            stale = 0 if ok else int(pv.get("stale_rounds") or 0) + 1
            src_health[num] = {
                "name": nm,
                "ok": bool(ok),
                "bytes": abs(int(size)),
                "stale_rounds": stale,
            }
        meta["sources"] = src_health
        stale_list = sorted(
            ((v["stale_rounds"], n, v["name"]) for n, v in src_health.items() if v["stale_rounds"] >= 3),
            reverse=True)
        if stale_list:
            print("", flush=True)
            for c, n, nm in stale_list:
                print(f"::warning::源 [{n}] {nm} 已连续 {c} 轮未成功更新，正在使用旧缓存", flush=True)
        else:
            print("源健康度: 全部正常（无连续失败）", flush=True)

    atomic_write(os.path.join(DATA, "meta.json"), json.dumps(meta, ensure_ascii=False, indent=2))
    write_change(meta, old_meta, items)
    return meta

if __name__ == "__main__":
    t0 = time.time()
    fetch_res, items = fetch_all()

    # === 跟着变化走：源内容/脚本/源清单都没变，就跳过本轮，不重复生成和推送 ===
    cur_fp = compute_input_fingerprint()
    prev_fp = load_state().get("fingerprint")
    # FORCE_UPDATE=1 可强制跑一轮（手动排查/首次建档用）；否则指纹一致即跳过
    force = os.environ.get("FORCE_UPDATE", "") == "1"
    if prev_fp == cur_fp and not force:
        # 无变化：不写任何文件、不留脏工作区，直接跳过
        print(f"源与配置均无变化（指纹 {cur_fp[:12]}），跳过本轮生成。耗时 {time.time()-t0:.0f}s", flush=True)
        sys.exit(2)   # 退出码 2 = 无变化跳过，工作流据此跳过后续提交/发布/推送

    ok = sum(1 for n, s, b in fetch_res if s)
    for num in SPECIAL_NUMS:
        name = items.get(num, (str(num),))[0]
        print(f"  [{num}] {name} 转换 {convert_special(num, name)} 条", flush=True)
    meta = build(fetch_res)
    save_state(cur_fp)   # 生成成功才记录指纹 + 构建时间
    print(f"更新完成: 源 {ok}/{len(fetch_res)} 成功, 规则 {meta['total']:,}, 耗时 {time.time()-t0:.0f}s", flush=True)
