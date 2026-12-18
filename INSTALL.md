# 安装说明（INSTALL）

## 使用者安装（无需任何开发环境，仅限内部使用）

方式 A（Qoder）：设置/技能管理 → 「安装技能」→ 选择 `product-sourcing-<版本>.zip`（如 1.3.2） → 技能列表出现 `product-sourcing` 即完成。

方式 B（任意 AI 助手）：把 zip 文件发给内部同事使用的 AI，说"把这个 zip 安装为技能"。AI 会解压到技能目录：
- WorkBuddy（Windows）：`C:\Users\<用户名>\.workbuddy\skills\product-sourcing\`
- WorkBuddy（macOS/Linux）：`~/.workbuddy/skills/product-sourcing/`
- Qoder（Windows）：`C:\Users\<用户名>\.qoder\skills\product-sourcing\`
- Qoder（macOS/Linux）：`~/.qoder/skills/product-sourcing/`
- 国内版 Qoder：把 `.qoder` 换成 `.qoder-cn`
- Claude Code：`~/.claude/skills/product-sourcing/`

方式 C（手动）：解压 zip，使 `SKILL.md` 直接位于 `product-sourcing` 目录根部（不要多套一层目录），再放到上述技能目录。

## 验证

1. 技能列表中出现 `product-sourcing`；
2. （可选，需 Python）在技能目录执行：`python scripts/fetch.py --version` → 输出与 `SKILL.md` 的 `metadata.version` 一致。

## 使用示例

对 AI 说：

```
帮我找"多链路聚合设备"，参数：6路5G、IP66、12000mAh 电池，
查历史中标记录、中标品牌、厂家和联系方式。
```

## 常见问题

- **没有 Python**：不影响使用，AI 按 SKILL.md 用 WebFetch/浏览器执行同样流程。
- **检索结果与查询不匹配（退出码 5）**：换关键词，或让 AI 用内置浏览器打开目标站点检索。
- **公司网络限制**：技能不使用任何付费 API；被反爬拦截的站点已列入禁用清单，不会强行抓取。
- 价格/参数/联系方式均为公开信息，最终以厂商书面确认为准。
