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
| 16:20 | 重大修复 | 修复 Apple 账户恢复验证失败：截图"验证失败·连接服务器时出现问题"，日志实证 16:08:13/16:08:37 `odin-signals.apple.com` 被 `||odin-signals.apple.com^`（hagezi Apple 原生追踪源）拦截。该域实为 Apple ID 风控/设备信号上报接口，账户恢复与 Apple 支持诊断依赖它（规则源 issue #4209 亦确认拦它会卡在诊断采集中间）。精确剔除单条，iadsdk/api-adservices 等广告域保持拦截，750 万/50 万两档同步重生成 |
| 16:58 | 重大修复 | 修复中国联通 App 重置密码报「系统或网络异常【9999】」：日志实证 16:50:23/16:50:45 `msv6.wosms.cn` 被 `||msv6.wosms.cn^` 拦截，与点"下一步"时刻吻合。该域为联通一键登录/本机号码认证服务，重置密码需用它校验本机号；同期 loginxx/loginxhm/loginhl.10010.com 等主域均正常放行。精确剔除单条，wosms.cn 主域及其他子域规则不动，750 万/50 万两档同步重生成 |
| 17:45 | 重大修复 | 修复 Apple 双重认证短信验证码提交报「验证失败·连接服务器时出现问题」：日志实证 17:44:26 `appleid.cdn-apple.com` 被 `||com.w.kunluncan.com^` 按 CNAME 目标连坐拦截（网宿 CDN 通用目标），同期 account.apple.com/gsa.apple.com 均放行。精确剔除单条 CNAME 目标，其他 `*.w.kunluncan.com` 广告子域规则全部保留，750 万/50 万同步重生成 |
| 19:38 | 重大修复 | 修复 App 更新 + Apple 双重认证连续报「验证失败」：日志实证 19:38:33 `init-kt.apple.com` 被 `0.0.0.0 init-kt.apple.com`（hosts 式整域规则）拦截，与两张截图时刻吻合。该域属 Apple 设备初始化/激活链路（同源 init-kt-prod.ess.apple.com 为初始化配置入口），同期 gsa-gpk/gateway.icloud/bag.itunes/configuration.ls 均放行、仅此一条被拦。精确剔除单条，Apple 广告域 iadsdk/api-adservices 保持拦截，750 万/50 万同步重生成 |
