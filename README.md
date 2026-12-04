# 跨境电商工具箱

中国采购 → 亚马逊澳洲站（Amazon AU）用的两个小工具，合在一个应用里：

| 工具 | 用来做什么 |
|---|---|
| 📡 **选品雷达 Amazon AU** | 关键词市场有多大、竞争多强；竞品价格/BSR/评论走势；估算销量；FBA 利润计算 |
| 🔎 **KOL Finder 达人助手** | 按商品特点找澳洲 Instagram 达人，打分，AI 起草外联信，跟进提醒 |

在自己电脑上运行，浏览器里操作，数据都存在自己电脑上（`data/` 文件夹）。没配置任何东西时两个工具都是**演示模式**（虚构数据），可以先熟悉一遍。

## 安装（只需一次）

先装 **Python 3.12**：<https://www.python.org/downloads/>（Windows 安装时勾选 “Add Python to PATH”）。

**Windows（PowerShell）**
```powershell
cd 下载后的文件夹\ECommerce
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
```

**Mac（终端 zsh）**
```zsh
cd ~/下载后的文件夹/ECommerce
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```


## 每次使用

Windows：`.venv\Scripts\Activate.ps1` 然后 `streamlit run app.py`
Mac：`source .venv/bin/activate` 然后 `streamlit run app.py`

浏览器会自动打开 <http://localhost:8501>。**左上角“工具”里切换选品雷达 / KOL Finder**。关掉终端窗口即停止。

数据文件：`data/radar.db`（选品雷达）、`data/kol.db`（KOL Finder），可以随时备份；想清空哪个就删哪个。

设置都在一个 `.env` 文件里（用记事本 / VS Code 打开），上半部分是 KOL Finder，下半部分是选品雷达。**`.env` 里是密码，不要发给别人，也不会上传 GitHub。**

---

# 📡 选品雷达 Amazon AU

亚马逊**澳洲站**（amazon.com.au）选品数据工具：输入关键词 → 看这个市场有多大、竞争多强、值不值得做；把竞品加入追踪 → 每天记录价格、BSR 排名、评论数，看走势；再用利润计算器算一算能不能赚钱。

在自己电脑上运行，浏览器里操作，数据存在自己电脑上。第一次打开默认是**演示模式**（虚构数据，不联网），可以先熟悉一遍。

### 四个功能

| 页面 | 做什么 |
|---|---|
| ① 关键词市场 | 一次输入几个关键词（如 `dog car seat cover`），读取搜索结果第 1 页。算出前 20 名的**估算月销量/销售额**、中位价、中位评论数、“新品跑出来的”数量、前 3 名份额，给出 **0–100 机会分**，多个关键词并排对比。可以勾选商品加入追踪。 |
| ② 商品追踪 | 粘贴 ASIN 或商品链接，读取详情页：价格、**BSR 排名**、评论数、卖家、是否 FBA、上架日期。每次更新存一份快照，显示 7 天变化和走势图，可以写备注。 |
| ③ 利润计算 | 澳洲 FBA 单件利润：GST（已注册/未注册两种算法）、佣金、FBA 配送费、仓储、广告、退货 → 净利润、净利率、ROI、盈亏平衡广告占比。 |
| ④ 导入页面 | 在浏览器里把亚马逊页面另存为 `.html`，拖进来就能入库。**完全不涉及自动抓取**，被拦住时用它。 |

#### 销量是怎么估的
1. **“X+ bought in past month”**：亚马逊自己在搜索页和详情页显示的上月购买量（如 300+），是真实数据的下限。工具取区间中间值（300+ → 350 件）。没有这个标记的说明上月不到 50 件，按 15 件算。
2. **BSR 排名**：月销量 ≈ A × BSR^-0.85，不同类目 A 不同。默认值是粗估（锚点：2026 年 12 月实测宠物用品 BSR 90 显示 300+）。
3. **自动校准**：每次读取的详情页如果同时有 BSR 和购买标记，就是一个校准点；攒到 3 个以上，模型自动按你的真实数据修正。

所有销量都是**估算**，用来比较关键词和竞品，不是精确数字。

#### 机会分怎么算
需求 30%（前 20 名估算月销售额）+ 竞争 25%（中位评论数越少越好）+ 新品机会 15%（评论不到 200 但月销 100+ 的商品数）+ 价格 15%（中位价 A$30–120 最好）+ 集中度 15%（前 3 名不要垄断）。
≥65 值得深入；45–65 要做差异化；<45 谨慎。


### 读取方式和设置（.env）

用记事本 / VS Code 打开 `.env`。不改也能用。

| 设置 | 默认 | 说明 |
|---|---|---|
| `FETCH_MODE` | `requests` | `requests` 直接读取；`browser` 用电脑上的 Chrome/Edge 读取（更像真人浏览，被拦概率低，需先 `pip install -r requirements-browser.txt`）；`off` 不自动读取，只用导入 |
| `MIN_DELAY_SECONDS` / `MAX_DELAY_SECONDS` | 8 / 15 | 每页之间随机停顿（最少 3 秒） |
| `DAILY_PAGE_LIMIT` | 150 | 每天最多读取页数（搜索页、详情页都算） |

**如果提示“机器人验证，已自动停止”**：今天先别读了；或者把 `FETCH_MODE` 改成 `browser`；或者用 ④ 导入页面。


### 自动每天更新（可选）

先在 app 里把要追踪的商品加好，然后：

**Windows（任务计划程序）**
1. 开始菜单搜索“任务计划程序” → 右边“创建基本任务” → 名字 `选品雷达` → 每天 → 时间（如早上 9:00）→ “启动程序”。
2. 程序：`C:\你的路径\ECommerce\.venv\Scripts\python.exe`
   参数：`-m radar.refresh`（想同时重新读取关键词：`-m radar.refresh --keywords`）
   起始于：`C:\你的路径\ECommerce`

**Mac（crontab）**
终端运行 `crontab -e`，加一行（每天 9 点）：
```
0 9 * * * cd ~/你的路径/ECommerce && .venv/bin/python -m radar.refresh >> data/refresh.log 2>&1
```
电脑需要开着且联网。


### Amazon SP-API（官方接口，开了卖家账号后再配）

开了澳洲卖家账号（Seller Central，约 A$49.95/月）后，可以用官方接口读取任何 ASIN 的 BSR 和价格，**不需要读网页、不会被拦**。配置后“商品追踪”的更新会自动改用 SP-API（评论数和购买标记官方接口没有，仍需偶尔读详情页或导入）。

1. Seller Central → 右上角 **Apps and Services → Develop Apps** → 注册为开发者（选“私有开发者，只给自己的店铺用”）。角色勾选 **Product Listing** 和 **Pricing**。
2. 审核通过后 **Add new app client** → 类型 SP-API → 保存后看到 **LWA client ID / client secret**，填到 `SPAPI_CLIENT_ID=`、`SPAPI_CLIENT_SECRET=`。
3. 在 app 列表点 **Authorize** → 生成 **Refresh token**（以 `Atzr|` 开头），填到 `SPAPI_REFRESH_TOKEN=`。
4. 重启程序，“设置与说明”页显示 ✅ 即成功。

**`.env` 里是密码，不要发给别人，也不会上传 GitHub。**


### 合规与风险（请读一下）

- **亚马逊的使用条款不允许用机器人批量抓取网站数据。** 本工具的设计是**个人、低频**读取公开页面：一次只读一页、每页停 8–15 秒、每天最多 150 页、遇到验证码立即停止、不破解验证码、不换 IP。这和你自己慢慢点开页面的量差不多，但它仍然是自动读取，风险是 IP 被临时限制（频繁出现验证码），停一两天一般会恢复。
- 风险最低的两条路：**④ 导入页面**（就是你自己浏览）和 **SP-API**（官方接口）。
- 读到的数据只自己用于选品，**不要转售或公开发布**。
- 不建议去逆向 Helium 10 / Jungle Scout 等工具的接口（违反它们的条款）。另外 Keepa 的 API 目前**不支持澳洲站**，所以没有接入。


### 常见问题
- **搜索页没有解析出商品**：亚马逊可能改了页面结构。在浏览器里把那个页面另存为 `.html`，发给开发者（Claude）修一下解析规则。
- **评论数/价格显示为空**：有些商品（缺货、多变体）页面上没有这些信息，属于正常。
- **估算销量差很多**：多读一些详情页（攒校准点），“设置与说明”页会显示校准状态。
- **浏览器模式报错找不到 Chrome**：装 Google Chrome 或 Microsoft Edge 即可（Windows 自带 Edge）。


---

# 🔎 KOL Finder 达人助手

输入商品特点 → 自动找 Instagram 上合适的（澳洲）达人 → 汇总资料并打分 → AI 起草外联信，你确认后发送 → 跟进提醒。

### 它怎么工作

| 步骤 | 页面 | 做什么 |
|---|---|---|
| 1 | ① 找达人 | 写商品特点，Claude 生成搜索标签和“理想达人画像” |
| 2 | ① 找达人 | 用 Instagram **官方接口**查这些标签的热门帖，自动提取帖子里 @ 到的账号；也可以粘贴用户名，或上传其他达人工具导出的 CSV |
| 3 | ① 找达人 | 逐个读取达人公开资料：粉丝、最近 12 条帖子的互动率、简介里的邮箱、澳洲线索；Claude 判断领域、是否在澳洲、和商品匹配度、风险（买粉、推竞品等） |
| 4 | ② 达人列表 | 按综合分排序、筛选、导出 Excel |
| 5 | ③ 联络与跟进 | Claude 写英文邮件/私信草稿 → 你修改 → 点一次发一封；私信由你手动粘贴发送；5 天未回复自动提醒跟进 |

综合分 = 匹配度 45% + 互动率 25% + 粉丝规模 15%（偏好 1千–10万粉的小达人，便宜、互动好、愿意换样品）+ 在澳洲 15%。

#### 为什么不是“全自动”
- **Instagram 禁止爬虫和自动群发私信**，会封号。本工具只用 Meta 官方接口，私信由你手动发。
- 官方的标签搜索**不告诉你发帖人是谁**，所以新达人主要来自帖子里的 @提及，或你点开高互动帖子看到后加进来。想完全自动按“澳洲 + 宠物 + 1万–10万粉”筛选，需要付费达人库（Modash、HypeAuditor 等，约 US$200+/月），它们导出的 CSV 可以直接上传。
- 官方接口只能读**商业/创作者账号**。大部分带货达人都是，个人账号会显示“读不到”。


### 申请账号和密钥

用记事本 / VS Code 打开 `.env` 填写，保存后重启程序。**`.env` 里是密码，不要发给别人，也不会上传 GitHub。**

#### 1. Claude API（必需，约 5 分钟）
1. 打开 <https://console.anthropic.com>，注册并充值（最少 US$5）。
2. 左侧 **API Keys → Create Key**，复制以 `sk-ant-` 开头的密钥，填到 `ANTHROPIC_API_KEY=`。
3. 费用参考：分析 1 个达人约 US$0.02，100 个达人约 US$2；起草一封信约 US$0.01。想更省可设 `CLAUDE_MODEL=claude-sonnet-5-5`（约一半价格）。

#### 2. Instagram 官方接口（真实数据必需，约 30–60 分钟）
需要：一个**品牌用的 Instagram 账号** + 一个 **Facebook 主页**。

1. **Instagram 改成专业账号**：手机 Instagram → 设置 → 账号类型和工具 → 切换为专业账号 → 选“商家”或“创作者”。
2. **建 Facebook 主页并关联**：在 Facebook 建一个品牌主页 → 主页设置 → 关联的账号 → Instagram → 登录你的品牌 IG。
3. **建开发者应用**：打开 <https://developers.facebook.com> → 我的应用 → 创建应用 → 类型选 **Business（商务）** → 在应用里添加 **Instagram（Instagram API with Facebook Login / 通过 Facebook 登录）**。
4. **拿访问令牌**：打开 <https://developers.facebook.com/tools/explorer>
   - 右边选你的应用 → “用户令牌” → 勾选权限：`instagram_basic`、`pages_show_list`、`pages_read_engagement`、`business_management` → Generate Access Token，登录授权。
5. **拿 IG 用户 ID**：在同一页面的查询框输入 `me/accounts?fields=name,instagram_business_account` 点提交，结果里 `instagram_business_account` 下的 `id`（一串数字）填到 `IG_USER_ID=`。
6. **换成 60 天长期令牌**：打开 <https://developers.facebook.com/tools/debug/accesstoken>，粘贴刚才的令牌 → Debug → 页面底部 **Extend Access Token**，把新令牌填到 `IG_ACCESS_TOKEN=`。
7. **每 60 天**重复第 4、6 步更新令牌（过期时程序会显示错误信息）。

说明：应用只给你自己的账号用时，一般不需要提交 Meta 审核。如果查标签时报权限错误（提示需要 *Instagram Public Content Access*），需要在应用后台完成商家验证并申请该功能。限制：每 7 天最多查 30 个不同标签；读取达人资料约每小时 200 次。

#### 3. 发件邮箱（可选，用于直接发邮件）
建议另开一个品牌专用 Gmail。
1. Google 账号 → 安全性 → 开启**两步验证**。
2. 打开 <https://myaccount.google.com/apppasswords> 生成“应用专用密码”（16 位）。
3. 填写 `SMTP_USER=你的gmail地址`、`SMTP_PASSWORD=16位应用密码`、`SENDER_NAME=签名名字`。

不配置也可以：复制草稿用自己的邮箱发，再在 app 里改状态。


### 合规提醒（澳洲）
- **Spam Act 2003**：只给达人**公开写在主页上的商务邮箱**发与其工作相关的合作邀请；邮件里要有你的真实身份和退订方式（AI 草稿已包含“Reply STOP”）。对方说不要就标记“不合适”，不再联系。
- **ACCC 达人营销规定**：寄样或付费合作的帖子，达人需要标注 #ad / #gifted / Paid partnership。合作时提醒对方。
- **Instagram 条款**：不要用其他工具爬数据或自动发私信。


### 常见问题
- **“不是商业/创作者账号”**：对方是个人账号，官方接口读不到，换下一个。
- **“Invalid OAuth access token” / “Session has expired”**：令牌过期，按上面第 2 部分第 4、6 步更新。
- **AI 分数都是 50**：没配置 `ANTHROPIC_API_KEY`。
- **想清空重来**：关掉程序，删除 `data/kol.db`。


---

## 开发
```
pip install -r requirements-dev.txt
ruff check .
pytest
```

```
app.py              启动入口（两个工具的导航）
apps/radar_app.py   选品雷达界面      radar/   选品雷达逻辑
apps/kol_app.py     KOL Finder 界面   kol/     KOL Finder 逻辑
tests/radar/  tests/kol/                各自的测试
docs/requirements/  REQ-001 KOL Finder，REQ-002 选品雷达
docs/design/        DES-001 KOL Finder，DES-002 选品雷达
```
