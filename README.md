# product-sourcing — 产品寻源技能

输入产品名称 + 参数，自动查历史中标记录、反查中标品牌厂家、对比参数，输出产品链接、厂家、公开价格、联系方式与证据。**免费、零第三方依赖、可分发**。

## 安装

1. 用 `scripts/package.ps1` 生成 `dist/product-sourcing-1.0.0.zip`；
2. 在 Qoder 中「安装技能」选择该 zip；
3. 无需安装任何额外环境（Python 3 仅用于加速脚本；没有 Python 时 agent 会自动走 WebFetch/浏览器降级路径）。

## 快速开始

```
帮我找"多链路聚合设备"，参数：6路5G、IP66、12000mAh 电池，查历史中标、厂家和联系方式
```

agent 会按 SKILL.md 工作流执行；也可直接使用脚本：

```bash
python scripts/fetch.py search --source bing --query "多链路聚合设备 厂家"
python scripts/fetch.py search --source suning --query "聚合路由器"
python scripts/fetch.py match --spec spec.json --candidates candidates.json
python scripts/fetch.py report --input matrix.json
```

## 数据源

23 个公开源（必应/苏宁脚本直连；政采云/ggzy/1688/京东/淘宝等浏览器兜底；详见 `references/sources.md`）。被反爬拦截的站点已列入禁用清单，不硬碰。

## 免责声明

仅汇总公开信息；价格、参数、联系方式以来源页面与厂商书面确认为准；不绕过任何登录/验证码/付费墙。

版本 1.0.0
