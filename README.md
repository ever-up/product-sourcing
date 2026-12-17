# product-sourcing — 产品寻源技能

输入产品名称 + 参数，自动查历史中标记录、反查中标品牌厂家、对比参数，输出产品链接、厂家、公开价格、联系方式与证据。**免费、零第三方依赖、可分发。**

## 如果你是使用者（拿到 zip 或目录）

1. **Qoder**：设置/技能管理 → 「安装技能」→ 选择最新版 `product-sourcing-<版本>.zip`。
2. **任意 AI 助手**：把 zip 发给它并说"把这个 zip 安装为技能"，或把 `product-sourcing/` 目录复制到技能目录（如 `~/.qoder/skills/product-sourcing`，确保 SKILL.md 在该目录根下）。
3. 无需安装额外环境；Python 3 仅用于加速，缺失时 agent 自动走 WebFetch/浏览器流程。
4. 验证：技能列表出现 `product-sourcing`；详见根目录 `INSTALL.md`。

## 如果你是维护者（改代码/重新打包）

```bash
python -m unittest discover -s tests      # 全量测试
python scripts/verify_sources.py          # 数据源语义冒烟
powershell -ExecutionPolicy Bypass -File scripts/package.ps1   # 生成 dist/product-sourcing-<版本>.zip
```

版本号单一来源：`scripts/fetch.py` 的 `VERSION`（打包脚本自动读取）。

## 数据源（诚实口径）

23 源注册表：脚本直连已验证 2 个（360 搜索（限频）/苏宁），浏览器兜底 8 个，待验证 13 个；被反爬或服务端降级的站点（含必应）列入禁用清单。详见 `references/sources.md`。

## 免责声明

仅汇总公开信息；价格、参数、联系方式以来源页面与厂商书面确认为准；不绕过任何登录/验证码/付费墙。内部授权使用，见 `LICENSE`。

版本以 `SKILL.md` 的 `metadata.version` 与 `scripts/fetch.py` 的 `VERSION` 为准（变更记录见 `CHANGELOG.md`）
