# product-sourcing 增量功能设计（偏离表增强 · 排序 · 省略 · 寻源建议）

> 目标脚本：`scripts/fetch.py`（VERSION `1.3.2`，纯 Python 标准库）
> 需求来源：用户对「偏离表」的 4 点增强诉求，见 team-lead 分派说明。
> 结论先行：**数据模型新增可选字段 `gap`；偏离表 5 列 → 6 列；候选按「符合分」降序；报告端按「符合分占比」阈值省略；报告末尾新增第 9 章寻源路径建议。全部向后兼容旧 candidates.json。**

---

## 0. 需求 → 设计映射总览

| # | 用户诉求 | 设计落点 |
|---|---------|---------|
| R1 | 不满足的参数也要进表，且说明「差在哪」 | 参数单元新增可选字段 `gap`；偏离表新增「不符合点」列 |
| R2 | 候选按「符合的点」降序，不因个别不符打死 | 定义「符合分」权重；`match_matrix` 输出排序；第 3/5 章同步排序 |
| R3 | 不符合太多（超阈值）就不再总结该候选 | 定义「符合分占比」`compliance_ratio` + 阈值 `omit_ratio`；仅在 `report` 端省略 |
| R4 | 报告最后给「合理化建议：怎么找这个产品」 | 新增第 9 章「合理化寻源路径建议」，自动生成 + `extra.json` 可覆盖 |

---

## 1. 「不符合点」字段设计

### 1.1 字段定名与语义

新增**可选**字段：`gap`

- **字段名**：`gap`（短、语义直白，避免 `deviation`/`note`/`diff` 多别名并存造成解析歧义）。
- **语义**：描述「该参数相对招标要求的差距 / 不符合的点在哪」，是对 `evidence`（原始依据）的**结构化提炼**，回答「差多少、缺什么」。
- **类型**：`string`，自由文本（纯展示，不参与任何数值计算、不强制带 URL）。
- **是否必填**：**可选**（向后兼容硬约束：旧 candidates.json 无此字段不报错、不降级）。

### 1.2 四态各自的填写约定

| 状态 | 是否填 `gap` | 说明 |
|------|-------------|------|
| 满足 | 不填（渲染为 `-`） | 无差距可写 |
| 部分满足 | **强烈建议必填**（新数据） | 写「差在哪」。如：要求 ≥1800N，实测 1257N → `差 543N，不达标` |
| 存疑 | 可选 | 写「存疑点/缺什么证据」即可，不强求数值差 |
| 未检索到 | 不填 | 本身已表达「无公开证据」 |

> **兼容降级策略**：`部分满足` 且**缺失 `gap`** 时，渲染端「不符合点」列显示 `-`（不报错、不回退到 evidence 全量文本），原始依据仍完整落在「证据」列。这样旧数据不丢信息、新数据更可读。

### 1.3 数据单元形态（改造后）

```jsonc
// candidates.json 中某候选的 params 单元（cell）
"P2": {
  "status": "部分满足",
  "evidence": "官网标明单电池可连续工作≥4h，未达6h，需大电池配置确认",
  "source": "http://www.cnqyt.cn/",
  "gap": "续航差 2h（要求≥6h，实测≥4h），不达标"     // ← 新增，可选
}
```

### 1.4 校验规则（改动边界）

- `match_matrix` **不新增**对 `gap` 的强制校验（不像 满足/部分满足 那样强制 evidence+source）。
- 若未来 `gap` 非空但 status 为「满足」——**不报错、只展示**，交由 agent 层把关（保持机械判定职责单一）。
- 现有「满足/部分满足 必须带 evidence + http(s) source」校验**原样保留**（见 §6 回归风险）。

---

## 2. 偏离表列结构演进

### 2.1 最终列顺序（6 列）

| 参数 | 状态 | 不符合点 | 投标可用性 | 证据 | 来源 |
|------|------|----------|------------|------|------|

「不符合点」紧跟「状态」之后（`gap` 是读者最关心的增量信息，紧邻状态便于对照）。

### 2.2 `render_matrix_md` 改动

现函数（5 列）→ 改造为 6 列。示意：

```python
# 改造前
lines.append("| 参数 | 状态 | 投标可用性 | 证据 | 来源 |")
lines.append("|---|---|---|---|---|")
# ...
f"| {_esc(r['pid'])} {_esc(r['text'])} | {r['status']} "
f"| {avail or '-'} | {_esc(r['evidence']) or '-'} | {_esc(r['source']) or '-'} |"

# 改造后
lines.append("| 参数 | 状态 | 不符合点 | 投标可用性 | 证据 | 来源 |")
lines.append("|---|---|---|---|---|---|")
# ...
f"| {_esc(r['pid'])} {_esc(r['text'])} | {r['status']} "
f"| {_esc(r['gap']) or '-'} | {avail or '-'} "
f"| {_esc(r['evidence']) or '-'} | {_esc(r['source']) or '-'} |"
```

### 2.3 `row` 字典新增字段

`match_matrix` 生成的每行 `rows[]` 增加：

```python
rows.append({"pid": p["id"], "text": p["text"], "status": status,
             "gap": cell.get("gap", "").strip(),      # ← 新增，缺省 ""
             "evidence": cell.get("evidence", ""),
             "source": cell.get("source", "")})
```

### 2.4 `references/output-template.md` 同步

第 5 章「参数逐条偏离表」的模板列头同步为 6 列，并补一句：

> 「不符合点」列由 `params[].gap` 提供（可选）；`部分满足` 建议必填，缺省显示 `-`。

---

## 3. 排序规则（按符合点降序）

### 3.1 状态权重（符合分）

定义常量：

```python
STATUS_SCORE = {"满足": 2, "部分满足": 1, "存疑": 0, "未检索到": 0}
STATUS_SORT_KEY = {"满足": 2, "部分满足": 1, "存疑": 0, "未检索到": 0}
```

**理由**：「满足=2、部分满足=1」给「满足」明显的边际优势：一个「满足」等价于两个「部分满足」，避免「多个半桶水」错排到「一个实打实满足」之前。「存疑 / 未检索到」均为 0（都不是正向证据）。

### 3.2 候选排序

- **符合分**：`score = Σ(STATUS_SCORE[status])`，即 `满足×2 + 部分满足×1`。
- **符合分占比**：`compliance_ratio = score / (参数总数 × 2)`，取值 `[0, 1]`，用于 §4 省略阈值。
- **排序键**：`score` **降序**；同分按 `满足数` 降序 → 再按 `部分满足数` 降序；仍相同的**保持原 candidates 数组相对顺序**（`sorted(key=..., reverse=True)` 稳定排序即可）。

辅助函数（新增）：

```python
def _score_candidate(counts):
    """counts: {"满足":n,"部分满足":n,"存疑":n,"未检索到":n} → (score, ratio)"""
    score = sum(STATUS_SCORE.get(s, 0) * n for s, n in counts.items())
    total = sum(counts.values())
    ratio = (score / (2 * total)) if total else 0.0
    return score, round(ratio, 4)
```

### 3.3 `match_matrix` 输出字段（新增）

每个 candidate 追加两个字段：

```python
score, ratio = _score_candidate(counts)
out["candidates"].append({
    ...,
    "counts": counts,
    "score": score,                # ← 新增 int
    "compliance_ratio": ratio,     # ← 新增 float(4 位小数)
    "rows": rows,
})
```

`match_matrix` 在 `return` 前执行：

```python
# 候选按符合分降序（稳定）
out["candidates"].sort(
    key=lambda c: (c["score"], c["counts"]["满足"], c["counts"]["部分满足"]),
    reverse=True)
# 每个候选的参数行按状态权重降序（未检索到沉底，原顺序稳定）
for c in out["candidates"]:
    c["rows"].sort(key=lambda r: STATUS_SORT_KEY.get(r["status"], 0), reverse=True)
```

### 3.4 各章节同步

| 位置 | 是否同步排序 | 说明 |
|------|-------------|------|
| `matrix.json` 的 `candidates[]` | ✅ 按 score 降序 | `match` 命令输出即已排好 |
| 第 3 章「候选产品对比」 | ✅ 按 score 降序 | 直接顺序遍历 `m["candidates"]`，并**新增「符合分」列** |
| 第 5 章「参数逐条偏离表」 | ✅ 候选按 score，参数行按状态 | `render_matrix_md` 内部顺序遍历 |
| 其它章（2/4/6/7/8） | ✅ 跟随 candidates 顺序 | 统一按排序后顺序，逻辑一致 |

第 3 章表头演进（新增「符合分」列）：

```
| 候选 | 厂家 | 链接 | 符合分 | 满足 | 部分 | 存疑 | 未检索到 |
|---|---|---|---|---|---|---|---|
```

---

## 4. 省略阈值（偏离过多就不逐条总结）

### 4.1 判定口径

- **主口径（推荐）**：**符合分占比低于阈值**，即 `compliance_ratio < omit_ratio`。
- **不采用**「未检索到/存疑 跨过 N 条」的绝对值口径——因为参数总数不同，绝对条数会误伤「参数很多、少数未检索但整体很好」的候选。占比口径对参数数量天然归一化。

### 4.2 默认值与配置

| 配置项 | 默认值 | 含义 |
|--------|--------|------|
| `omit_ratio` | `0.35` | 符合分占比低于 35% → 省略逐条展开 |

- 配置优先级：**CLI 参数 > extra.json > 内置默认**。
- `report` 命令新增可选参数 `--omit-ratio`（`type=float`，缺省 `None`）。
- `extra.json` 新增配置块（缺省则用内置默认）：

```json
{
  "summary": "……",
  "recommendation": "……",
  "gaps": ["……"],
  "matrix": {"omit_ratio": 0.35},
  "sourcing_guide": "……（可选，见 §5）"
}
```

### 4.3 省略后的展示形态

被省略候选在偏离表内**只显示一行占位**，不渲染表格：

```markdown
#### 型号X（厂家Y）
> 该候选偏离项过多（符合分占比 12%，低于阈值 35%），不再逐条展开偏离表。
```

- 第 3 章对比表**仍保留该候选行**（对比表本来就只需要四态计数，不需要逐条），符合「不因个别不符就打死候选」的诉求。
- **省略只发生在 `report`**；`match` 命令仍输出完整矩阵（`match` 是诊断工具，不做省略）。

### 4.4 `render_matrix_md` 签名变更

```python
def render_matrix_md(m, omit_ratio=None):
    ...
    for c in m["candidates"]:
        ratio = c.get("compliance_ratio")
        if ratio is None:                      # 手写 matrix 的防御分支
            _, ratio = _score_candidate(c["counts"])
        if omit_ratio is not None and ratio < omit_ratio:
            lines.append(f"#### {c['name']}（{c['vendor']}）")
            lines.append(f"> 该候选偏离项过多（符合分占比 {ratio:.0%}，"
                         f"低于阈值 {omit_ratio:.0%}），不再逐条展开偏离表。")
            lines.append("")
            continue
        ...
```

---

## 5. 寻源建议章节（第 9 章）

### 5.1 章名与位置

新增 **第 9 章：合理化寻源路径建议**，置于第 8 章「数据缺口与下一步」之后，作为报告**收尾固定章节**。

### 5.2 生成方式（混合模式）

1. **默认自动生成**：`render_report` 依据当前矩阵状态（候选数、最优候选、中标品牌、缺口参数）套用固定模板填充。
2. **`extra.json` 可覆盖**：若传入 `extra["sourcing_guide"]`（`string` 或 `string[]`），则**替换自动生成内容**（agent 有更准确判断时用）。

新增函数：

```python
def _render_sourcing_guide(m, extra):
    if extra.get("sourcing_guide"):
        guide = extra["sourcing_guide"]
        items = guide if isinstance(guide, list) else [guide]
        return ["## 9. 合理化寻源路径建议", ""] + items + [""]
    # ---- 自动生成 ----
    cands = m["candidates"]
    best = cands[0] if cands else {}
    product = m["product"]
    # 中标高频品牌（复用第 2 章公开 bid_records 统计）
    ...  # 见 §5.4 变量推导
    return [...]
```

### 5.3 固定要素 + 可替换变量（自动化模板）

| 序号 | 固定要素 | 可替换变量 |
|------|---------|-----------|
| 1 | 换关键词重搜（去掉品牌限定词，用通用品类词 + 参数值 + 中标/采购公告） | `{product}` `{alias_hint}` |
| 2 | 沿中标品牌反查同款/替代型号 | `{top_brand}` |
| 3 | 直接联系源头厂商索要《检测报告》《应答偏离表》《授权书》，重点补齐未达标参数 | `{best_candidate}` `{vendor}` `{gap_params}` |
| 4 | 锁定本地授权代理/经销商（官网代理查询 / 黄页） | `{vendor}` |
| 5 | 对「存疑/未检索到」的实质性条款逐条 `detail` 复核官网与附件（PDF 走浏览器） | `{critical_gaps}` |

渲染示意（自动生成段落，未命中变量时用 `未检索到` 兜底）：

```markdown
## 9. 合理化寻源路径建议

1. **换关键词重搜**：当前「{product}」参数公开证据不足，建议改用通用品类词 +
   关键参数值重新检索（如「{alias_hint} 中标 / 采购公告」），并注意 so360
   风控时降级到 WebSearch / 浏览器。
2. **沿中标品牌反查同款/替代**：从第 2 章中标记录锁定高频品牌「{top_brand}」，
   反查其官网产品页与型号矩阵，锁定替代型号。
3. **直接源头厂商索要证明材料**：优先联系「{best_candidate}」（厂家 {vendor}），
   索取检测报告、应答偏离表、授权书，重点补齐「{gap_params}」等未达标参数书面数据。
4. **锁定授权代理/经销商**：通过 {vendor} 官网「代理查询/联系我们」或黄页渠道
   定位本地授权代理，获取盖章报价与供货承诺（黄页来源需标注「需核实」）。
5. **关键缺口定向核验**：对属实质性条款的「{critical_gaps}」逐条用 detail 复核
   官网正文与附件；仍无公开证据的，一律写「需厂商书面确认」，不得自行判满足。
```

### 5.4 可替换变量推导规则（自动生成用）

| 变量 | 推导 |
|------|------|
| `{product}` | `m["product"]` |
| `{best_candidate}` | 排序后 `candidates[0]["name"]`（无则 `未检索到`） |
| `{vendor}` | 排序后 `candidates[0]["vendor"]`（无则 `未检索到`） |
| `{top_brand}` | 遍历全部公开 `bid_records`（`public=true`）统计 `brand` 频次，取最高者；无则 `未检索到` |
| `{alias_hint}` | 优先 `extra["alias_hint"]`，否则用 `product` 去品牌/型号限定词后的主干（简单实现：去第一个空格后段 ⚠ 可让 agent 注入更准） |
| `{gap_params}` | 排序后最优候选 status ∈ {部分满足, 存疑, 未检索到} 的参数 `text` 去重拼接（超过 3 条截断 + `…`），空则 `（无）` |
| `{critical_gaps}` | 同上，但仅取 `存疑` + `未检索到` |

> `{alias_hint}` 若难以可靠自动抽取，**默认回退为**：提示「用产品主词 + 中标/采购/厂 等词组合重试」，并把该变量交给 `extra.json` 注入（保持脚本无重语义理解）。

### 5.5 `render_report` 尾部接入

在现有第 8 章末尾 `L.append("")` 之后：

```python
L += _render_sourcing_guide(m, extra)
```

---

## 6. 回归风险评估

### 6.1 必须保持不变（红线）

| 现有语义 | 是否改动 | 说明 |
|---------|---------|------|
| 满足/部分满足 必须带 evidence + http(s) source，否则 `match` 报错 | ❌ 不变 | 只新增 `gap`，不动现有校验 |
| `VALID_STATUS = ["满足","部分满足","存疑","未检索到"]` | ❌ 不变 | 非法状态仍报错 |
| login-wall（`LOGIN_WALLED_HOSTS`）中标记录标 `public=false` 并剔除 | ❌ 不变 | `_render_bid_table` / `compute_stats` 逻辑不动 |
| `_bid_availability` 四态 → 投标可用性映射 | ❌ 不变 | 仅列顺序在表中前移，映射值不变 |
| 退出码 0/2/4/5、source_status 三态、reason 归类 | ❌ 不变 | 与本次改动无交集 |
| `conflict` 参数矛盾/取严检测 | ❌ 不变 | 独立模块，输入输出不动 |
| `stats`（品牌/采购/中标/单价区间） | ❌ 不变 | 只统计 `public=true` 的 bid_records，不受排序影响（Top 统计本身按 count 排序） |

### 6.2 会受影响的语义 / 需更新的测试断言

| 受影响点 | 影响 | 处理 |
|---------|------|------|
| `render_matrix_md` 输出列数 | 5 列 → 6 列 | 所有针对偏离表 markdown 的精确断言必须更新列头/分隔行 |
| `match --json` 输出 | `candidates[]` 顺序变化 + 新增 `score`/`compliance_ratio`；`rows[]` 顺序变化 + 新增 `gap` | 顺序相关断言更新；字段为**纯增量**，旧消费者按 key 读取不受影响 |
| `render_report` 第 3 章 | 新增「符合分」列，候选顺序变化 | 对比表断言更新 |
| `render_report` 第 5 章 | 候选略过（阈值）→ 缺若干候选小节 | 新增「省略占位」断言 |
| `render_report` 尾部 | 新增第 9 章 | 报告总章数 8 → 9；`output-template.md`、`SKILL.md` 引用处同步 |
| `candidates-example.json` | 无 `gap` 字段 | 验证向后兼容：不报错、`gap` 渲染 `-` |
| 文档 | `output-template.md` 第 3/5 章列头、末尾 extra 结构、`SKILL.md` 第 3 步/第 5 步的 8 章→9 章 | 同步更新 |

### 6.3 关键边界用例（QA 需覆盖）

1. 旧 candidates.json 无 `gap` → `match` / `report` 均不报错。
2. `gap` 仅存在于「部分满足」→ 表内正确显示；「满足」无 gap → 显示 `-`。
3. 空 `params`（候选参数全缺省为「未检索到」）→ `compliance_ratio=0`，`_score_candidate` 不除零（`total==0` 分支）。
4. 全部候选 `compliance_ratio < 0.35` → 每个候选都省略，第 3 章仍可见对比。
5. 手写 `matrix.json`（无 `score/compliance_ratio`）→ `render_report` 防御性重算，不崩。
6. `extra.sourcing_guide` 为 string / list / 缺省 → 三种形态均正确渲染。

---

## 7. 改动文件清单（供 Engineer 对照）

| 文件 | 改动 |
|------|------|
| `scripts/fetch.py` | 新增 `STATUS_SCORE`/`STATUS_SORT_KEY`/`_score_candidate`/`_render_sourcing_guide` 常量与函数；`match_matrix` 增 `gap`/`score`/`compliance_ratio` 并排序；`render_matrix_md` 6 列 + `omit_ratio` 参数；`render_report` 第 3 章加「符合分」、第 5 章传阈值、尾部接第 9 章；`report` 子命令加 `--omit-ratio` |
| `references/output-template.md` | 第 3 章表头加「符合分」；第 5 章表头加「不符合点」；末尾 extra.json 结构加 `matrix`/`sourcing_guide`；章节总数 8→9 |
| `SKILL.md` | 报告结构引用处 8 章→9 章；第 4 步四态说明处补 `gap` 字段约定 |
| `examples/candidates-example.json` | （可选）为 P2 补样例 `gap`，作为新结构示例 |

> Engineer 只改代码、不新增第三方依赖；QA 按 §6.3 用例回归相关 CLI（match/report 为主，search/detail/stats/conflict 不受影响但需跑通冒烟）。