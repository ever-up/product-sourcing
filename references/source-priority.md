# 检索源优先级链与失败语义（source-priority）

> 本文件是取数流程的权威规则，SKILL.md 只保留索引。任何取数（脚本/浏览器/WebSearch/官网 detail）都必须遵守本文件。

## 一、优先级链（从高到低）

| 级别 | 源 | 说明 |
|---|---|---|
| L1 主源 | `so360`（脚本直连） | 首选网页检索，命中 `type=bid` 优先 |
| L2 脚本次源 | `suning`（脚本直连） | 商品链接/价格辅助，`--source so360,suning` 或 `--source all` |
| L3 降级-检索 | 浏览器 / WebSearch | L1 被风控/不可达时的降级检索，见 `references/browser-recipes.md` |
| L4 降级-详情 | 官网 detail 页 | 对 L1/L3 命中的产品页做正文复核，`fetch.py detail --url <链接>` |

**降级规则**：每一级失败时，记录失败原因到 `source_status.reason`，然后**进入下一级**，不得中断整个查询，也不得静默跳过返回空。

## 二、结果状态枚举（source_status）

每次取数输出必须携带 `source_status` 字段：

```json
{
  "source_status": {
    "status": "ok | degraded | unavailable",
    "used": ["so360"],
    "reason": []
  }
}
```

| status | 含义 | 触发条件 |
|---|---|---|
| `ok` | 主源命中且可核验 | L1 返回结果、相关性正常、无源级失败、无相关性不匹配 |
| `degraded` | 走了降级路径，结果可能不完整 | L1 失败（风控/不可达/证书异常）或结果相关性不匹配（`relevance_mismatch`），但 L2/L3/L4 有产出 |
| `unavailable` | 所有源都不可达 | 全部源失败、无任何产出 |

**硬约束：`unavailable` 只能判定为"未能获取数据"，严禁判定为"无此产品"或"参数不匹配"。** 拿不到数据和拿得到但不符合，是两回事，必须分开表述。

> **相关性维度**：`source_status` 除源级可达性外，还含相关性维度。若某源返回了结果，但结果与目标产品型号/品类不符（`relevance < 0.3` 且未 `--no-gate`），不得标 `ok`，应标 `degraded` 并在 `reason` 追加 `relevance_mismatch`。这**只改变状态标注，不影响参数判断规则、不改 items 内容**。

## 三、reason 字段取值

失败原因统一归类，写入 `source_status.reason`（格式 `源:类别`）：

| 类别 | 含义 | 触发场景 |
|---|---|---|
| `blocked` | 触发风控/验证码 | 验证码页、`qcaptcha`、403"频繁访问" |
| `cert_env` | 本地 CA 链/信任库缺失（环境问题，可修） | `unable to get local issuer`、缺中间/根证书 |
| `cert_source` | 来源证书无效（可信度受损） | 自签名、证书过期、主机名不匹配 |
| `network` | 网络不可达 | 超时、连接失败、502/504、DNS 失败 |
| `unsupported` | 源未验证/不支持 | `pending` 源、禁用源、来源不在白名单 |
| `login_wall` | 登录墙/付费墙 | 需登录页面（如知了标讯），不作证据 |
| `relevance_mismatch` | 结果与目标不符（相关性维度） | 有结果但 `relevance < 0.3`，模型/品类对不上 |

## 四、SSL 证书错误的处理（硬要求）

1. **严禁用任何方式关闭证书校验**（`verify=False`、`--insecure`、`urllib` 绕过等）。投标场景来源可信度是硬要求，忽略校验等于放弃可信度。
2. 正确做法：捕获证书错误 → **二分类** → 标记该源 reason → 降级到 L3 WebSearch 公开检索（**必须执行，不得终止**）→ 最终输出按类别标注。
   - `cert_env`：本地 CA 链/信任库缺失（`unable to get local issuer` 等），是环境问题，修环境（更新 Python certifi / 系统 CA），**不改技能逻辑忽略校验**。可用性受影响，不影响来源可信度。
   - `cert_source`：来源证书本身无效（自签名 / 过期 / 主机名不匹配），来源**可信度受损**，输出必须标注"来源可信度降低"。
3. 判定无法从异常文本确定时，默认 `cert_env`：真实世界大站的 `CERTIFICATE_VERIFY_FAILED` 多因本地信任库过期，不应轻易怀疑来源。

**显式降级指令（必须执行）**：当脚本返回 `source_status.status="unavailable"` 且 `reason` 含 `blocked`、`cert_env` 或 `cert_source` 时，agent **必须先执行 L3 降级**（WebSearch / 浏览器），不得就此终止、不得返回空结果。降级拿到产出后，最终报告 `source_status` **重算为 `degraded`** 并**保留原始失败原因**；任何情况下严禁把"未获取到数据"写成"无此产品"或"参数不匹配"。

## 五、脚本输出的 source_status 语义

`fetch.py search/detail` 输出的 `source_status` 描述**脚本层**已完成的部分：

- 脚本单源 `so360` 被风控、无结果 → `status=unavailable`、`reason=["so360:blocked"]`，脚本同时给出"请降级到浏览器/WebSearch"的提示。
- agent 收到脚本的 `unavailable`/`degraded` 后，执行 L3 降级（WebSearch/浏览器）拿到产出，最终交付报告的 `source_status` **重算为 `degraded`**（主源不可用但降级有产出）。

> 因此"端到端片段的 `degraded`"往往是 agent 层重算后的值，脚本层的 `unavailable` 是其中间态，两者都要如实记录，不可混淆。