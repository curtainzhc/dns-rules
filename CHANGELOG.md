# 误拦修复记录

本项目历次「误拦 / 误伤」修复记录，按北京时间（UTC+8）正序排列。

## 2026-11-26

| 时间 | 类型 | 修复内容 |
|---|---|---|
| 08:01 | 重大修复 | 修复 App Store / iCloud / Apple Music 打不开：规则 `\|\|akadns.net^` 把 Apple 依赖的 Akamai CDN（CNAME 到 akadns.net）整域误杀成 `0.0.0.0`。在 `update_rules.py` 新增 CDN 根域保护（akadns / cloudfront / azure / fastly / amazonaws 等 14 个），只剔除「整域 CDN 一把梭」规则，旗下具体广告子域全部保留，去广告能力不变 |

## 2026-11-28

| 时间 | 类型 | 修复内容 |
|---|---|---|
| 23:52 | 重大修复 | 根治百度主站打不开：`\|\|a.shifen.com^` 是 `www.baidu.com` 的 CNAME 目标，整域拦截误杀主站。加入云端 `BLOCK_OVERBLOCK_ROOTS` 源头排除；`img.a.shifen.com`、`hm.e.shifen.com`、`collector.n.shifen.com` 等具体广告子域照常拦截 |

## 2026-11-29

| 时间 | 类型 | 修复内容 |
|---|---|---|
| 08:23 | 重大修复 | 修复掌盟「发现-活动」页 -1000 打不开：`\|\|jcc.qq.com^`（41 号源）把腾讯游戏活动 H5 依赖的 `jcc.qq.com`（CNAME 到腾讯 CDN）误拦。加入 `BLOCK_OVERBLOCK_ROOTS` 源头排除；`gdt.qq.com`、`iadsdk.apple.com`、`doubleclick.net` 等广告域照常拦截 |
| 16:40 | 重大修复 | 修复两个网站打不开：`artificialanalysis.ai` 裸域被 `0.0.0.0` 规则误拦；`boxer.baidu.com` CNAME 到 `mbd.n.shifen.com` 被整域误拦。两项均加入 `BLOCK_OVERBLOCK_ROOTS` 源头排除 |
| 17:08 | 重大修复 | 修复 `arena.ai`（原 lmarena.ai）打不开：`0.0.0.0 arena.ai` 与 `0.0.0.0 lmarena.ai` 两条 hosts 式裸域规则整域误拦。源头排除这两条，保留 `arenamaipu-casino.com`、`crypto-arena.ai` 等赌博/加密货币规则不动 |

## 2026-11-30

| 时间 | 类型 | 修复内容 |
|---|---|---|
| 01:36 | 重大修复 | 修复 DeepSeek App「对话加载失败」：`\|\|deepseek.com^` 整域规则把 `chat.deepseek.com`（主 API）及 `hif-*` 推理域全部拦成 `0.0.0.0`。主域下无广告子域，整域加入 `BLOCK_OVERBLOCK_ROOTS` 放行；985 条 `ai-deepseek.com` 等仿冒钓鱼域继续拦截 |

## 2026-12-01

| 时间 | 类型 | 修复内容 |
|---|---|---|
| 17:49 | 重大修复 | 修复微信小程序「pd企画观影」提示「当前网络不稳定」：图片域 `image.xiaobaoming.com` CNAME 到七牛调度域 `allcdn.lv2.qnydns.com`，后者被整域规则拦成 `0.0.0.0`（CNAME 连坐误伤）。该规则未拦到任何广告，源头整域剔除 |
| 20:55 | 重大修复 | 修复米家 App「设备照片加载不出」：照片域 `cnbj1.fds.api.xiaomi.com` / `cdn.fds.api.xiaomi.com` / `cdn-thumb.fds.api.xiaomi.com` 被 `\|\|api.xiaomi.com^` 等 4 条规则连坐误拦。四项全部源头排除；`sdkconfig.ad.xiaomi.com`、`sentry.d.xiaomi.net` 等广告/追踪子域照常拦截 |

## 2026-12-05

| 时间 | 类型 | 修复内容 |
|---|---|---|
| 21:18 | 重大修复 | 修复 Apple 播客卡顿：音频链路 `file.cdn.firstory.me` → `nrt57-p6.cloudfront.net` → `3.169.5.57`，该 AWS 东京节点 IP 被威胁情报源收录，解析被改成 `0.0.0.0`，音频间歇性连不上。该 IP 为 AWS 共享 CDN 节点，源头精确剔除单条，同段其他 IP 未收录无需处理 |

## 2026-12-08

| 时间 | 类型 | 修复内容 |
|---|---|---|
| 23:10 | 误拦修复 | 中国联通 App 安全验证页报「系统或网络异常」：联通主域全部放行，真凶是腾讯云验证码域 `turing.captcha.qcloud.com` 被广告源整域拦截，验证码拿不到。源头精确剔除该域，日志时刻与用户截图完全吻合 |

## 2026-12-09

| 时间 | 类型 | 修复内容 |
|---|---|---|
| 11:30 | 重大修复 | 联通验证仍失败，深挖发现只删 `turing.captcha.qcloud.com` 不够：该域 CNAME 到 `ins-taraok4w.ias.tencent-cloud.net`，广告源同时收录了 CNAME 目标，AGH 按 CNAME 目标拦截。将 `*.ias.tencent-cloud.net`（腾讯验证码实例域）整族源头排除；腾讯后台上报仍由 `mdt.qq.com` 入口域强制拦截 |
| 11:51 | 重大修复 | 按查询日志全量审计，再修 5 条 CNAME 目标误伤：`configuration-lb.ls-apple.com.akadns.net`（iOS 定位服务配置，半小时被拦 26 次）、`init-p01md-lb.push-apple.com.akadns.net`（Apple 推送初始化）、`jtrn.is.autonavi.com.gds.alibabadns.com`（Apple 地图/高德 CDN）、`newloc.map.n.shifen.com`（百度地图定位）、`douyincdn.com.230b2a2545cfa773.queniubg.com`（抖音直播/视频拉流 CDN）。三档规则重新生成，误伤域 0 命中 |

## 2026-12-11

| 时间 | 类型 | 修复内容 |
|---|---|---|
| 17:30 | 重大修复 | 酷安/微信广告漏拦根因修复：源 02（天影ADS白名单）把 `rmonitor.qq.com`、`snowflake.qq.com`、`tracking.miui.com` 等广告上报域写成 `@@` 放行，合并算法「白名单优先」把它们从 20+ 个黑名单源中整体剔除，750 万档一条不剩。新增 `BAD_ALLOW_CONFLICT`（2338 域）从白名单剔除，并恢复被「全量还原」清空的 41 个父域剔除项；支付/登录/实名认证等 20 个核心功能域保持放行 |
| 21:20 | 重大修复 | 高德地图误杀（App 报「设备网络不畅」「没有合适的方案」）：`restapi.amap.com`（路线规划/POI 核心 API）、`restsdk.amap.com`（SDK 接口）、`store.is.autonavi.com`（应用分发）被自动扫描误判为「白名单污染」补进拦截清单。新增 `USER_ALLOW` 误杀放行机制（最高优先级），只放行这 3 个精确域，`optimus-ads.amap.com`、`logs.amap.com`、`adashx.ut.amap.com` 等广告统计子域继续拦截 |
| 22:10 | 重大修复 | 41 号源（trli-Pro，240MB）连续 6 天未更新：`fetch_one` 把文件体积硬编码为 `258925616`，源站已变为 `250778148`，Range 分片最后一片永远超界 → 每轮判定失败并沿用旧缓存，规则停留在 `20261205-5`（源站已 `20261211-2`，少 46,902 条）。同时 `fetch_large_range` 先 `open(out,'wb')` 清空再下载，失败会留下半截零字节文件。改为：① HEAD 动态取 `Content-Length`/`Last-Modified`，永不写死；② 下载写 `.part`，全片校验通过才 `os.replace` 原子替换；③ 版本戳一致直接跳过，避免重下 240MB；④ Actions 增加 `data/raw` 缓存，增量拉取 |
| 22:32 | 调整 | 更新频率 6 小时 → 4 小时（对齐源站每天 2-4 次的发布节奏；6 小时边际收益低、8 小时起明显滞后）。watchdog 阈值同步改为 5 小时（4 小时一轮 + 1 小时容错），防止定时任务被 GitHub 丢弃后长时间不更新 |
| 22:32 | 新增 | 源健康度检查：`meta.json` 新增 `sources` 字段，逐源记录本轮是否成功、字节数、连续失败轮数。某源连续 ≥3 轮未成功更新时，Actions 输出 `::warning::` 显式告警。起因：41 号源曾连续 6 天拉取失败但每轮"正常结束"，无任何可见信号 |
