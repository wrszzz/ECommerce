# DES-002 Amazon 澳洲站选品雷达（对应 REQ-002）

## 方案概述
Python 3.12 + Streamlit（本地网页界面）+ SQLite。数据来源按风险从低到高：
导入另存页面（零风险）→ SP-API 官方接口（需卖家账号）→ 低频读取公开页面（默认）。

```
apps/radar_app.py      Streamlit 界面（4 个功能页 + 设置）
radar/config.py        读取 .env
radar/fetch.py         低频读取：随机停顿、每日上限、验证码即停；requests 或本机 Chrome（playwright）
radar/parse.py         解析搜索页、详情页（BeautifulSoup，选择器 2026-12 对照真实页面核对）
radar/spapi.py         SP-API：LWA 令牌、Catalog Items 2022-04-01（BSR）、Product Pricing v0（报价）
radar/estimate.py      购买标记换算 + BSR 幂函数销量模型 + 自动校准
radar/analysis.py      关键词市场汇总与机会分；利润计算（Decimal）
radar/db.py            products / snapshots / keyword_runs / keyword_results / fetch_log
radar/pipeline.py      读取 → 解析 → 入库；导入 HTML
radar/demo.py          虚构数据（ASIN 以 DEMO 开头）
radar/refresh.py       命令行定时更新
```

## 备选方案对比
| 方案 | 优点 | 缺点 | 结论 |
|---|---|---|---|
| A. Keepa API | 有完整历史价格/BSR | **不支持 amazon.com.au**；€49/月起 | 不可用 |
| B. 第三方抓取 API（Rainforest、ScraperAPI 等） | 稳定、不封 IP | 按次收费（约 US$50+/月），数据仍来自抓取 | 以后量大再考虑，接口可加在 fetch 层 |
| C. 本地低频读取 + 导入 + SP-API（**选用**） | 免费、数据完全自己掌握、能逐步改进 | 可能遇到验证码；没有历史数据，需要自己积累；销量是估算 | v0.1 采用 |
| D. 浏览器扩展 | 用户真实浏览，最不易被拦 | 开发和维护成本高，不能定时 | 以后可选 |

## 销量模型
- 购买标记是真实下限：50+、100+…900+、1K+、2K+…；取区间中点。
- 无标记的搜索卡片按 15 件/月（澳洲站标记起点是 50+）。
- BSR 曲线：units = A × BSR^-0.85。A 默认 18,000（宠物用品；锚点：BSR 90 显示 300+，2026-12 实测），其他类目按相对规模系数。
- 校准：每个同时有 BSR 和标记的详情页快照是一个点；≥3 点时整体系数取中位比值，某类目 ≥3 点时该类目单独拟合 A。

## 机会分（0–100）
需求 30%（前 20 名估算月销售额，A$5k→0、A$300k→100，对数）+ 竞争 25%（中位评论数 50→100、3000→0，对数）+ 新品机会 15%（评论 <200 且月销 ≥100 的占比，40% 封顶）+ 价格 15%（中位价在 A$30–120 满分）+ 集中度 15%（前 3 名销售额占比 40%→100、85%→0）。

## 风险与对策
- 亚马逊条款禁止机器人抓取 → 个人低频使用、遇验证码即停、提供导入和 SP-API 两条合规路径，README 写明。
- 页面结构变化 → 所有字段可空；测试固定样例；解析失败时提示用户另存页面供修复。
- 销量估算偏差 → 标明“粗估”，显示估算依据，自动校准。

## 工作量与任务拆分
- [x] 解析与测试 · [x] 读取与限速 · [x] 数据库 · [x] 销量模型 · [x] 机会分与利润 · [x] 界面 · [x] SP-API · [x] 演示数据 · [x] 文档
