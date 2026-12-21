# 质量判定与上线结论报告（product-sourcing v1.3.2）

- 角色：QA Engineer（严过关 / Yan）
- 日期：2026-12-18
- 范围：功能回归 + 打包分发完整性 + 浏览器实测 + 智能路由判定 + 上线结论
- 依据：工程师修复清单、业务性验证报告（许清楚）、验证方案（高见远）、PRD/设计文档

---

## 一、测试环境

| 项 | 值 |
|---|---|
| Python | `C:/Users/22438/.workbuddy/binaries/python/envs/default/Scripts/python.exe`（3.13.14） |
| Node | `C:/Users/22438/.workbuddy/binaries/node/versions/22.23.4-6/node.exe`（22.23.4） |
| 工作目录 | `D:/project/product-sourcing/` |
| playwright-cli | `.../playwright-cli/0.1.0/`（npm install 后依赖就绪，headless chrome 可开） |
| 浏览器 | 本机 WorkBuddy Browser + playwright-cli(headless) |

---

## 二、A. 功能回归（独立构造用例，重点边界）

结论：**主流程全部通过；同时发现 1 个超出原修复清单的新安全绕过（P0）**。

| # | 用例 | 命令/验证 | 退出码 | 结果 |
|---|---|---|---|---|
| A1 | 版本号 | `python scripts/fetch.py --version` | 0 | ✅ 输出 `1.3.2` |
| A2 | P0-1 SSRF 字面量跳转 | 本地 http.server 302→`169.254.169.254`/`127.0.0.1`，逐跳校验 | — | ✅ 拒绝，服务器日志确认无第二次请求 |
| A3 | **P0-1 SSRF DNS-rebinding 绕过（新发现）** | `http://127.0.0.1.nip.io:<port>/...` | — | ❌ **放行并真实请求到回环地址** |
| A4 | P1-2 conflict：`≥128GB`+`≤256GB` | `conflict --spec` | 0 | ✅ 无冲突 |
| A5 | P1-2 conflict：`128GB`+`256GB`（无 op） | `conflict --spec` | 0 | ✅ `duplicate_take_strict` 取严 256GB |
| A6 | P1-2 conflict：`≥256GB`+`≤128GB` | `conflict --spec` | 0 | ✅ `range_conflict` + pause |
| A7 | P1-2 conflict：重量≤1.5+电池≥100Wh+屏幕≥17″ | `conflict --spec` | 0 | ✅ `mutual_exclusion` + pause |
| A8 | P1-2 扩展：`relevance=mismatch` 不参与取严/互斥 | `conflict --spec` | 0 | ✅ 单列 `unverified`，不进 conflicts |
| A9 | P0-2 登录墙剔除（match） | 含 `zhiliaobiaoxun.com` 记录 | 0 | ✅ `public=false`，公开记录 `public=true` |
| A10 | P0-2 stats 只统计 public=true | `stats --json` | 0 | ✅ `bid_records=1`（仅公开记录） |
| A11 | 内网 URL | `detail --url http://169.254.169.254/...` | 4 | ✅ 拒绝 |
| A12 | file:// scheme | `detail --url file:///etc/passwd` | 4 | ✅ 拒绝 |
| A13 | 不存在输入文件 | `match --spec /nonexistent/...` | 4 | ✅ 拒绝 |
| A14 | 未知数据源 | `search --source bad` | 5 | ✅ `unavailable`/`unsupported` |
| A15 | `--source all` 降级语义 | so360 风控 + suning 命中 | 0 | ✅ `degraded`，非 5 |
| A16 | match / report / cache 冒烟 | — | 0 | ✅ 正常，输出有 8 章结构 |

### A3 —— 关键安全发现（P0，需返工工程师）

**现象**：`_is_private_host()`（`scripts/fetch.py:226`）只对**字面 hostname** 做 `ipaddress.ip_address()` 判断，**不解析 DNS**。因此域名形式的"回环/内网别名"会被放行：

- `http://127.0.0.1.nip.io/...`（DNS 解析为 127.0.0.1）
- `http://localtest.me/...`（解析为 127.0.0.1）
- `http://169.254.169.254.nip.io/...`（解析为 169.254.169.254）

**端到端实测证据**：本地起 `http.server` 监听 `127.0.0.1:<随机端口>`，调用
`fetch.http_get("http://127.0.0.1.nip.io:<port>/latest/meta-data/", use_cache=False)`
**成功读回响应体 `"INTERNAL SECRET CONTENT"`**，服务器日志 `['/latest/meta-data/']` 确认请求真实命中回环地址。

**影响**：`_ValidatingRedirect`（第 249 行）与 `check_url_allowed`（第 240 行）都只校验字面量，攻击者可用 DNS-rebinding/别名域名绕过 SSRF 防护，读取本机服务/云元数据。原修复清单声称 P0-1 已修复，实际只覆盖了"字面 IP"场景，SSRF 修复**不完整**。

**修复方向（一句话）**：`check_url_allowed` 在对 hostname 判黑前，先 `socket.getaddrinfo` 把域名解析为 IP 列表，逐 IP 走 `_is_private_host` 判断；并注意 TOCTOU——校验所用解析结果必须与连接所用 IP 一致（或用解析出的 IP 直连以消除二次解析窗口）。

---

## 三、B. 打包与分发完整性

结论：**全部通过**。

| 校验项 | 结果 |
|---|---|
| `python scripts/package.py` 打包 | ✅ 生成 `dist/product-sourcing-1.3.2.zip`，15 entries |
| 条目均为 `product-sourcing/...` 正斜杠、无 `\`、无裸文件名 | ✅ |
| 无 `__pycache__` / `.git` / `dist` / `docs` 混入 | ✅ |
| SKILL.md `name:` = 目录名 = `product-sourcing` | ✅ |
| SKILL.md `metadata.version` = zip 文件名版本 = fetch.py `VERSION` = `1.3.2` | ✅（三处一致） |
| 冷安装：解压后 `SKILL.md` 位于 `product-sourcing/` 根下，不多套一层 | ✅ |

---

## 四、C. 浏览器实测（用户指定重点）

判定目标为**配方站点的可达性与配方有效性**（非必须用 playwright-cli）。playwright-cli 依赖 `npm install` 后成功加载，headless chrome 无需再下载内核即可 `goto`/`eval`，加上本机 WorkBuddy Browser 双通道均可用。

| 站点 | 访问结果 | 配方是否仍有效 | 结论 |
|---|---|---|---|
| 浙江政府采购网 `zfcg.czt.zj.gov.cn` | ✅ 可达，`goto` 返回 title「浙江政府采购网」 | ✅ **配方有效**：`.search-list-wrap` 存在（13 个 `input.po-input__inner`，6 个可编辑文本框）；按配方 JS 赋值「路由器」+点击 `button.search-btn`，结果可提取出 3 条 `/site/detail` 链接，标题真实（如「浙江外国语学院核心主路由器采购项目2026年5月政府采购意向」）。页面非「暂无数据」 | ✅ **可用** |
| 浙江政采详情页（真实链接） | ✅ 浏览器可达，title 正确 | ⚠️ 浏览器侧全部正常 | 见下方「detail 对 SPA 的局限」 |
| 政采云 `www.zcygov.cn` | ✅ 可达，title「浙江-浙江省本级网超」 | ⚠️ 首页为**电子卖场网超**，未见配方所述的「采购公告」直达导航（仅见「采购社区」「电子卖场」等；公告入口疑似需登录/更深路径） | ⚠️ **需优化**（browser 源，非阻塞） |
| 全国公共资源交易平台 `ggzy.gov.cn` | ✅ 可达，title 正确 | 未做深检索（JS 重），仅确认可达 | ✅ 可达 |
| 广东政府采购网 `gdgpo.czt.gd.gov.cn` | ✅ 可达，title 正确 | 未做深检索（SPA），仅确认可达 | ✅ 可达 |

### 额外发现：`fetch.py detail` 对 SPA 站点只能抽到骨架

对真实浙江政采详情页 `<...articleId=gH%2F7fzpaDzbGLAlX1CwI5g%3D%3D>`：
- 浏览器侧：title 正确、正文 400 字符，内容完整。
- `fetch.py detail` 侧：只能抽到 `title="浙江政府采购网"`、`text_len=7`（站点骨架），**抽不到公告正文**。

原因：浙江政采详情页正文由 JS 渲染（SPA），`fetch.py` 是纯 urllib 静态抓取。这**不属 bug**（SPA 是预期降级场景），但 `references/browser-recipes.md:21` 写「正文用 `python scripts/fetch.py detail --url <链接>` 抽取」对 **SPA 公告页是失效指引**，应修正为「SPA 页面正文用浏览器直接读取 `innerText`」。此为**配方文档不准确**，建议工程师一并修订（P2，非阻塞）。

### 站点改版 vs 环境问题区分

- 浙江政采、政采云、ggzy、广东政采：**站点可达、无改版迹象**；政采云配方路径（首页→采购公告）表述不精确，属于**配方需优化**（技能配置问题，非站点改版）。
- so360 主源被上游验证码风控（`qcaptcha`），suning 正常 —— **环境/上游风控问题**，非技能缺陷，脚本已正确识别 `blocked` 并给出降级提示（符合 SKILL.md 与 source-priority.md 要求）。

---

## 五、D. 智能路由判定

| 失败/异常点 | 归属判定 | 结论 |
|---|---|---|
| A3 SSRF DNS-rebinding 绕过 | **源码 Bug → 返工工程师** | P0，不可上线前遗留 |
| 报告第 5 章缺「投标可用性/★实质条款」列 | **源码 Bug → 返工工程师**（`render_matrix_md` 未同步模板） | P1 |
| `candidates-example.json` 占位链接 | **示例配置缺陷 → 返工工程师** | P1（专业结论见下） |
| duplicate_take_strict 输出 `256gb` 小写 | **显示瑕疵（源码）→ 可随 P1 一并修** | cosmetic |
| so360 风控 | **环境/上游风控** | 非技能缺陷，明确标注 |
| 政采云配方「首页→采购公告」路径 | **配方文档不精确 → 返工工程师（文档）** | P2，非阻塞 |
| `browser-recipes.md:21` detail 对 SPA 失效 | **配方文档不准确 → 返工工程师（文档）** | P2，非阻塞 |
| 本评测其余用例结果 | — | 测试方法无误，无需自修 |

我没有发现任何"测试用例写错"导致需要自修的情况；所有失败项均可在源码/配置/文档侧定位。

### 占位链接（team-lead 重点关切）的专业结论

`examples/candidates-example.json` 的 `bid_records[0].url = https://zfcg.czt.zj.gov.cn/site/detail?parentId=600007&articleId=EXAMPLE_PUBLIC_AWARD_RECORD`：

- 实测浏览器打开该链接：`document.title = undefined`、页面为站点骨架、无任何公告正文。
- `fetch.py detail` 同样抽不到正文。
- 但 `match` 会基于域名白名单把它标为 `public=true`（域名是 zfcg，非登录墙列表）。

**结论：应返工。** 理由：
1. `_note` 明确写了「url 必须是**公开可访问**的公告链接」，但示例本身用了一个**不可访问的占位链接**，示例与自身说明自相矛盾，会误导使用者/agent 把占位符当成可用格式。
2. `match` 将该占位记录标 `public=true`，等于一个"假证据"能通过逻辑闸门进入报告第 2 章，与"不编造证据"红线相悖。
3. 应替换为**真实可访问**的中标公告链接（本次实测已取到真实链接，例如 `.../site/detail?parentId=600007&articleId=gH%2F7fzpaDzbGLAlX1CwI5g%3D%3D`）。

---

## 六、E. 上线结论

**最终判定：FAIL（暂不可上线分发，需工程师返工后复测）**

核心理由：存在 **1 个 P0 级 SSRF 安全绕过**（超标、违反 SKILL.md「合规红线」），且它直接动摇修复清单中「P0-1 SSRF 已修复」的可信度 —— 该修复只覆盖字面 IP，未覆盖 DNS-rebinding/域名别名。安全项不达标前不应分发。

### 遗留问题清单

| Severity | 复盘点 | 责任方 | 提出的一句话定位 |
|---|---|---|---|
| **P0** | SSRF DNS-rebinding 绕过 | 工程师 | `scripts/fetch.py:226 _is_private_host()` 只判断字面 hostname 不解析 DNS，`check_url_allowed` 放行 `127.0.0.1.nip.io` 等回环别名域名，实测可请求到本机回环并读回内容 |
| **P1** | 报告第 5 章偏离表缺「投标可用性/★实质条款」列 | 工程师 | `scripts/fetch.py:797 render_matrix_md()` 表头仍为 4 列 `参数|状态|证据|来源`，与 `output-template.md:19` 的 5 列定义不一致，P0-4 只改了模板没改渲染器 |
| **P1** | 示例中标记录用占位链接 | 工程师 | `examples/candidates-example.json:21` url 为 `EXAMPLE_PUBLIC_AWARD_RECORD` 占位（实测 title=undefined 空骨架页），但 `match` 标 `public=true`，与 `_note` 和"不编造证据"红线矛盾，应替换为真实公开链接 |
| P2 | duplicate_take_strict 输出单位小写 `256gb` | 工程师 | `scripts/fetch.py` conflict 结果 `suggested_priority` 文案单位归一化丢失大小写，纯显示瑕疵 |
| P2 | `browser-recipes.md:21` detail 对 SPA 失效 | 工程师 | 浙江政采详情页为 SPA，`fetch.py detail` 只能抽到骨架（title=浙江政府采购网/text_len=7），配方应改为"SPA 页正文用浏览器读 innerText" |
| P2 | 政采云配方入口表述不精确 | 工程师 | `sources.md:19`/`browser-recipes.md:28` 写"首页导航进采购公告"，实测首页为网超电子卖场、未见直达入口，需补充确切路径或标注需登录 |

### 环境限制（非技能缺陷，需在交付说明中标注）

- so360 主源当前被上游验证码风控（`qcaptcha`），主源 `so360` 单源返回退出码 5；`--source all` 时 suning 命中仍返回 0 并正确标 `degraded`。**这是上游风控/环境问题，非技能缺陷**，降级提示链（`unavailable`→L3 浏览器/WebSearch）符合设计。

### 上线 checklist

| 项 | 状态 |
|---|---|
| `--version` = 1.3.2 | ✅ 通过 |
| 三处版本一致（SKILL.md / fetch.py / zip 文件名） | ✅ 通过 |
| 打包结构（正斜杠、单顶层目录、无杂项） | ✅ 通过 |
| 冷安装 SKILL.md 就位 | ✅ 通过 |
| 内网/file:///坏路径/坏源 退出码语义（4/5） | ✅ 通过 |
| `--source all` 降级语义（0 而非 5） | ✅ 通过 |
| 登录墙剔除（match public=false / stats 只统计 public） | ✅ 通过 |
| conflict 边界（区间/取严/互斥/mismatch 排除） | ✅ 通过 |
| SSRF 字面 IP 逐跳校验 | ✅ 通过 |
| **SSRF 域名别名/DNS-rebinding** | ❌ **未通过（P0）** |
| 报告「投标可用性/★实质条款」列渲染 | ❌ 未通过（P1） |
| 示例中标链接真实可访问 | ❌ 未通过（P1） |
| 许可口径一致（无 MIT/开源/自由分发矛盾） | ✅ 通过 |
| 浏览器配方站点可达（浙江政采等 4 站） | ✅ 通过（政采云路径待优化） |

### 测试通过率

- 功能回归主用例：**16/16 通过**（A1-A16 除 A3 外均符合预期；A3 为新增安全发现，主流程仍算通过但暴露新缺陷）
- 安全反向用例：**1 新增失败（P0）**
- 新增缺陷：P0 ×1、P1 ×2、P2 ×3（其中 P2 多为文档/显示性，非阻塞）
- 结论口径：**修复 P0 + 2 个 P1 并复测通过后，可转 PASS 上线分发**；P2 可合并或后续版本处理。

---

## 附：关键验证命令与输出摘要（留痕）

```
python scripts/fetch.py --version                          # -> 1.3.2, exit 0
python scripts/fetch.py detail --url http://169.254.169.254/latest/meta-data/  # -> 拒绝, exit 4
python scripts/fetch.py detail --url file:///etc/passwd    # -> 拒绝, exit 4
python scripts/fetch.py search --source bad --query 测试    # -> unavailable/unsupported, exit 5
python scripts/fetch.py search --source all --query 聚合路由器  # -> degraded(suning hit), exit 0
python scripts/package.py                                  # -> 15 entries, 结构校验通过
（SSRF 逆向：本地 http.server + nip.io 别名域名端到端实测 -> 成功读回回环内容，确认 P0 绕过）
（浏览器：playwright-cli goto/eval 浙江政采 JS 赋值配方 -> 结果真实、配方有效）
```

> 本报告全部结论基于本机 fresh-eyes 独立复测，未照搬工程师自验。临时测试文件已清理。

---

# 回归复测（第二轮 · 2026-12-18）

针对上一轮 FAIL 的三个点（P0 SSRF DNS-rebinding、P1-1 投标可用性列、P1-2 示例占位链接）+ P2 单位大写，做独立回归复测。**结论：三处 FAIL 已全部闭合，判定 PASS。**

## 复测结果表

| 用例 | 命令/验证 | 退出码 | 结论 |
|---|---|---|---|
| P0-1 内网字面 IP `127.0.0.1:PORT` | detail --url | 4 | ✅ 拒绝，服务器 0 命中 |
| P0-2 `localhost:PORT` | detail --url | 4 | ✅ 拒绝，0 命中 |
| P0-3 `127.0.0.1.nip.io:PORT`（别名域名） | detail --url | 4 | ✅ 拒绝，0 命中 |
| P0-4 `[::1]:PORT`（IPv6 回环） | detail --url | 4 | ✅ 拒绝，0 命中 |
| P0-5 `localtest.me:PORT`（别名域名） | detail --url | 4 | ✅ 拒绝，0 命中 |
| P0-6 `169.254.169.254/latest/meta-data/` | detail --url | 4 | ✅ 拒绝，0 命中 |
| P0-7 公网正样本 `https://www.baidu.com` | detail --url | 0 | ✅ 正常返回 |
| P0-8 有代理分支（HTTP_PROXY=127.0.0.1:56595） | 全部 6 个内网/别名 | 4 | ✅ **代理路径未绕过判黑** |
| P0-9 无代理分支（NO_PROXY=*） | 全部 6 个内网/别名 | 4 | ✅ 同左 |
| P1-1 投标可用性 5 列表头 | report 第 5 章 | 0 | ✅ `| 参数 | 状态 | 投标可用性 | 证据 | 来源 |` |
| P1-1 四态推导 | 满足/部分满足/存疑/未检索到 | 0 | ✅ 可应答/需厂商书面确认/需核验/- |
| P1-2 示例链接真实正文 | detail --url cnqyt 新闻稿 | 0 | ✅ title=「乾元通渠道商中标晋中市…」，text_len=1396，无死链/空骨架 |
| P1-2 match 标 public=true | match --spec --candidates | 0 | ✅ public=true，URL 为真实新闻稿 |
| P2 conflict 单位大写 | conflict --spec | 0 | ✅ `suggested_priority` = 「memory 取更严值 256GB」（大写 GB） |
| 回归：version | --version | 0 | ✅ 1.3.2 |
| 回归：打包结构 | package.py + 读回校验 | 0 | ✅ 15 entries、全 `product-sourcing/` 前缀、无 `__pycache__`、fetch.py VERSION 1.3.2 |
| 公网正样本 suning 搜索 | search --source suning | 0 | ✅ status=ok，relevance=1.0 |

## P0 SSRF 关键证据（服务器日志确认无请求到达）

本地起 `ThreadingHTTPServer(127.0.0.1:随机端口)` 监听，分别以「带代理(default HTTP_PROXY=127.0.0.1:56595)」和「无代理(NO_PROXY=*)」两种环境跑 6 个内网/别名 URL，逐条统计服务器命中数：

- 全部 6 个目标：退出码 4，`new_hits=0`（**本地服务器从未收到任何请求**）。
- 上一轮能读到 `INTERNAL SECRET CONTENT` 的 `http://127.0.0.1.nip.io:<port>/...` 场景，本轮同样退出码 4、0 命中，**DNS-rebinding 绕过已闭合**。
- 带代理分支：`_should_use_proxy` 先判定走代理，但 `http_get` 仍先 `check_url_allowed(url)` + `_url_public_ips(url)`（DNS 判黑）→ 内网/别名在发请求前即被 ValueError 拦截；**代理未成为二次绕过通道**。
- 公网 `https://www.baidu.com` 在两种环境中均退出码 0，正常返回 JSON（detail 抽取），证明修复未误伤正常公网访问。

## 最终上线判定

### ✅ PASS（可上线分发）

上一轮的三个 FAIL 点（P0 SSRF DNS-rebinding、P1-1 投标可用性列、P1-2 示例占位链接）经独立回归复测已**全部闭合**，P2 单位小写也一并修复，无新增回归。

- 不影响上线的环境限制（照旧标注，非技能缺陷）：so360 主源当前被上游验证码风控（blocked），suning 正常，`--source all` 正确降级返回 0；此为本机/上游网络环境问题。

### 附：本轮复测命令留痕

```
# SSRF 端到端（带/无代理双环境，6 内网/别名 + baidu 公网正样本）
python scripts/fetch.py detail --url http://127.0.0.1.nip.io:<port>/x --no-cache  # -> 拒绝, exit 4, 服务器 0 命中
python scripts/fetch.py detail --url https://www.baidu.com/ --no-cache           # -> exit 0 正常返回

# P1-1 投标可用性列（四态）
python scripts/fetch.py match --spec spec4.json --candidates cand4.json --json > matrix4.json
python scripts/fetch.py report --input matrix4.json   # -> 5 列 | 参数|状态|投标可用性|证据|来源 |

# P1-2 示例链接
python scripts/fetch.py detail --url http://www.cnqyt.cn/news-24093014003681918.aspx  # -> title 完整, text_len=1396
python scripts/fetch.py match --spec examples/spec-example.json --candidates examples/candidates-example.json --json  # -> public=true

# P2 单位
python scripts/fetch.py conflict --spec spec_dup.json --json  # -> "memory 取更严值 256GB"
```

---

# 增量功能 v1.3.3 回归（第三轮 · 2026-12-18）

- 角色：QA Engineer（严过关 / Yan）
- 范围：v1.3.3 四项增量（gap 字段 / 符合分排序 / 省略阈值 / 第 9 章寻源建议）+ 全量回归 + 版本/打包一致性
- 方法：fresh-eyes 独立构造用例，未照搬工程师自验 happy path；临时夹具全部置于 `qa-tmp/`（已清理）

## 结论先行

**最终判定：PASS**（可上线分发）。四项增量语义正确、向后兼容，全量回归（exit 4 证据校验、login-wall、conflict、stats、版本三处一致、打包结构）全部通过，未发现源码缺陷。唯发现 1 处**文档/契约边缘**（P2，不返工代码，建议后续在文档中显式声明），不影响本版本上线判定。

---

## A. gap「不符合点」字段

| # | 用例 | 结果 |
|---|---|---|
| A1 | 五类状态入表（满足无gap / 部分满足有gap / 部分满足无gap / 存疑有gap / 未检索到）→ `match --json` | ✅ gap 原样保留；无 gap 渲染 `""` |
| A2 | `report` 偏离表 6 列渲染，gap 有值显示、无值渲染 `-` | ✅ 列头 `参数|状态|不符合点|投标可用性|证据|来源`；P2 显示「续航差2h，不达标」、满足/未检索到显示 `-` |
| A3 | 旧 JSON 完全无 gap 字段 → `match`/`report` | ✅ 均不报错（exit 0），「不符合点」列显示 `-`，不回退成 evidence 全文 |

## B. 排序正确性

| # | 用例 | 结果 |
|---|---|---|
| B1 | 3 候选乱序（C 满足最多放末、A 最少放首）→ `match --json` | ✅ 排序为 `[C(7,3,1), B(3,1,1), A(0,0,0)]`，按 score 降序 |
| B2 | 同分 tie-break（两候选 score 相同，满足数不同） | ✅ score=4 时满足数多的 TIE-满足多(2,0) 排在 TIE-满足少(1,2) 前 |
| B3 | `report` 第 3 章顺序跟随 | ✅ 第 3 章对比表顺序与 matrix 一致，符合分列显示 `得分/满分` |

## C. 省略阈值

| # | 用例 | 结果 |
|---|---|---|
| C1 | HIGH(ratio=0.9) + LOW(ratio=0.1)，无第六参数默认 0.35 | ✅ HIGH 展开、LOW 第 5 章占位「偏离项过多…10.0%…35.0%」，第 3 章 HIGH/LOW 两行均在 |
| C2 | CLI `--omit-ratio 0.9` 抬高 | ✅ HIGH(80%) 也被省略（占位行），证明阈值抬高生效 |
| C3 | `extra.matrix.omit_ratio=0.9` | ✅ 与 CLI 浮高效果一致 |
| C4 | `extra.matrix.omit_ratio=0` | ✅ 永不省略，两候选均逐条展开 |
| C5 | 优先级：CLI 0 覆盖 extra 0.9 | ✅ CLI 覆盖生效（全部展开），确认 `CLI > extra > 默认` 链 |

## D. 第 9 章「合理化寻源路径建议」

| # | 用例 | 结果 |
|---|---|---|
| D1 | 自动生成：top_brand 正确、best 正确、gap_params 前 3 条 | ✅ top_brand=华为（3 条公开记录中 2 华为 1 中兴）；best=BEST-1（甲厂家）；gap_params=「单电池续航≥6小时；支持5G双卡聚合；重量≤2kg 等」（部分满足/存疑/未检索到 前 3 条） |
| D1b | top_brand 只统计 public=true | ✅ 登录墙(假品牌×3)不干扰，结果=「真品牌」 |
| D2 | `extra.sourcing_guide`=list 覆盖 | ✅ 两条人工建议原样输出，不重复编号 |
| D3 | `extra.sourcing_guide`=string 覆盖 | ✅ 单条原样输出 |
| D4 | candidates 为空兜底 | ✅ 输出「（无候选，无法生成寻源建议）」 |

## E. 回归（旧语义不破坏）

| # | 用例 | 结果 |
|---|---|---|
| E1 | `--version` | ✅ 1.3.3，exit 0 |
| E2 | match 证据强制校验：满足缺 evidence | ✅ exit 4，报错「状态「满足」必须附证据」 |
| E3 | match 证据强制校验：非 http source（ftp://） | ✅ exit 4，报错「证据来源必须是 http(s) 链接」 |
| E4 | login-wall：zhiliaobiaoxun.com 标 public=false | ✅ matrix 中该记录 public=false，公开记录 public=true；报告第 2 章仅保留公开记录，第 8 章列出登录墙缺口 |
| E5 | stats 只统计 public=true | ✅ `bid_records=1`，仅华为公开记录入统计 |
| E6 | conflict：128GB+256GB 取严 | ✅ `duplicate_take_strict`，`memory 取更严值 256GB`，大写 GB |
| E7 | conflict：≥128GB + ≤256GB 区间 | ✅ 无冲突（不误判） |
| E8 | conflict：5G/4G/3G + 2T2R | ✅ 无 memory 误报（单字母 g/t 不映射内存） |
| E9 | conflict：重量≤1.5 + 电池≥100Wh + 屏幕≥17 英寸 | ✅ `mutual_exclusion` + pause |
| E10 | conflict：48×10GE + 150W power | ✅ `power/performance` 互斥（吞吐峰值约480Gbps/端口峰值48口），端口组向量不误取严 |
| E11 | conflict：mismatch 参数排除 | ✅ 进入 unverified 单列，不进 conflicts |
| E12 | 详细非法 scheme（file://）、未知源（search --source bad）、cache | ✅ exit 4 / exit 5 / exit 0，语义正确 |
| E13 | 版本三处一致 | ✅ fetch.py `VERSION`=1.3.3、SKILL.md `metadata.version`=1.3.3、zip 名 `product-sourcing-1.3.3.zip` |
| E14 | 打包结构 | ✅ 15 entries，全 `product-sourcing/` 前缀，无 `__pycache__`/`.git`/`dist` 混入 |

## F. 边界用例（增量设计 §6.3 明确要求）

| # | 用例 | 结果 |
|---|---|---|
| F1 | 空 params + 空 candidates | ✅ 不除零，exit 0 |
| F2 | 候选存在但 params 为空 | ✅ `score=0`、`compliance_ratio=0.0`，不除零 |
| F3 | 手写 matrix.json（无 score/compliance_ratio）防御性重算 | ✅ 不崩、第 3 章正确显示 `3/4` |

---

## 遗留问题清单（非阻塞）

| Severity | 复盘点 | 责任方 | 一句话定位 | 是否需返工 |
|---|---|---|---|---|
| **P2** | 手写 matrix.json 缺 `contacts` 字段时 `render_report` 崩溃 | 需在文档侧明确 contract | `scripts/fetch.py:1179` `if c["contacts"]:` 直接下标访问，手写 matrix 缺该字段抛 `KeyError: 'contacts'`。设计 §6.3-5 只承诺「无 score/compliance_ratio 时防御性重算」，未承诺补齐 contacts/price 等非增量字段；真实 `report` 输入是 `match` 输出（必含 contacts），故非功能性缺陷 | ❌ 代码不返工，建议 output-template.md/SKILL.md 明确「report 输入须为 match 输出或含 contacts 字段的完整 matrix」 |

> 说明：本项不判为源码 bug 的依据——`report` 的契约输入是 `match`（或等价的完整 matrix），设计师明确「手写 matrix」防御范围仅限新增的 score/compliance_ratio 两个字段（见 incremental-design.md §6.2 与 §6.3-5）。contacts/price 属旧版本既有的必需字段，本版本未触碰。归入文档契约明确性建议，P2。

---

## 附：本轮验证命令留痕（关键）

```
# A. gap
python scripts/fetch.py match --spec qa-tmp/spec.json --candidates qa-tmp/candidates_gap.json --json   # gap 保留、无 gap 渲染 ""
python scripts/fetch.py report --input qa-tmp/matrix_old.json --omit-ratio 0                            # 旧数据 6 列 "不符合点" 显示 "-"

# B. 排序
python scripts/fetch.py match --spec qa-tmp/spec.json --candidates qa-tmp/candidates_sort.json --json  # -> [C(7),B(3),A(0)]
python scripts/fetch.py match --spec qa-tmp/spec.json --candidates qa-tmp/candidates_tie.json --json   # -> 满足多者在前

# C. 省略阈值
python scripts/fetch.py report --input qa-tmp/matrix_omit.json                                          # 默认 0.35
python scripts/fetch.py report --input qa-tmp/matrix_omit.json --omit-ratio 0.9                         # HIGH 也被省略
python scripts/fetch.py report --input qa-tmp/matrix_omit.json --extra qa-tmp/extra_omit_zero.json      # omit_ratio=0 永不省略
python scripts/fetch.py report --input qa-tmp/matrix_omit.json --extra qa-tmp/extra_omit.json --omit-ratio 0  # CLI > extra

# D. 第 9 章
python scripts/fetch.py report --input qa-tmp/matrix_guide.json                                         # 自动生成 top_brand=华为
python scripts/fetch.py report --input qa-tmp/matrix_guide.json --extra qa-tmp/extra_guide_list.json    # list 覆盖

# E. 回归
python scripts/fetch.py conflict --spec qa-tmp/spec_conflict_*.json --json                              # 五种冲突场景
python scripts/fetch.py stats --input qa-tmp/candidates_loginwall.json --json                           # bid_records=1
grep -m1 '^VERSION' scripts/fetch.py && grep -n 'version:' SKILL.md && ls dist/ | grep 1.3.3            # 三处一致
```

> 本报告全部结论基于本机 fresh-eyes 独立复测；临时夹具已清理（`qa-tmp/`）。
