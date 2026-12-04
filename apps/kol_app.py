"""KOL Finder 达人助手 - one page of the combined app (run: streamlit run app.py)."""

from __future__ import annotations

import urllib.parse
from datetime import date

import pandas as pd
import streamlit as st

from kol import ai, db, demo, metrics, pipeline
from kol.config import load_settings
from kol.instagram import InstagramClient, InstagramError
from kol.mailer import MailError, send_email

settings = load_settings()


@st.cache_resource
def get_kol_conn():
    return db.connect(settings.db_path)


conn = get_kol_conn()


def flash(msg: str) -> None:
    """Show a success message after the page reloads."""
    st.session_state["flash"] = msg
    st.rerun()


if "flash" in st.session_state:
    st.success(st.session_state.pop("flash"))

# ------------------------------------------------------------------ sidebar
st.sidebar.title("🔎 KOL Finder")
page = st.sidebar.radio("功能", ["① 找达人", "② 达人列表", "③ 联络与跟进", "⚙️ 设置状态"])

demo_mode = st.sidebar.toggle(
    "演示模式（虚构数据）",
    value=not settings.has_instagram,
    help="没配置 Instagram API 时用虚构达人试用全部流程。",
)
if not settings.has_instagram and not demo_mode:
    st.sidebar.warning("还没配置 Instagram API，只能用演示模式。")
    demo_mode = True

existing = db.campaigns(conn)
campaign = st.sidebar.selectbox("当前项目（商品）", existing + ["＋ 新建项目"]) if existing else "＋ 新建项目"
if campaign == "＋ 新建项目":
    campaign = st.sidebar.text_input("新项目名称", value="dog-car-seat-cover").strip()
camp = db.get_campaign(conn, campaign) if campaign else None

st.sidebar.caption(
    f"Claude AI：{'✅' if settings.has_ai else '❌ 未配置'}　"
    f"Instagram：{'✅' if settings.has_instagram else '❌'}　"
    f"邮箱：{'✅' if settings.has_email else '❌'}"
)


def fetch_profile(username: str) -> dict:
    if demo_mode:
        return demo.profile(username)
    return InstagramClient(settings).profile(username)


# ------------------------------------------------------------------ page 1
if page == "① 找达人":
    st.header("① 根据商品特点找达人")
    if not campaign:
        st.info("先在左边填一个项目名称。")
        st.stop()

    c1, c2 = st.columns([3, 1])
    product = c1.text_area(
        "商品特点（中文或英文都可以）",
        value=(camp or {}).get("product", "") or
        "防水防刮狗狗汽车座椅套，适合中大型犬，带安全带扣和侧挡板，可机洗，适合自驾露营。售价 A$69",
        height=110,
    )
    brand = c2.text_input("品牌/店铺名", value=(camp or {}).get("brand", "") or "My Brand")

    st.subheader("第 1 步：生成搜索标签")
    if st.button("🤖 让 AI 生成标签和理想达人画像"):
        try:
            with st.spinner("Claude 正在分析商品…"):
                st.session_state["kw"] = ai.suggest_keywords(settings, product)
        except ai.AIError as e:
            st.error(str(e))
    kw = st.session_state.get("kw")
    if kw:
        a, b = st.columns(2)
        a.markdown("**理想达人类型**\n\n" + "\n".join(f"- {x}" for x in kw["creator_types"]))
        b.markdown("**要避开的账号**\n\n" + "\n".join(f"- {x}" for x in kw["avoid"]))
    default_tags = (kw or {}).get("hashtags") or (camp or {}).get("hashtags") or []
    tags_text = st.text_input(
        "搜索用的标签（逗号分隔，可自己改）。注意：Instagram 每 7 天最多查 30 个不同标签。",
        value=", ".join(default_tags),
    )
    tags = [t.strip().lstrip("#").lower() for t in tags_text.split(",") if t.strip()]
    db.save_campaign(conn, campaign, product, brand, tags)

    st.subheader("第 2 步：查标签热帖，收集候选达人")
    kind = st.radio("帖子类型", ["top_media", "recent_media"], horizontal=True,
                    format_func=lambda k: "热门帖" if k == "top_media" else "最新帖（24小时内）")
    chosen = st.multiselect("这次查哪些标签", tags, default=tags[:3])
    if st.button("🔍 查热帖"):
        posts: list[dict] = []
        for t in chosen:
            try:
                posts += demo.hashtag_posts(t) if demo_mode else \
                    InstagramClient(settings).hashtag_media(t, kind)
            except InstagramError as e:
                st.error(f"#{t}：{e}")
        st.session_state["posts"] = posts
        st.session_state["candidates"] = metrics.extract_mentions(
            [p.get("caption") for p in posts])

    posts = st.session_state.get("posts", [])
    if posts:
        st.caption(
            "Instagram 官方接口不告诉我们发帖人是谁，所以：①自动提取帖子里 @ 到的账号作为候选；"
            "②互动高的帖子可点链接打开，看到发帖人后手动加进下面的名单。")
        df = pd.DataFrame(posts)
        df["互动"] = df["like_count"].fillna(0) + df["comments_count"].fillna(0)
        st.dataframe(
            df.sort_values("互动", ascending=False)[["hashtag", "互动", "caption", "permalink"]],
            column_config={"permalink": st.column_config.LinkColumn("打开帖子")},
            hide_index=True, height=260,
        )

    st.subheader("第 3 步：确认候选名单，抓取资料并 AI 打分")
    base = st.session_state.get("candidates", [])
    if demo_mode and not base:
        base = demo.usernames()
    manual = st.text_area("候选达人用户名（每行一个，可粘贴主页链接）", value="\n".join(base), height=140)
    up = st.file_uploader("或上传 CSV（Modash / HypeAuditor 等工具导出的达人表都可以）", type="csv")
    names = [metrics.clean_username(x) for x in manual.splitlines()]
    if up is not None:
        names += pipeline.usernames_from_csv(up.getvalue())
    names = list(dict.fromkeys(n for n in names if n))
    known = {i["username"] for i in db.list_influencers(conn, campaign)}
    skip_known = st.checkbox("跳过已经分析过的", value=True)
    todo = [n for n in names if not (skip_known and n in known)]
    st.write(f"共 {len(names)} 个，待分析 {len(todo)} 个。")

    if st.button(f"📥 抓取并分析 {len(todo)} 个达人", disabled=not todo):
        bar = st.progress(0.0)
        ok, failed = 0, []
        for i, u in enumerate(todo, 1):
            try:
                prof = fetch_profile(u)
                rec = pipeline.build_record(settings, product, prof,
                                            "demo" if demo_mode else "instagram")
                db.upsert(conn, campaign, u, rec)
                ok += 1
            except (InstagramError, KeyError) as e:
                failed.append(f"@{u}：{e if isinstance(e, InstagramError) else '演示数据里没有'}")
            except ai.AIError as e:
                failed.append(f"@{u}：{e}")
            bar.progress(i / len(todo))
        st.success(f"完成 {ok} 个。去「② 达人列表」查看。")
        if failed:
            st.warning("以下没成功（多数是个人账号，官方接口读不到）：\n\n" + "\n".join(failed))

# ------------------------------------------------------------------ page 2
elif page == "② 达人列表":
    st.header("② 达人汇总")
    rows = db.list_influencers(conn, campaign) if campaign else []
    if not rows:
        st.info("这个项目还没有达人，先去「① 找达人」。")
        st.stop()
    df = pd.DataFrame(rows)
    f1, f2, f3, f4 = st.columns(4)
    min_score = f1.slider("最低综合分", 0, 100, 0)
    au_only = f2.checkbox("只看澳洲", value=False)
    hide_brand = f3.checkbox("隐藏商家账号", value=True)
    need_email = f4.checkbox("只看有邮箱的", value=False)
    view = df[df["score"].fillna(0) >= min_score]
    if au_only:
        view = view[view["located_au"].isin(["yes", "likely"]) | (view["au_signals"].str.len() > 0)]
    if hide_brand:
        view = view[view["is_brand"].fillna(0) == 0]
    if need_email:
        view = view[view["emails"].str.len() > 0]
    view = view.assign(
        主页="https://www.instagram.com/" + view["username"] + "/",
        邮箱=view["emails"].apply(lambda x: ", ".join(x)),
        澳洲线索=view["au_signals"].apply(lambda x: ", ".join(x)),
        风险=view["red_flags"].apply(lambda x: "；".join(x)),
    )
    cols = {
        "username": "账号", "主页": "主页", "followers": "粉丝", "tier": "级别",
        "engagement": "互动率%", "fit_score": "匹配分", "score": "综合分", "niche": "领域",
        "located_au": "在澳洲", "澳洲线索": "澳洲线索", "邮箱": "邮箱", "status": "状态",
        "summary_zh": "简介", "fit_reason_zh": "匹配理由", "风险": "风险",
    }
    table = view[list(cols)].rename(columns=cols)
    st.caption(f"{len(table)} / {len(df)} 个。综合分 = 匹配 45% + 互动率 25% + 粉丝规模 15%（偏好 1千–10万粉）+ 在澳洲 15%。")
    st.dataframe(table, hide_index=True, column_config={"主页": st.column_config.LinkColumn()},
                 height=520)
    st.download_button("⬇️ 导出 CSV（可用 Excel 打开）",
                       table.to_csv(index=False).encode("utf-8-sig"),
                       file_name=f"{campaign}-kols.csv", mime="text/csv")

# ------------------------------------------------------------------ page 3
elif page == "③ 联络与跟进":
    st.header("③ 联络与跟进")
    rows = db.list_influencers(conn, campaign) if campaign else []
    if not rows:
        st.info("这个项目还没有达人。")
        st.stop()

    due = db.due_follow_ups(conn, campaign)
    if due:
        st.warning("今天该跟进（已联系 5 天以上没回复）：" + "、".join("@" + d["username"] for d in due))

    counts = pd.Series([r["status"] for r in rows]).value_counts()
    st.write("　".join(f"{s}：{counts.get(s, 0)}" for s in db.STATUSES))

    labels = {f"@{r['username']}（{r['status']}，综合分 {r['score']}）": r for r in rows}
    inf = labels[st.selectbox("选择达人", list(labels))]
    u = inf["username"]
    st.markdown(f"**{inf['name'] or u}** · {inf['followers'] or 0:,} 粉 · 互动率 {inf['engagement']}% · "
                f"[打开主页](https://www.instagram.com/{u}/)\n\n{inf['summary_zh'] or ''}")

    offer = st.selectbox("合作方式", list(ai.OFFER_TEXT), format_func=lambda k: {
        "gift": "免费寄样（不强制发帖）", "gift_post": "寄样换一条真实测评",
        "paid": "付费合作（先问报价）", "affiliate": "寄样 + 销售佣金/折扣码"}[k])
    follow_up = st.checkbox("这是跟进信（对方还没回复）", value=inf["status"] == "已联系")
    if st.button("🤖 AI 起草"):
        try:
            with st.spinner("Claude 正在写…"):
                d = ai.draft_outreach(settings, (camp or {}).get("product", ""),
                                      (camp or {}).get("brand", ""), inf, offer,
                                      settings.sender_name, follow_up)
            st.session_state[f"s_{u}"] = d["subject"]
            st.session_state[f"b_{u}"] = d["body"]
            st.session_state[f"d_{u}"] = d["dm"]
        except ai.AIError as e:
            st.error(str(e))

    st.caption("⚠️ 草稿只是建议，请先读一遍、按需修改，再点发送。工具不会自动群发。")
    t1, t2 = st.tabs(["📧 邮件", "💬 Instagram 私信"])
    with t1:
        to = st.selectbox("收件人", inf["emails"] or ["（简介里没有邮箱）"])
        subj = st.text_input("主题", key=f"s_{u}")
        body = st.text_area("正文", height=260, key=f"b_{u}")
        can_send = settings.has_email and "@" in to and bool(body.strip())
        if st.button("✉️ 确认发送这一封", disabled=not can_send):
            try:
                send_email(settings, to, subj, body)
                db.log_outreach(conn, campaign, u, "email", subj, body)
                flash(f"已发送给 {to}，状态改为「已联系」，{db.FOLLOW_UP_DAYS} 天后提醒跟进。")
            except MailError as e:
                st.error(str(e))
        if not settings.has_email:
            st.caption("没配置发件邮箱，无法直接发送。可以复制正文自己发。")
    with t2:
        dm = st.text_area("私信内容", height=160, key=f"d_{u}")
        st.code(dm or "（先点 AI 起草）", language=None)
        st.caption("Instagram 不允许程序代发私信：点右上角复制，再打开对方私信窗口粘贴发送。")
        st.link_button("打开私信窗口", f"https://ig.me/m/{urllib.parse.quote(u)}")
        if st.button("✅ 我已手动发出这条私信", disabled=not dm.strip()):
            db.log_outreach(conn, campaign, u, "dm", "", dm)
            flash(f"已记录私信，@{u} 状态改为「已联系」，{db.FOLLOW_UP_DAYS} 天后提醒跟进。")

    st.divider()
    s1, s2 = st.columns([1, 3])
    new_status = s1.selectbox("更新状态", db.STATUSES, index=db.STATUSES.index(inf["status"]))
    notes = s2.text_input("备注（报价、地址、发帖日期等）", value=inf["notes"] or "")
    if st.button("保存状态"):
        db.set_status(conn, campaign, u, new_status, notes)
        flash("已保存")
    hist = db.outreach_history(conn, campaign, u)
    if hist:
        st.markdown("**联络记录**")
        st.dataframe(pd.DataFrame(hist)[["sent_at", "channel", "subject", "body"]], hide_index=True)

# ------------------------------------------------------------------ settings
else:
    st.header("⚙️ 设置状态")
    st.markdown(f"""
| 项目 | 状态 | 用途 |
|---|---|---|
| Claude API（ANTHROPIC_API_KEY） | {'✅ 已配置' if settings.has_ai else '❌ 未配置'} | 生成标签、分析达人、起草外联信 |
| 模型（CLAUDE_MODEL） | `{settings.claude_model}` | |
| Instagram Graph API（IG_ACCESS_TOKEN + IG_USER_ID） | {'✅ 已配置' if settings.has_instagram else '❌ 未配置'} | 查标签热帖、读达人公开资料 |
| 发件邮箱（SMTP_USER / SMTP_PASSWORD） | {'✅ ' + settings.smtp_user if settings.has_email else '❌ 未配置'} | 发外联邮件 |
| 数据文件 | `{settings.db_path}` | 所有达人和联络记录 |

配置方法见 README.md 的「申请账号和密钥」一节。改完 `.env` 后重启程序。
今天：{date.today().isoformat()}
""")
