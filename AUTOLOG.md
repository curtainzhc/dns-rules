# 自动更新日志

GitHub Actions 每 6 小时自动拉取、清洗、去重合并规则，逐条记录每次实质变化。人工功能里程碑见 [CHANGELOG.md](CHANGELOG.md)。

**阅读说明**：表格按北京时间**正序**（旧的在上、新的在下）。「全量」列 = 合并去重后的全量版条数（± 为相对上一轮增减）；「精简版」列 = 从全量按价值重切后的条数，`750万` 恒定不变（这正是「补满不硬截断」）。「本次变化」列只列变动最大的 2 个源，±0万 表示该源微调、条数基本不变。

## 源名对照（表内缩写 → 全称）

| 表内缩写 | 全称 / 含义 |
|---|---|
| trli-Pro | AdHosts-Pro 全球黑名单（41号，超大源，占全量大头，≈800万条） |
| hagezi-tif | hagezi Threat-Intelligence Feeds 威胁情报源（21号） |
| hagezi-gambling / gamblin | hagezi 赌博网站源（23号） |
| hagezi-pro / Ultimate / AntiPir / DoH绕过 | hagezi 系列：Pro / 终极 / 反盗版 / DoH-VPN-代理绕过 |
| 1Hosts-Xtra / Lite | 1Hosts 综合 hosts 源（Xtra 激进版 / Lite 轻量版） |
| OISD-Big / Small | OISD 综合拦截大/小列表 |
| PhishingArmy / Phishing-Phish | 钓鱼网站名单（PhishingArmy / PhishTank） |
| EasyList-China / Lithuania | EasyList 中文 / 立陶宛广告规则 |
| AdRules-plus / DNS | AdRules 增强版 / DNS 版 |
| anti-AD / GOODBYEADS / 217heidai / dnshosts-all | 国内广告规则源 |
| hagezi-DoH绕过 | DoH/VPN/代理绕过检测源 |

## 更新记录

| 时间(北京) | 全量 | 精简版 | 本次变化 |
|---|---|---|---|
| 11-24 12:17 手动 | 11,452,783 +0万 | 499,998 | trli-Pro ±0；hagezi-tif ±0 |
| 11-24 16:22 | 11,305,162 -15万 | 499,998 | trli-Pro -15万；OISD-Big ±0 |
| 11-25 05:56 | 11,322,752 +2万 | 499,998 | hagezi-tif -104万；trli-Pro +72万 |
| 11-25 14:58 | 10,960,181 -36万 | 499,998 | trli-Pro -19万；hagezi-tif -15万 |
| 11-25 18:28 手动 | 11,471,447 | **2,300,000** | 精简版扩容至 230 万 |
| 11-26 00:38 手动 | 10,990,723 -48万 | 7,500,000 | hagezi-tif -110万；trli-Pro +45万（精简版提升至 750 万） |
| 11-26 09:47 | 11,151,874 +16万 | 7,500,000 | hagezi-tif +25万；trli-Pro -6万 |
| 11-26 10:17 | 11,151,903 +0万 | 7,500,000 | anti-AD ±0；GOODBYEADS 拦截 ±0 |
| 11-26 13:45 手动 | 11,155,227 +0万 | 7,500,000 | trli-Pro ±0；hagezi-DoH绕过 ±0 |
| 11-26 14:38 手动 | 11,852,025 +70万 | 7,500,000 | 1Hosts-Xtra +59万；hagezi-AntiPiracy +6万 |
| 11-26 15:37 手动 | 11,852,026 +0万 | 7,500,000 | EasyList-China ±0 |
| 11-26 16:01 手动 | 11,852,156 +0万 | 7,500,000 | 217heidai ±0；trli-Pro ±0 |
| 11-27 00:50 | 11,856,967 +0万 | 7,500,000 | trli-Pro +6万；hagezi-tif -5万 |
| 11-27 01:21 | 11,857,215 +0万 | 7,500,000 | PhishingArmy ±0；OISD-Big ±0 |
| 11-27 09:44 | 11,898,272 +4万 | 7,500,000 | hagezi-gambling +2万；hagezi-tif +1万 |
| 11-27 09:58 | 11,898,272 | 7,500,000 | 规则无实质变化 |
| 11-28 00:34 | 11,878,949 -2万 | 7,500,000 | hagezi-tif +7万；hagezi-gambling -3万 |
| 11-28 01:01 | 11,879,148 +0万 | 7,500,000 | hagezi-tif ±0；hagezi-pro ±0 |
| 11-28 09:27 | 11,878,515 -0万 | 7,500,000 | hagezi-tif -6万；dnshosts-all +3万 |
| 11-28 09:42 | 11,878,515 | 7,500,000 | 规则无实质变化 |
| 11-28 12:36 手动 | 11,878,357 -0万 | 7,500,000 | PhishingArmy ±0；AdGuard-DNS ±0 |
| 11-28 23:29 | 11,721,336 -16万 | 7,500,000 | hagezi-tif -24万；trli-Pro +7万 |
| 11-29 07:41 | 11,724,275 +0万 | 7,500,000 | hagezi-tif ±0；hagezi-gambling ±0 |
| 11-29 08:04 | 11,138,141 -59万 | 7,500,000 | 1Hosts-Xtra -59万；trli-Pro ±0 |
| 11-29 15:18 | 11,747,066 +61万 | 7,500,000 | 1Hosts-Xtra +59万；trli-Pro +2万 |
| 11-29 15:59 | 11,747,030 -0万 | 7,500,000 | AdRules-plus ±0；hagezi-pro ±0 |
| 11-30 04:28 | 11,798,199 +5万 | 7,500,000 | hagezi-tif +17万；trli-Pro -12万 |
| 11-30 04:55 | 11,798,417 +0万 | 7,500,000 | PhishingArmy ±0；OISD-Big ±0 |
| 11-30 16:09 | 11,726,065 -7万 | 7,500,000 | trli-Pro -8万；hagezi-Ultimate ±0 |
| 11-30 17:02 | 11,726,066 +0万 | 7,500,000 | EasyList-China ±0 |
| 12-01 09:56 | 11,710,168 -2万 | 7,500,000 | trli-Pro +17万；hagezi-tif -17万 |
| 12-01 11:13 | 11,710,158 -0万 | 7,500,000 | PhishingArmy ±0；Phishing-PhishTank ±0 |
| 12-02 ~ 12-03 | —（断更） | — | `update_rules.py` docstring 缺闭合引号致 SyntaxError，6 次 Actions 全部失败，未更新；服务器 12-02 手动推送的 mdt 规则仍生效 |
| 12-03 18:24 补跑 | 11,864,581 | 7,500,000 | 修复脚本后手动触发，境外 runner 拉全 89 源；全量 11,864,581，精简版精确 750 万，FORCE_BLOCK 四条全命中、误伤域源头全排除，已推送服务器（三文件统一 7500001 行、AGH 实时 7500001、ECS 保持开启）。详见 [CHANGELOG.md](CHANGELOG.md) 12-03 条 |
| 12-04 14:52 | 11,952,147 +9万 | 7,500,000 | hagezi-tif +15万；trli-Pro -6万 |
| 12-04 15:52 | 11,952,157 +0万 | 7,500,000 | OISD-Big +0万；EasyList-China +0万 |
| 12-04 16:11 | 11,874,542 -8万 | 7,500,000 | trli-Pro -8万；hagezi-pro +1万 |
| 12-05 01:04 | 11,908,518 +3万 | 7,500,000 | trli-Pro +20万；hagezi-tif -18万 |
| 12-05 04:47 | 11,906,176 -0万 | 7,500,000 | trli-Pro -0万；OISD-Big -0万 |
| 12-05 05:14 | 11,906,176 | 7,500,000 | 规则无实质变化 |
| 12-05 12:22 手动 | 11,913,095 +1万 | 7,500,000 | hagezi-tif +0万；trli-Pro +0万 |
| 12-05 15:44 | 11,874,063 -4万 | 7,500,000 | trli-Pro -4万；PhishingArmy -0万 |
