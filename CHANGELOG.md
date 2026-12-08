# 更新历史

本项目全部变更记录，按北京时间（UTC+8）正序排列。仓库共 45 次提交，其中包含 GitHub Actions 每次重建规则产物的自动提交，以下按功能里程碑归纳。

## 2026-11-23

| 时间 | 类型 | 更新内容 |
|---|---|---|
| 13:39 | 初始化 | 创建仓库，首次自动合并去重规则订阅（初版 50 万条） |
| 14:08 | 结构 | 上传规则数据与脚本文件（暂未含自动更新 workflow） |
| 14:56 | 自动化 | 新增 GitHub Actions 自动更新 workflow（每 6 小时定时 + 手动触发） |
| 15:02 | 功能 | 改为全量规则，去掉 50 万裁剪；同步更新 README |
| 15:12 | 优化 | 全量订阅链接改用 gh-proxy 加速通道（规避 jsDelivr 20MB 单文件限制） |
| 15:54 | 规则源 | 新增 6 个规则源：hagezi DoH 绕过 / AdGuard DNS / AdGuard 钓鱼 / OISD Big / hagezi Fake / hagezi Hoster（最终采用 5 个，Ultimate 未纳入） |
| 15:58 | 文档 | 精简 README 为纯项目说明 |
| 16:01 | 功能 | 新增 60 万条精简版规则订阅 |
| 16:15 | 调整 | 精简版口径改为「拦截 + 白名单合计 60 万」 |
| 16:24 | 优化 | 精简版改为价值精选：安全源全部纳入，剔除赌博/成人；主流追踪域提为必保 |
| 16:51 | 文档 | 补充「规则来源与致谢」章节，列出全部引用源与作者项目地址 |
| 17:34 | 修复 | 恢复 dnshosts-all 源纳入（此前因空缓存失效），并修复慢速数据流下载卡死导致单源拖死整轮更新的问题 |
| 17:41 | 调整 | 精简版从 60 万调整为 50 万条 |
| 18:01 | 调整 | 精简版补足至文件 50.04 万，抵消 AdGuard Home 合并去重损耗 |
| 18:18 | 修复 | 修复白名单把 google/doubleclick/facebook/tiktok/yahoo 等广告父域误放行的问题，测试站域名覆盖率从 59/127 提升到 127/127 |
| 18:31 | 修复 | 清理 dnshosts-all 源混入的 55 个公共 DNS 服务器地址（DNS 分流配置残留），避免误拦公共 DNS |
| 18:40 | 调整 | 精简版降至 49.9 万，为订阅 App 的 50 万硬上限留出余量 |
| 18:47 | 调整 | 精简版恢复精确 50 万条 |
| 18:55 | 定稿 | 精简版保持精确 50 万（价值精选、赌博剔除、测试站 127/127 全覆盖） |
| 20:28 | 修复 | 复核 turtlecute 测试 15 个未拦截项，清除 4 个白名单误放行（g.doubleclick.net / media.net / sentry-cdn.com / 112.2o7.net 及其精确子域），主流广告统计域恢复拦截 |
| 22:21 | 重大更新 | 新增 41 号源 trli-Pro（AdHosts-Pro 全球黑名单，247MB / 1134 万条）。全量版从 328 万跃升至 **1147 万条 / 256MB**；精简版仍精确 50 万，测试站 127/127 全覆盖。配套改造：① 新增单竖线 `\|域名^` 格式解析；② 来源追踪由 set 改为位掩码 int，内存峰值从爆 8GB 降到 5.6GB，规避 OOM；③ 大源改用 HTTP Range 32 分片并行下载；④ 全量文件超 Git 100MB 限制，改由 Actions 自动上传 `full-rules` Release，订阅地址随之更换 |
| 22:37 | 调整 | 精简版改为**纯拦截精确 50 万条、不再含白名单**（原为拦截 48.8 万 + 白名单 1.2 万）。白名单 `allow.txt` 保留，仅供全量版可选订阅 |
| 23:11 | 重构 | 精简版取法一度改为按类别子池取满（已废弃，见 23:31） |
| 00:13 | 调整 | 精简版从精确 50 万降至 **49.9 万**，为订阅 App 的 50 万硬上限留 1000 条余量——此前 50 万条目在 App 端触发「规则数量超过上限（500000 条）」报错。取法/类别构成不变 |
| 00:34 | 调整 | 精简版从 49.9 万改为 **49.99 万**（即 50 万上限减 100 条）——用户要求只减 100 条而非 1000 条。取法/类别构成不变 |
| 05:39 | 调整 | 精简版加 98 条，从 49.99 万增至 **499,998 条**（50 万上限减 2 条）。取法/类别构成不变 |
| 12:10 | 功能 | 新增 **AUTOLOG.md 自动更新日志**：每次 Actions 构建自动对比新旧 meta，逐条记录全量/精简版/白名单条数增减及各源变化明细，无需人工维护 |
| 23:31 | 重大修复 | 精简版恢复「按重要性/价值排序挑前 50 万」，类别仅作标注。定位并修复两个关键 bug：① **价值排序失效**——`LITE_VALUE` 键是字符串而 `src_of` 存了 int，`LITE_VALUE.get(int)` 永远返回默认值 3，导致所谓价值排序实为无差别截断，国内广告只进 26 万；修正为存字符串编号后，国内广告 30.4 万全部纳入。② **主流大厂父域误放行**——白名单源把 qq.com/weixin/baidu/jd/taobao/bytedance/sogou/163/sohu 整片放行，旗下广告子域（ad.qq.com 等）全被放过；剔除这 9 个父域放行、保留具体子域白名单后，腾讯/微信/抖音等主流 App 广告可被拦截。精简版仍精确 50 万、纯拦截无白名单；全量版增至 1147.1 万条 |

## 当前状态（2026-11-26）

- **全量版**：约 1159 万条（11,588,618）/ 约 258MB，保留全部规则，不入库，由 Actions 上传到 `full-rules` Release
- **精简版**：纯拦截 7,500,000 条，不含白名单，每轮从全量按价值重切（价值 0 必保 > 1 国内广告/设备原生/隐私 > 2 安全 > 3 威胁情报/国际广告/综合 hosts/赌博）。类别只作标注；成人无独立源天然不拦；赌博按价值 3 正常参与，不做类别剔除。项目与服务器统一此档
- **白名单**：约 1.2 万条（12,015），仅供全量版可选订阅（精简版无需）
- **自动更新**：GitHub Actions 每 6 小时无人值守更新 + watchdog 看门狗每 2 小时兜底；Actions 直连 scp 推送到服务器，热刷新零中断；源清单 `urls.txt` 新增源自动纳入
- **数据源**：89 个开源规则源（15 号因 WAF 拦截页跳过，41 号 trli-Pro 为超大全球黑名单，42 号 EasyList-China，43–90 为 hagezi/官方推荐等源）
- **服务器**：DoH/DoT 加密入口 `[DNS服务域名]`，6 个加密 DoH 上游并行 + 乐观缓存，IPv6 开启、ECS 开启（按客户端 /24 子网调度，修复掌盟等活动页 CDN 跨网错配）、DNSSEC 关闭

## 2026-11-26

| 时间 | 类型 | 更新内容 |
|---|---|---|
| 08:01 | 重大修复 | 修复 App Store / iCloud / Apple Music 打不开：07:37 轮自动更新引入的 `||akadns.net^` 整域 CDN 规则，把 Apple 依赖的 Akamai CDN（CNAME 到 akadns.net）全部误杀成 `0.0.0.0`。在 `update_rules.py` 新增 `BLOCK_CDN_ROOTS`（akadns/cloudfront/azure/fastly/amazonaws 等 14 个根域），只剔除「整域 CDN 一把梭」规则，旗下具体广告子域（如 `a1.adformnet.akadns.net`）全部保留。规则数仍 750 万，去广告能力不变；同时清理服务器上临时加的苹果 user_rules 冗余白名单，源头已根治无需兜底 |

## 2026-11-28

| 时间 | 类型 | 更新内容 |
|---|---|---|
| 23:52 | 重大修复 | 根治百度主站打不开：`||a.shifen.com^` 是 `www.baidu.com` 的 CNAME 目标，整域拦截误杀百度主站。此前只在服务器临时剔除，云端 `update_rules.py` 未同步，每 6 小时自动更新又把误伤带回（23:30 轮复发）。本次把 `a.shifen.com` 加入云端 `BLOCK_OVERBLOCK_ROOTS` 源头排除（提交 `ae796ab`），并清除服务器站点文件/黄金备份/filter 中的该条规则；因热刷新存在「文件已换但内存引擎未替换」的死锁，重启 AdGuard 重新加载干净规则。最终规则数 750 万，`www.baidu.com` 恢复真实 IP，`a.shifen.com` 整域不再拦截，而 `img.a.shifen.com`、`hm.e.shifen.com`、`collector.n.shifen.com` 等具体广告子域照常拦截——去广告能力不变。ECS 保持开启 |
| 23:59 | 修复 | 修复配置检测页误报「正在使用 LuckDNS」：原逻辑在本机一次性探测未命中时，只要该公网 IP 在 querylog 里有过加密查询记录（含删除描述文件前的历史残留、IP 被复用等情况）就判成功。改为**只有实时探测命中（`used=true`）才判「正在使用」**；历史记录降级为灰色参考提示，不再作为成功依据。`index.html` / `check.html` 同步修复并推送到服务器 |

## 2026-11-29

| 时间 | 类型 | 更新内容 |
|---|---|---|
| 08:23 | 重大修复 | 修复掌盟「发现-活动」页 -1000 打不开：`||jcc.qq.com^`（来自 41 号源 trli-Pro）把腾讯游戏活动 H5 依赖的 `jcc.qq.com`（解析到 `cloud.tc.qq.com`/`legopic2.tdnsv6.com` 腾讯 CDN）误拦。把 `jcc.qq.com` 加入云端 `BLOCK_OVERBLOCK_ROOTS` 源头排除（提交 `1f0fcdeac0`），服务器站点/黄金备份剔除该条；热刷新再次出现内存未替换死锁，重启 AdGuard 加载干净规则。最终 `jcc.qq.com` 解析到真实 IP、活动页恢复，而 `gdt.qq.com`/`iadsdk.apple.com`/`doubleclick.net`/`hm.e.shifen.com` 等具体广告域照常拦截——去广告能力不变。ECS 保持开启 |
| 08:58 | 功能修复 | 恢复掌盟开屏广告拦截：查明开屏广告素材走 `pgdt.gtimg.cn`（广点通素材 CDN，CNAME `pgdt.tc.qq.com`），而规则库只有 `pgdt.ugdtimg.com`、漏了 `.cn` 这个域。新增 `FORCE_BLOCK` 强制补充机制，把 `||pgdt.gtimg.cn^` 置顶注入精简版并从价值尾部等量移除，保持 750 万恒定（提交 `aefe4d008d`）；服务器 user_rules 同步写入保证即时生效、不受自动更新影响。实测 `pgdt.gtimg.cn` 返回 0.0.0.0，`jcc.qq.com`/`game.gtimg.cn`/`mlol.qt.qq.com` 等活动页域名仍为真实 IP——开屏广告被拦且活动页不受影响 |
| 11:45 | 功能修复 | 拦截微信小程序开屏广告：日志证实广告素材走 `mmbizwxadpobcos-bak-v11-1258344707.cos-dualstack.ap-shanghai.myqcloud.com`（微信广告专用 COS 素材仓，11:40 被查询 9 次且放行）。该域是广告专用、拦它不影响小程序正常功能；而 `mmbiz.qpic.cn`（微信通用图片域）绝不能拦，否则公众号/小程序图片全裂。因域名带版本号 `bak-v11` 和 appid、会随素材批次轮换，故只写入服务器 user_rules（独立于订阅、不受自动更新冲掉），未加入 FORCE_BLOCK。重启 AdGuard 加载后实测：广告 COS 域返回 0.0.0.0、命中新规则，`mmbiz.qpic.cn`/`servicewechat.com` 等正常域仍为真实 IP，其他广告照拦 |
| 16:40 | 重大修复 | 修复两个网站打不开：`artificialanalysis.ai`（AI 模型跑分站）裸域被 `0.0.0.0 artificialanalysis.ai` 误拦；`boxer.baidu.com` CNAME 到 `mbd.n.shifen.com` 被整域误拦。均加入云端 `BLOCK_OVERBLOCK_ROOTS` 源头排除（提交 `bd850504a6`）。**关键教训**：此前修复只改了站点 `rules-lite.txt` 和黄金备份，但 AdGuard 实际加载的是 `work/data/filters/1795611427.txt`，热刷新死锁导致站点改了内存没改——此次三个文件全部剔除并重启。实测两站恢复真实 IP（`artificialanalysis.ai`→76.76.21.21、`boxer.baidu.com`→183.2.172.69），`hm.e.shifen.com`/`gdt.qq.com`/`pgdt.gtimg.cn` 等广告照拦，规则数 7499999，ECS 保持开启 |
| 17:08 | 重大修复 | 修复 `arena.ai`（原 lmarena.ai，AI 模型竞技场 LMArena）打不开：`0.0.0.0 arena.ai` 与 `0.0.0.0 lmarena.ai` 两条 hosts 式裸域规则整域误拦。加入云端 `BLOCK_OVERBLOCK_ROOTS` 源头排除，服务器三个文件（站点/黄金备份/1795611427）各精确删除这 2 行——保留 `arenamaipu-casino.com`/`crypto-arena.ai` 等赌博/加密货币规则不动。验证发现 user_rules 的 `@@` 白名单压不过过滤器 hosts 式规则、热刷新再次死锁（refresh 90 秒超时），故重启 AdGuard（PID 81594→82436）加载干净规则。实测 `arena.ai`→104.18.15.206、`lmarena.ai`→108.160.172.1 真实 IP，`pgdt.gtimg.cn`→0.0.0.0 广告照拦，规则数 7499997（下轮自动更新从母集补满且源头已排除不复发），ECS 保持开启 |

## 2026-11-30

| 时间 | 类型 | 更新内容 |
|---|---|---|
| 01:36 | 重大修复 | 修复 DeepSeek App「对话加载失败」：`||deepseek.com^` 整域规则把 `chat.deepseek.com`（主 API）及 `hif-leim`/`hif-dliq.deepseek.com`（推理域）全部拦成 0.0.0.0。日志显示 01:34:43–52 这三个域被连续查询并拦截，正是对话加载失败时刻。加入云端 `BLOCK_OVERBLOCK_ROOTS` 源头排除（主域下无广告子域，整域放行安全），服务器三个文件各精确删除这 1 行——保留 985 条 `ai-deepseek.com`/`chat-deepseek.com` 等仿冒钓鱼域继续拦截。热刷新仍需重启，重启 AdGuard（PID 82441→84213）加载干净规则。实测 `chat.deepseek.com`→116.205.40.113/114 真实 IP、`hif-*` 三域不再被拦，而 `ai-deepseek.com`→0.0.0.0、`pgdt.gtimg.cn`→0.0.0.0 照拦，规则数 7499996，ECS 保持开启 |

## 2026-12-01

| 时间 | 类型 | 更新内容 |
|---|---|---|
| 17:49 | 重大修复 | 修复微信小程序「pd企画观影」提示「当前网络不稳定」：其图片域 `image.xiaobaoming.com` CNAME 到七牛 CDN 调度域 `allcdn.lv2.qnydns.com`，而该域被规则 `||allcdn.lv2.qnydns.com^` 整域拦成 0.0.0.0（CNAME 连坐误伤，check_host 因不追踪 CNAME 链显示未拦，须以 querylog + 实测为准）。该规则近期日志只命中这一张图片域、未拦到任何广告，属低效+误伤规则。加入云端 `BLOCK_OVERBLOCK_ROOTS` 源头排除，服务器三个文件（站点/黄金备份/1795611427）各精确删除这 1 行。重启 AdGuard（PID 84218→94965）加载干净规则。实测 `image.xiaobaoming.com`→122.228.207.51 等真实 IP、`file.xiaobaoming.com`→真实 IP，而 `pgdt.gtimg.cn`→0.0.0.0 照拦，`chat.deepseek.com`/`arena.ai` 上轮修复保持，规则数 7500000（已自动补满），ECS 保持开启 |

| 20:55 | 重大修复 | 修复米家 App「设备照片加载不出、全是灰色占位图」：设备照片/缩略图走小米 FDS 图片域 `cnbj1.fds.api.xiaomi.com`/`cdn.fds.api.xiaomi.com`/`cdn-thumb.fds.api.xiaomi.com`，分别被 `||api.xiaomi.com^`（整域连坐，真实 IP 220.181.52.178 被拦成 0.0.0.0）、`||cdn.fds.api.xiaomi.com^`、`||cdn-thumb.fds.api.xiaomi.com^` 三条规则拦掉。这三条近期日志只命中小米自家图片域、未拦到任何广告，属低效+误伤规则。加入云端 `BLOCK_OVERBLOCK_ROOTS` 源头排除 4 项（`api.xiaomi.com` + 3 个 FDS 子域），服务器三个文件（站点/黄金备份/1795611427）各精确删除对应行。因首次只删整域规则、漏删 `cdn.fds` 独立规则导致复拦，二次定位后补删三条 FDS 规则并再次重启 AdGuard（PID 94970→95848→96143）。实测三个照片域均恢复真实 IP，`sdkconfig.ad.xiaomi.com`/`sentry.d.xiaomi.net`/`pgdt.gtimg.cn`→0.0.0.0 照拦，`chat.deepseek.com`/`arena.ai` 前轮修复保持，连续 2 次稳定，规则数 7499996，ECS 保持开启。**教训：同一服务的拦截规则可能有多条（整域 + 独立子域），删误伤时须 grep 同源全部规则一次性剔除，否则残留规则复拦** |

| 21:42 | 维护铁律固化 | 按用户要求，将两条铁律写入 `update_rules.py` 顶部注释，整条自动更新链路锁定：**① 保证拦截能力**——精简版保留全部高价值拦截（LITE_MUST 置顶 + 价值 1/2/3 分级），修误伤只从源头精确剔除误伤域、须确认未拦到真实广告且旗下广告子域不受影响，同一服务的多条规则（整域+独立子域）必须一次性 grep 全部剔除防复拦，每轮核对规则数与 FORCE_BLOCK/LITE_MUST 必保项；**② 补满不硬截断**——LITE_TOTAL 恒为 7500000，按价值分桶递补（误伤删除后空位由价值队列后面的规则自然顺延），FORCE_BLOCK 采用置顶加入+尾部等量移除保持总数恒定，严禁对母集硬切片凑数。同时修正脚本顶部过时的「裁剪50万」描述为「按价值精简」 |

## 2026-12-02

| 时间 | 类型 | 更新内容 |
|---|---|---|
| 12:37 | 功能新增 | iOS 描述文件下载页（`:8080` `index.html`）新增「IPv4 / IPv6 解析检测」卡片：同时查询双栈域名的 A（IPv4）与 AAAA（IPv6）记录，分别展示解析结果/耗时/是否被拦，并显示访问者出口 IP 类型（IPv4/IPv6）。后端 `server.py` 扩展 `dns_query` 支持 qtype 1/28、新增 `fmt_ipv6` 格式化、新增 `/api/dnscheck` 接口（一次返回 v4+v6+出口 IP）；前端加检测卡片，默认域名 www.qq.com，快捷键腾讯/淘宝/Cloudflare，智能判定「双栈正常 / 仅 IPv4（IPv6 未支持属正常）/ 仅 IPv6 / 都异常」。AGH 配置 `aaaa_disabled:false` 确认支持 AAAA，实测 www.qq.com/www.taobao.com/www.cloudflare.com 均双栈正常；无 AAAA 域名（如 baidu.com 裸域）返回空数组、显示为「无 AAAA」不误报。原 `/api/dnstest`、`/api/verify` 未受影响。部署：备份后上传两文件、`systemctl restart luckdns-site`（PID 67646→107043），本地与服务器 MD5 一致，接口实测通过 |
| 13:20 | 功能重构 | 按用户要求，下载页 DNS 检测升级为 gddns.org 风格「网络诊断中枢」**三个功能全上**：**① 服务状态（NET_CHECK）**——复用一次性随机域名探测 + `/api/verify`，绿/红徽章显示「受保护/未受保护」+ 连接协议；**② 协议栈分析（IP_STACK）**——IPv4/IPv6 切换，检测访问者出口地址并用**双数据源**标注地理归属；**③ EDNS 泄露测试（SEC_TEST）**——显示递归客户端 IP + ECS 支持结论 + 双数据源归属。后端 `server.py` 新增 `geo_ipapi`（ip-api.com：国家/省/市/ISP/AS/经纬度/时区/货币，≈商用 ip2region 源，带 QPS 兜底重试）、`geo_taobao`（淘宝 IP 库中文 ISP，失败回退 PConline，≈纯真社区源）、`geo_lookup`（双源聚合 + 6h TTL 缓存），新增 `/api/ipgeo`、`/api/stack`、`/api/edns` 三接口；前端替换原「IPv4/IPv6 解析检测」卡片为三个新卡片，双源地理表格含国家/省/市/区县/ISP/网络类型/时区/货币/经纬度，视觉对齐 gddns。ECS 状态优先读 AGH `dns_config`，面板 demo 模式读不到时回退已知常开配置并标注来源。实测三接口双源均正常（223.104.74.74→广东移动 / 8.8.8.8→美国 Google），headless 截图三卡片渲染无错位。当前沙箱（新腾讯云 [沙箱IP]，域名仍指向旧阿里云 [生产服务器IP] 未切）站点进程 PID 50078→51551，本地与站点 index.html MD5 一致（a69ad2f3…） |
| 13:35 | 部署上线 | 按用户要求把三个诊断功能传回**生产服务器（阿里云 [生产服务器IP]）**：备份 index.html/server.py（bak-diag3-20261202-133020）后 scp 上传，`systemctl restart luckdns-site`（PID 107048→107683），本地与远端 server.py/index.html MD5 完全一致。生产环境 AGH 真实运行，修正 `/api/edns` 从 `/control/dns_info` 的 `edns_cs_enabled` 字段读 ECS 状态（此前用的 `/control/dns_config` 只接受 POST 返回空），实测 ECS=True 来源="AdGuard Home 实时配置"。三接口生产实测通过 |
| 13:36 | 排查结论 | 排查「腾讯手机管家杨枝甘露信息流广告没拦住」：查 AGH 真实日志，广告域名 `mi.gdt.qq.com`/`win.gdt.qq.com`/`ipv4.gdt.qq.com`/`v2mi.gdt.qq.com`/`qzs.gdtimg.com`/`sdk.e.qq.com`/`h.trace.qq.com` 等**均已被规则拦截**（check_host=FilteredBlackList，dig 实测 0.0.0.0），素材 CDN `gdtimg.com`/`qzs.gdtimg.com` 也拦。用户手机出口 IP（223.104.74.158/120.235.75.211/112.97.241.65 等）12:27–13:36 持续有 DoH 查询，证明设备在用 LuckDNS。**结论：广告请求实际已被拦，仍看到广告是 App 缓存的历史素材 / 本地内置广告图 / 切换网络瞬间走了系统 DNS，非规则失效**。共用域名 `pp.myapp.com`/`rupload.qq.com`/`vid.qq.com`（应用宝/腾讯视频共用）未拦，强拦会误伤，保持不动。顺带核实苹果服务域 wps.apple.com/gateway.icloud.com.cn/apps.mzstatic.com 均 NotFilteredNotFound 正常放行、解析真实 IP，无误伤 |

| 21:40 | 误伤修复·广告补拦 | 排查「腾讯手机管家开屏广告（麦当劳/美团券/杨枝甘露）每次关后台重开都有」，用户质疑「别家规则更少却能拦」。深挖 AGH 真实日志：广点通核心域名 `api.e.qq.com`/`sdk.e.qq.com`/`ad.qq.com`/`pgdt.gtimg.cn`/`rdelivery.qq.com`/`trace`/`report`/`beacon.qq.com` 均已拦，但截图时刻（18:24–18:26）设备正在查 `oth.eve.mdt.qq.com`(54条)/`oth.str.mdt.qq.com`(33条)/`sq.bls.mdt.qq.com`(4条)——**该广告改走 mdt.qq.com 系列下发/上报**（CNAME 到 `ias.tencent-cloud.net`，纯后台通道，非用户可见功能）。核实 `ad.gtimg.com`/`www.qqad.com`/`simage.gtimg.cn` 近 24h 查询量为 0（不走这些，未纳入避免误伤）；`fclouddns.net`（腾讯全系 HTTPDNS，736 条）拦截会拖慢微信/QQ，**不动**。`update_rules.py` 的 `FORCE_BLOCK` 新增三条 mdt 精确子域，沿用「置顶加入 + 尾部等量移除」保持 750 万恒定、不硬截断；生产三文件（`rules-lite.txt`/`gold-750w.txt`/`1795611427.txt`）备份后用脚本在 `||pgdt.gtimg.cn^` 锚点后插入三条、尾部等量删 3 条 zzzzz 低价值规则，插入前后行数完全一致。重启 AGH（pid 111105）后 check_host 实测三条 `FilteredBlackList`、dig 返回 0.0.0.0；微信/QQ/苹果正常域（`mp.weixin.qq.com`/`wxapp.tc.qq.com`/`www.qq.com`/`www.apple.com`）全部 NotFilteredNotFound 放行，无误伤。遵守两条铁律：拦截能力不下降、补满不硬截断 |

## 2026-12-03

| 时间 | 类型 | 更新内容 |
|---|---|---|
| 18:20 | 重大修复 | 修复自动更新链路停摆：`update_rules.py` 第 3 行模块 docstring 在 12-02 补拦 mdt 规则（commit `dbc89365`）时被塞入「维护铁律」注释、**漏了收尾的 `"""`**，导致第 145 行 `"""尝试单个 URL，成功返回 bytes，失败返回 None。"""` 被 parser 当成 docstring 结束符、后面中文变裸代码，触发 `SyntaxError: invalid character '，' (U+FF0C)`。结果 12-02、12-03 共 6 次 Actions（自动更新 + 看门狗）全部卡在「拉取原项目并合并去重」步骤、重试 3 次仍失败，日志断更在 12-01 11:13、规则未拉取新源。本次在第 17 行 `====` 后补上闭合 `"""`，本地 `py_compile` 通过；本地补跑一次验证：全量 11,864,581、精简版精确 7,500,000，FORCE_BLOCK 四条（`pgdt.gtimg.cn` + mdt 三条）全部置顶命中，9 个历史误伤域（`a.shifen.com`/`jcc.qq.com`/`deepseek.com`/`arena.ai`/`allcdn.lv2.qnydns.com`/小米 FDS 三条等）源头排除全部为 0。提交修复（commit `546d92e4`）后手动触发 Actions 补跑，由境外 runner 拉全 89 源生成最新规则并自动推送服务器 |

## 2026-12-05

| 时间 | 类型 | 更新内容 |
|---|---|---|
| 12:10 | 补拦广告 | 补拦优酷开屏广告（美团投放）：实测 querylog 中广告下发主域 `yk-ssp.ad.youku.com`(优酷广告 SSP)、`adx-core.youku.com`/`adx-open-service.youku.com`(优酷广告交易平台)、`dspadlogger.waimai.meituan.com`(美团广告投放日志) 均为 `NotFilteredNotFound` 漏拦——被拦的只是 `agoo-report.m.taobao.com`/`utoken.umeng.com` 等事后上报域，不影响广告显示。这四条源里本有 `||domain^` 规则，但价值排序落在 750 万之后被裁掉，故加入 `FORCE_BLOCK` 置顶强制注入。保留 `ykimg.alicdn.com`(优酷正常视频封面 CDN) 不拦，避免整站图片全裂。本地补跑验证：精简版精确 7,500,000，8 条 FORCE_BLOCK（pgdt+mdt三条+本次四条）全部命中，历史误伤域全部排除、不硬截断。服务器三文件先做 `.bak-ads-20261205-121122` 备份，提交（commit `c0672ed7`）后触发境外 Actions 拉全源补跑并推送，dig 验证四条返回 0.0.0.0、`ykimg.alicdn.com` 及误伤域放行、规则数 750 万、ECS 保持开启 |

## 2026-12-05（二）

| 时间 | 类型 | 更新内容 |
|---|---|---|
| 15:48 | HttpDNS反劫持 | 补拦优酷开屏广告后用户反馈"还是有"——复查发现三条广告下发域(`yk-ssp`/`adx-core`/`adx-open-service`)已全部命中 `FilteredBlackList`、dig 返回 0.0.0.0，广告却照常显示。根因：App 用 **HttpDNS** 拿真实 IP 直连，绕过 DNS 层。日志实证 `httpdns.alicdn.com`(18次)/`amdc.m.youku.com`(6次)/`ipv6-amdc.base.youku.com`(5次) 走 AGH 解析；而 `*.gds.alibabadns.com`/`*.danuoyi.*` 32个是 HttpDNS 返回的 CNAME 结果(拦之无效)。按用户"不止阿里系、其他也全拦都走系统DNS"要求，在 FORCE_BLOCK 置顶注入 **29 条 HttpDNS 入口**：来源=querylog实证3条 + 业界公认清单(HttpDNS.Block/Control D/PCDNFilter 三处交叉验证)26条，覆盖阿里/腾讯微信/百度/字节火山/美团京东/B站爱奇艺网易快手华为金山云YY。剔除：8条源库已收录的不重复加、`httpdns.bytedance.com`(bytedance.com 白名单父域冲突加了无效)、全部 IP-CIDR(语法不支持)、Apple `doh.dns.apple.com`(影响Apple ID/iCloud)。代价：所有App的CDN调度退化为普通DNS、个别视频/图片可能略慢；可删此块回退。本地补跑验证：精简版精确 7,500,000，FORCE_BLOCK 37条(8广告+29HttpDNS)全部命中，微信/淘宝/抖音/百度/优酷封面等正常域全部不误伤。服务器三文件先做 `.bak-httpdns-20261205-155054` 备份，提交(commit `d11a387e`)后触发境外 Actions 拉全源补跑推送，最终 dig 验证 29条HttpDNS返回 0.0.0.0、正常功能域放行、规则数750万、ECS保持开启 |

## 2026-12-05（三）

| 时间 | 类型 | 更新内容 |
|---|---|---|
| 17:08 | HttpDNS补全 | 用户追问清单来源，查证到几份清单同出 VirgilClyne/GetSomeFries 的 `HTTPDNS.Block` 源头(被 blackmatrix7/ios_rule_script 等引用)。用源头全集52域名对比当前规则，发现上一轮29条漏掉17条：`dig.zjurl.cn`/`dig-ec.bdurl.net`/`dns.wechat.com`/`doh.ptqy.gitv.tv`/`dotserver.douyucdn.cn`/`httpdns-browser.platform.dbankcloud.cn`/`httpdns-sdk.n.netease.com`/`httpdns.bcelive.com`/`httpdns.cctv.com`/`httpdns.kg.qq.com`/`httpdns.platform.dbankcloud.cn`/`httpdns.platform.dbankcloud.com`/`httpdns.zybang.com`/`httpdns1.cc.cdnhwc5.com`/`httpdnsvip.meituan.com`/`loacalhttpdns.caiyunapp.com`/`lofter.httpdns.c.163.com`。补齐后 FORCE_BLOCK 共54条(8广告+29HttpDNS+17补漏)。本地补跑验证：54条全部命中、精简版精确7,500,000、正常域零误伤。服务器三文件 `.bak-httpdns2-20261205-170847` 备份，提交(commit `4181b9dc`)后触发境外 Actions 补跑推送，重启AGH后验证54条返回0.0.0.0、正常功能域放行、规则数750万、ECS开启。注：此补全仍挡不住已缓存的开屏广告(本地缓存不走DNS)，只为覆盖业界完整HttpDNS清单 |

## 2026-12-05（四）

| 时间 | 类型 | 更新内容 |
|---|---|---|
| 21:18 | 误伤修复 | 用户反馈 Apple 播客总是卡顿、底部卡在"正在载入"。只读诊断：Apple 播客自身域(`podcasts.apple.com`/`amp-api.podcasts.apple.com` 等)全部未拦；真正音频链路为 `file.cdn.firstory.me`(Firstory Hosting 托管) → CNAME `media.cdn.firstory.me` → `d3mww1g1pfq2pt.nrt57-p6.cloudfront.net`(AWS 东京节点) → A 记录 `3.169.5.57/81/93/102`。其中 **`3.169.5.57` 命中威胁情报源的 `\|\|3.169.5.57^` IP 黑名单**，AdGuard 把该次解析整体改成 0.0.0.0，音频间歇性连不上、客户端重试换节点才恢复——日志实证 `file.cdn.firstory.me` 共 64 次查询中 61 次正常、3 次被此 IP 规则拦(20:54:54 集中触发)，正好解释"不是完全听不了而是总卡一下"。同段 81/93/102 本就未被收录，无需处理。按方案 A 在 `BLOCK_OVERBLOCK_ROOTS` 精确剔除单条 `3.169.5.57`(源头剔除、价值队列自动递补、总数恒定不硬截断)。本地重生成验证：精简版精确 7,500,000(文件 7,500,001 行含头)、`3.169.5.57` 命中 0、同段 22/7/90 保留。推送后触发 Actions 补跑回传服务器，dig 验证 `file.cdn.firstory.me` 不再返回 0.0.0.0、`3.169.5.57` 放行、规则数 750 万、ECS 保持开启。`open.firstory.me`(节目简介跳转链接)仍被拦但不影响收听 |

## 2026-12-08

| 时间 | 类型 | 更新内容 |
|---|---|---|
| 12:10 | 新增档位 | 项目新增**轻量版 50 万条**订阅档位（750 万主版保持不变、仍是默认订阅）。用户选定「生成一个订阅链接即可 + 保留 54 条强制拦截」。实现：`update_rules.py` 新增 `LITE_500K_TOTAL=500000`，`build()` 复用同一价值队列取前 50 万 + FORCE_BLOCK 54 条置顶 + 尾部等量移除，输出 `data/rules-lite-500k.txt`（500000 条、约 11MB、不含白名单），meta 增 `lite_500k_total`。本地重生成验证：50 万版精确 500000、FORCE_BLOCK 54 条全命中、误伤域(3.169.5.57/arena/jcc)为 0、主流广告域(doubleclick 99 条/pgdt/优酷/HttpDNS)覆盖正常、与 750 万版交集正好 500000(高价值子集)；750 万主版行数不变 7500001、全量/白名单不变。发布：Actions 上传 Release 增 `rules-lite-500k.txt`、推送段 scp 到服务器站点目录 `/opt/luckdns-site/`(不参与 AGH 主规则替换/热刷新)。订阅地址：`https://gh-proxy.com/https://raw.githubusercontent.com/curtainzhc/dns-rules/main/data/rules-lite-500k.txt`，站点备用 `http://[生产服务器IP]:8080/rules-lite-500k.txt`。README 同步更新 |

## 2026-12-08（二）

| 时间 | 类型 | 更新内容 |
|---|---|---|
| 20:49 | 改名 | 项目显示名改为 **Luck规则聚合**（README 标题与简介）。仅改文档显示名，GitHub 仓库名 `dns-rules` 与所有订阅链接均不变，设备无需重装 |

## 2026-12-08（三）

| 时间 | 类型 | 更新内容 |
|---|---|---|
| 23:10 | 误伤修复 | 中国联通 App 安全验证页报"系统或网络异常，请稍后重试"。只读诊断：联通主域(`10010.com` 等)全部放行、日志 138 条全 pass；真凶是第三方腾讯云验证码域 **`turing.captcha.qcloud.com`** 命中 `\|\|turing.captcha.qcloud.com^`(来自 hagezi HG + 1Hosts-Xtra 广告源)被拦成 0.0.0.0，安全验证拿不到验证码而失败。日志实证：该域在 23:05:48、23:03:58 被拦(客户端 223.104.88.178=用户手机)，与截图时刻 23:05 完全吻合。按用户"只修这一个"决定，在 `BLOCK_OVERBLOCK_ROOTS` 精确剔除单条(源头删除、价值队列递补、总数恒定不硬截断)。规则库另有 1184 条含 captcha 规则未动(多为真广告/一次性域，不贸然全放行)。本地重生成验证、推送回传旧阿里云 ECS 后 dig 验证放行 |

> 每次 `fix:` / `chore:` / `docs:` 提交后，GitHub Actions 都会自动重建规则产物并提交一条「自动更新规则」记录，确保线上订阅始终为最新合并结果。
