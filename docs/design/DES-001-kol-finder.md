# DES-001 达人工具技术方案（对应 REQ-001）

## 方案概述
Python + Streamlit 本地网页 app，SQLite 存数据，Claude API 做分析和起草，Instagram Graph API 取数据，SMTP 发邮件。

## 备选方案对比
| 方案 | 优点 | 缺点 |
|---|---|---|
| A. 官方 Graph API + CSV 导入（选用） | 免费、合规、不会封号 | 标签帖不返回发帖人，找新达人是半自动；只能读商业/创作者账号；每 7 天 30 个标签 |
| B. 付费达人库 API（Modash、HypeAuditor 等） | 可直接按国家/领域/粉丝数筛选，全自动，有受众画像 | 约 US$200+/月起；需要合同 |
| C. 爬虫 / 非官方接口 | 免费、数据多 | 违反 Instagram 条款，账号和 IP 会被封，法律风险，不做 |

推荐 A 起步；B 的数据可先通过“导出 CSV → 导入”使用，确认有效后再写 API 接入。

## 数据结构
- campaigns(name, product, brand, hashtags)
- influencers(username+campaign 主键, 资料字段, 指标, AI 分析, status, last_contact, next_follow_up, notes)
- outreach(id, username, campaign, channel, subject, body, sent_at)

## 模块
- kol/instagram.py：hashtag_id / hashtag_media / profile（Business Discovery）
- kol/metrics.py：纯函数（互动率、级别、邮箱、@提及、澳洲线索、打分），全部单测
- kol/ai.py：suggest_keywords / analyse_profile / draft_outreach，JSON Schema 结构化输出，无 key 时有退化逻辑
- kol/pipeline.py：资料 → 打分记录；CSV 解析
- kol/db.py：SQLite
- kol/mailer.py：单封 SMTP 发送
- app.py：界面

## 风险与对策
- 访问令牌 60 天过期 → README 写明续期步骤；报错信息直接显示。
- Hashtag 限额 → 界面提示，每次只选几个标签。
- AI 判断可能出错 → 只作参考，列表显示理由和风险；外联必须人工确认。
- Spam Act 2003 → 只发给公开的商务邮箱，邮件里有发件人身份和退订说明。

## 任务拆分
见 Issue checklist；v0.1 全部完成。
