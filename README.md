# Luck规则聚合

## 项目简介

**这是什么**：Luck规则聚合是一个自动更新的 DNS 广告/追踪/恶意域名拦截规则订阅源，供 [AdGuard Home](https://github.com/AdguardTeam/AdGuardHome) 或手机 DNS App 直接订阅使用。

**解决什么问题**：单个规则源往往覆盖不全、还会失效。本项目把 **90 个开源规则源**（国内广告、隐私追踪、威胁情报、设备原生广告、钓鱼/恶意域名、区域广告等）自动拉下来，统一转换成 DNS 层格式，**全局去重合并**成一份全量母集，再从中按价值切出精简版，提供稳定的订阅地址。你只需订阅一个链接，就能用上几十个源合并后的效果。

**怎么用**：复制下方订阅地址，粘贴到 AdGuard Home 的「订阅」或手机 DNS App 的「自定义规则订阅」即可，规则会自动更新，无需手动维护。用全量版时请同时订阅白名单。

**核心特点**：

| 特点 | 说明 |
|---|---|
| 全自动 | GitHub Actions 每 6 小时无人值守更新，不依赖任何本地设备，源站更新后自动同步 |
| 多档订阅 | 全量（约 1188 万条，AdGuard Home 用，配 allow.txt）+ 精简 750 万 + 轻量 50 万 + 独立白名单，按设备算力选 |
| 持续合并 | 90 个源去重合成一个池；新增源只需改 `urls.txt`，无需动脚本 |
| 价值精选 | 精简版每次从全量按价值重切，高价值优先进，类别只作标注 |

> 误拦修复记录见 [CHANGELOG.md](CHANGELOG.md)。

## 订阅地址

共四个订阅源：**全量版 + 白名单必须成对订阅**；两档精简版为纯拦截，无需白名单。

**全量版（纯拦截约 1187 万条，约 263MB — 仅供 AdGuard Home，须配合下方白名单）：**
```
https://github.com/curtainzhc/dns-rules/releases/download/full-rules/rules.txt
```
> 全量文件约 263MB，超过 GitHub 单文件 100MB 限制，故不放仓库、改由 Actions 自动上传到 `full-rules` Release。

**白名单（必须与全量版同时订阅，放行优先级最高）：**
```
https://gh-proxy.com/https://github.com/curtainzhc/dns-rules/releases/download/full-rules/allow.txt
```
> 全量版不再内置白名单。若只订阅 rules.txt，部分正常服务（Apple 验证、联通一键登录等）会被父域规则连带拦截，请务必把 allow.txt 一起加入 AdGuard Home 的过滤器列表。

**精简版（纯拦截 7,500,000 条，不含白名单；约 164MB — 推荐给手机 DNS App / 本机服务器）：**
```
https://gh-proxy.com/https://github.com/curtainzhc/dns-rules/releases/download/full-rules/rules-lite.txt
```

**轻量版（纯拦截 500,000 条，约 11MB — 低配设备/只想拦主流广告）：**
```
https://gh-proxy.com/https://github.com/curtainzhc/dns-rules/releases/download/full-rules/rules-lite-500k.txt
```
> 轻量版含价值队列前 50 万条 + 11 条主流广告强制拦截，不含白名单。
> 两档精简版均为纯拦截、不含白名单，不需要也不建议再导入 allow.txt。

> 全量文件约 263MB 较大，AdGuard Home 加载需一定内存与时间；手机 DNS App 装不下全量，请用精简版。

## 规则来源与致谢

本项目的全部规则来自以下开源项目与社区，版权归各自作者所有。感谢他们长期维护与无偿分享，让这份订阅成为可能。

### 国内广告与综合拦截

| 规则源 | 作者 / 组织 | 项目地址 |
|---|---|---|
| 天影 ADS 拦截 / 白名单 | xiaolei7172 | https://github.com/xiaolei7172/ADS |
| anti-AD（easylist / adguard） | anti-AD 团队 | https://anti-ad.net/ |
| 217heidai | 217heidai | https://github.com/217heidai/adblockfilters |
| AWAvenue / AWAvenue2 | uura / TG-Twilight | https://cdn.uura.cn/AWAvenue/AWAvenue-Ads-Rule.txt |
| GOODBYEADS 拦截 / 白名单 | 8680 | https://github.com/8680/GOODBYEADS |
| neoHosts | neoFelhz | https://github.com/neoFelhz/neohosts |
| xinggsf | xinggsf | https://github.com/xinggsf/Adblock-Plus-Rule |
| ADgk | banbendalao | https://github.com/banbendalao/ADgk |
| DD-AD | afwfv | https://github.com/afwfv/DD-AD |
| jiekouAD | damengzhu | https://github.com/damengzhu/banad |
| HG | 2771936993 | https://github.com/2771936993/HG |
| SM-AdHosts | 2Gardon | https://github.com/2Gardon/SM-Ad-FuckU-hosts |
| 666rules | qq5460168 | https://github.com/qq5460168/666 |
| qy-Ads-Rule（源站 WAF 拦截，当前未启用） | rssv | https://github.com/rssv/qy-Ads-Rule |
| dnshosts-all / AdHosts-Pro（trli-Pro，全量最大源） | Potterli20 | https://github.com/Potterli20/file |
| AdRules（plus / DNS） | Cats-Team | https://github.com/Cats-Team/AdRules |
| EasyList China | EasyList / eyeo 社区 | https://easylist.to/ |
| Peter Lowe's Adservers | Peter Lowe | https://pgl.yoyo.org/adservers/ |
| Dan Pollock's Hosts | Dan Pollock | https://someonewhocares.org/hosts/ |
| OISD Big / Small | OISD | https://oisd.nl/ |
| StevenBlack hosts | StevenBlack | https://github.com/StevenBlack/hosts |
| Hufilter | hufilter | https://github.com/hufilter/hufilter |
| YousList | yous | https://github.com/yous/YousList |
| 1Hosts（Lite / Xtra） | badmojr | https://github.com/badmojr/1Hosts |

### 隐私追踪

| 规则源 | 作者 / 组织 | 项目地址 |
|---|---|---|
| EasyPrivacy | EasyList / eyeo 社区 | https://easylist.to/ |
| NoGoogle | nickspaargaren | https://github.com/nickspaargaren/no-google |
| ShadowWhisperer-Tracking | ShadowWhisperer | https://github.com/ShadowWhisperer/BlockLists |

### hagezi 系列（威胁情报 · 设备原生广告 · 防绕路 · 钓鱼托管）

| 规则源 | 作者 / 组织 | 项目地址 |
|---|---|---|
| pro / pro.plus / ultimate / normal / tif / dyndns / gambling / Fake / Hoster / DoH 绕过 / AntiPiracy / URLShortener / AbusedTLD / DNSRebind，及 TikTok、Amazon、Apple、Huawei、Windows/Office、Samsung、LG webOS、Roku、vivo、OPPO/realme、小米等原生广告规则 | hagezi | https://github.com/hagezi/dns-blocklists |

### 安全 · 钓鱼 · 恶意软件

| 规则源 | 作者 / 组织 | 项目地址 |
|---|---|---|
| AdGuard DNS Filter / 钓鱼过滤（filter_30）/ Popup | AdGuard Team | https://github.com/AdguardTeam/AdGuardSDNSFilter |
| URLHaus / Phishing PhishTank | malware-filter | https://gitlab.com/malware-filter |
| Hacked Malware Web Sites | mitchellkrogza | https://github.com/mitchellkrogza/The-Big-List-of-Hacked-Malware-Web-Sites |
| Scam Blocklist | durablenapkin | https://github.com/durablenapkin/scamblocklist |
| Phishing Army | Phishing Army | https://phishing.army/ |
| Dandelion AntiMalware / Nordic / GameConsole / Push | DandelionSprout | https://github.com/DandelionSprout/adfilt |
| ShadowWhisperer-Malware / Dating | ShadowWhisperer | https://github.com/ShadowWhisperer/BlockLists |
| Stalkerware indicators | AssoEchap | https://github.com/AssoEchap/stalkerware-indicators |
| CERT-Polska 域名黑名单 | CERT Polska | https://hole.cert.pl/ |
| uBO Badware | uBlock Origin | https://github.com/uBlockOrigin/uAssets |

### 区域 / 垂直广告

| 规则源 | 作者 / 组织 | 项目地址 |
|---|---|---|
| Dandelion Nordic / GameConsole / Push | DandelionSprout | https://github.com/DandelionSprout/adfilt |
| Perflyst SmartTV | Perflyst | https://github.com/Perflyst/PiHoleBlocklist |
| Polish-Pihole | MajkiIT | https://github.com/MajkiIT/polish-ads-filter |
| ABPVN | ABPVN | https://abpvn.com/ |
| Frellwit's Swedish | lassekongo83 | https://github.com/lassekongo83/Frellwits-filter-lists |
| PersianBlocker | PersianBlocker | https://github.com/PersianBlocker/PersianBlocker |
| Macedonian | cchevy | https://github.com/cchevy/macedonian-pi-hole-blocklist |
| ABPindo | ABPindo | https://github.com/ABPindo/indonesianadblockrules |
| turk-adlist / Turkish-AdHosts | bkrucarci / symbuzzer | https://github.com/bkrucarci/turk-adlist |
| EasyList Lithuania / Hebrew | EasyList 社区 | https://easylist.to/ |
| NoCoin（挖矿） | hoshsadiq | https://github.com/hoshsadiq/adblock-nocoin-list |

> 以上项目按各自开源许可证发布，本订阅仅做格式转换与合并去重，规则归属与解释权归原作者。若某源作者希望移除，可联系我们下架。再次感谢所有维护者的付出。
