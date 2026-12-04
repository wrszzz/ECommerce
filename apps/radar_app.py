"""选品雷达 Amazon AU - one page of the combined app (run: streamlit run app.py)."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from radar import __version__, db, demo, pipeline
from radar.analysis import ProfitInput, market_summary, profit, verdict
from radar.config import load_settings
from radar.estimate import SalesModel
from radar.fetch import BlockedError, Fetcher, FetchError, LimitReached

settings = load_settings()


@st.cache_resource
def get_radar_conn():
    return db.connect(settings.db_path)


conn = get_radar_conn()


@st.cache_resource
def get_radar_fetcher():
    return Fetcher(settings, lambda d: db.fetch_count(conn, d), lambda d: db.add_fetch(conn, d))


fetcher = get_radar_fetcher()
model = SalesModel(db.calibration_points(conn))


def flash(msg: str, kind: str = "success") -> None:
    st.session_state["flash"] = (kind, msg)
    st.rerun()


if "flash" in st.session_state:
    kind, msg = st.session_state.pop("flash")
    getattr(st, kind)(msg)


def csv_download(df: pd.DataFrame, name: str, label: str = "导出 CSV（Excel 可打开）") -> None:
    st.download_button(label, df.to_csv(index=False).encode("utf-8-sig"), file_name=name, mime="text/csv")


def money(x) -> str:
    return "—" if x is None or pd.isna(x) else f"A${x:,.2f}"


# ------------------------------------------------------------------ sidebar
st.sidebar.title("📡 选品雷达")
st.sidebar.caption(f"Amazon 澳洲站 · v{__version__}")
page = st.sidebar.radio("功能", ["① 关键词市场", "② 商品追踪", "③ 利润计算", "④ 导入页面", "⚙️ 设置与说明"])

has_real = any(r["source"] != "demo" for r in db.keyword_runs(conn)) or any(
    not p["demo"] for p in db.tracked_products(conn)
)
demo_mode = st.sidebar.toggle(
    "演示模式（虚构数据，不联网）",
    value=not has_real,
    help="打开时不访问亚马逊，用虚构数据演示全部功能。关掉后读取真实页面。",
)
if not demo_mode and not settings.can_fetch:
    st.sidebar.warning("FETCH_MODE=off：自动读取已关闭，只能导入页面。")
st.sidebar.caption(
    f"读取方式：{ {'requests': '直接读取', 'browser': '浏览器', 'off': '关闭'}[settings.fetch_mode] }　"
    f"今天剩余：{fetcher.remaining_today()} 页　"
    f"SP-API：{'✅' if settings.has_spapi else '未配置'}"
)


def spapi_client():
    if not settings.has_spapi or demo_mode:
        return None
    from radar.spapi import SpApiClient

    return SpApiClient(settings)


# ------------------------------------------------------------------ page 1
if page == "① 关键词市场":
    st.header("① 关键词市场调研")
    st.caption("输入买家会搜的英文关键词 → 读取亚马逊澳洲站搜索结果第 1 页 → 估算这个市场的月销量、竞争强度和机会分。")

    with st.form("kw"):
        c1, c2 = st.columns([3, 1])
        kws = c1.text_area(
            "关键词（每行一个）",
            value="dog car seat cover\nweighted vest\ncouples gift box",
            height=100,
        )
        deep = c2.number_input(
            "同时读取前几名的详情页", 0, 20, 0,
            help="详情页有 BSR 排名、上架日期、卖家等，用来校准销量模型。每个详情页算 1 页读取额度，速度约 10 秒/页。",
        )
        go = st.form_submit_button("开始读取", type="primary")
    if go:
        keywords = [k.strip() for k in kws.splitlines() if k.strip()]
        status = st.status("读取中…（每页之间会停 8–15 秒，避免给亚马逊造成压力）", expanded=True)
        done, problems = 0, []
        for kw in keywords:
            try:
                _, w = pipeline.run_keyword(
                    conn, kw, fetcher=fetcher, demo_mode=demo_mode, deep=int(deep), progress=status.write
                )
                problems += w
                done += 1
            except (BlockedError, LimitReached) as e:
                problems.append(str(e))
                break
            except FetchError as e:
                problems.append(f"{kw}：{e}")
        status.update(label=f"完成 {done}/{len(keywords)} 个关键词", state="complete")
        for p in problems:
            st.warning(p)
        if done and not problems:
            flash(f"已读取 {done} 个关键词。")

    runs = db.keyword_runs(conn)
    if not runs:
        st.info("还没有数据。点上面的“开始读取”。")
        st.stop()

    # comparison table: latest run of each keyword
    latest: dict[str, dict] = {}
    for r in runs:
        latest.setdefault(r["keyword"], r)
    comp = []
    for kw, r in latest.items():
        s = market_summary(db.keyword_results(conn, r["id"]))
        if not s["n"]:
            continue
        comp.append({
            "关键词": kw, "机会分": s["score"], "前20估月销量(件)": s["est_units_month"],
            "前20估月销售额": s["est_revenue_month"], "中位价": s["median_price"],
            "中位评论数": s["median_reviews"], "新品跑出来的": s["newcomers"],
            "前3名份额": f"{s['top3_share']:.0%}", "广告位": s["sponsored_cards"],
            "数据": "演示" if r["source"] == "demo" else r["ts"][:16],
        })
    if comp:
        st.subheader("关键词对比")
        cdf = pd.DataFrame(comp).sort_values("机会分", ascending=False)
        st.dataframe(cdf, hide_index=True, width="stretch",
                     column_config={"前20估月销售额": st.column_config.NumberColumn(format="A$%.0f")})
        csv_download(cdf, "keyword-compare.csv")

    st.divider()
    labels = {f"{r['keyword']} · {r['ts'][:16]} · {'演示' if r['source'] == 'demo' else r['source']}": r for r in runs}
    sel = st.selectbox("查看某次读取的明细", list(labels))
    run = labels[sel]
    results = db.keyword_results(conn, run["id"])
    s = market_summary(results)
    if not s["n"]:
        st.warning("这次读取没有自然排名商品。")
        st.stop()

    m = st.columns(5)
    m[0].metric("机会分", f"{s['score']:.0f}/100")
    m[1].metric("前20估月销量", f"{s['est_units_month']:,} 件")
    m[2].metric("前20估月销售额", money(s["est_revenue_month"]))
    m[3].metric("中位价", money(s["median_price"]))
    m[4].metric("中位评论数", f"{s['median_reviews']:,.0f}")
    st.info(verdict(s["score"]))
    with st.expander("分数怎么算的"):
        sc = s["scores"]
        st.markdown(
            f"- 需求（30%）：{sc['demand']:.0f} — 前20名估算月销售额 {money(s['est_revenue_month'])}\n"
            f"- 竞争（25%）：{sc['competition']:.0f} — 中位评论数越少越容易进入\n"
            f"- 新品机会（15%）：{sc['newcomers']:.0f} — 评论 <200 但月销 ≥100 的有 {s['newcomers']} 个\n"
            f"- 价格（15%）：{sc['price']:.0f} — 中位价在 A$30–120 最好（够付 FBA 费用和广告）\n"
            f"- 集中度（15%）：{sc['concentration']:.0f} — 前3名占 {s['top3_share']:.0%} 的销售额\n\n"
            f"销量来自亚马逊显示的“X+ bought in past month”（取区间中间值）；没有这个标记的按每月 15 件算。"
            f"前20名中有 {s['with_badge']} 个带这个标记。这是**粗估**，用来比较关键词，不是精确销量。"
        )
    df = pd.DataFrame(s["rows"])[
        ["position", "asin", "title", "price", "rating", "reviews", "bought_past_month", "est_units", "est_revenue"]
    ].rename(columns={
        "position": "位置", "asin": "ASIN", "title": "标题", "price": "价格", "rating": "星级",
        "reviews": "评论数", "bought_past_month": "上月购买标记", "est_units": "估月销量", "est_revenue": "估月销售额",
    })
    df.insert(1, "追踪", False)
    edited = st.data_editor(
        df, hide_index=True, width="stretch", disabled=[c for c in df.columns if c != "追踪"],
        column_config={
            "价格": st.column_config.NumberColumn(format="A$%.2f"),
            "估月销售额": st.column_config.NumberColumn(format="A$%.0f"),
            "标题": st.column_config.TextColumn(width="large"),
        },
        key=f"ed{run['id']}",
    )
    c1, c2, c3 = st.columns([1, 1, 2])
    if c1.button("把勾选的加入追踪"):
        picked = edited[edited["追踪"]]["ASIN"].tolist()
        for a in picked:
            db.set_tracked(conn, a, True, run["keyword"])
        flash(f"已加入追踪 {len(picked)} 个商品，到“② 商品追踪”查看。" if picked else "没有勾选商品。")
    with c2:
        csv_download(df.drop(columns=["追踪"]), f"{run['keyword'].replace(' ', '-')}.csv")
    if c3.button("删除这次读取记录"):
        db.delete_keyword_run(conn, run["id"])
        flash("已删除。")

# ------------------------------------------------------------------ page 2
elif page == "② 商品追踪":
    st.header("② 商品追踪")
    st.caption("把竞品加进来，定期更新，看价格、BSR 排名、评论数怎么变化。评论增长速度≈销量的另一个参考。")

    with st.expander("添加商品", expanded=not db.tracked_products(conn)):
        txt = st.text_area("ASIN 或商品链接（每行一个）", placeholder="B07MH7JS5K\nhttps://www.amazon.com.au/dp/B0XXXXXXXX")
        grp = st.text_input("分组（比如商品名）", value="狗狗汽车座垫")
        c1, c2 = st.columns(2)
        if c1.button("添加并读取", type="primary"):
            asins = pipeline.parse_asins(txt)
            if not asins:
                st.warning("没识别出 ASIN（10 位，通常以 B0 开头）。")
            else:
                status = st.status("读取中…", expanded=True)
                ok, problems = 0, []
                sp = spapi_client()
                for a in asins:
                    db.upsert_product(conn, a, {}, demo=a.startswith("DEMO"))
                    db.set_tracked(conn, a, True, grp or None)
                    status.write(f"读取 {a}")
                    try:
                        pipeline.refresh_product(conn, a, fetcher=fetcher, demo_mode=demo_mode, spapi=sp)
                        ok += 1
                    except (BlockedError, LimitReached) as e:
                        problems.append(str(e))
                        break
                    except Exception as e:  # noqa: BLE001
                        problems.append(f"{a}：{e}")
                status.update(label=f"完成，成功 {ok}/{len(asins)}", state="complete")
                for p in problems:
                    st.warning(p)
                if not problems:
                    flash(f"已添加 {len(asins)} 个商品。")
        if c2.button("载入演示数据（6 个虚构商品 + 45 天历史）"):
            n = demo.seed(conn)
            flash(f"已载入 {n} 个演示商品。")

    rows = db.tracked_products(conn)
    if not rows:
        st.info("还没有追踪的商品。可以先在“① 关键词市场”勾选，或在上面粘贴 ASIN。")
        st.stop()

    if st.button("🔄 更新全部追踪商品"):
        status = st.status("更新中…", expanded=True)
        ok, problems = pipeline.refresh_tracked(conn, fetcher=fetcher, spapi=spapi_client(), progress=status.write)
        status.update(label=f"更新了 {ok} 个", state="complete")
        for p in problems:
            st.warning(p)
        if not problems:
            flash(f"已更新 {ok} 个商品。")

    table = []
    for r in rows:
        units, how = model.monthly_units(bsr=r["bsr"], category=r["bsr_category"], badge=r["bought_past_month"])
        rev_growth = (r["reviews"] - r["reviews_7d_ago"]) if r["reviews"] is not None and r["reviews_7d_ago"] is not None else None
        table.append({
            "分组": r["group_name"], "ASIN": r["asin"], "价格": r["price"], "估月销量": units,
            "估月销售额": round(units * r["price"], 0) if units and r["price"] else None,
            "BSR": r["bsr"], "7天前BSR": r["bsr_7d_ago"], "评论数": r["reviews"], "7天新增评论": rev_growth,
            "星级": r["rating"], "标题": (r["title"] or "")[:50], "品牌": r["brand"],
            "BSR类目": r["bsr_category"], "上月购买标记": r["bought_past_month"],
            "估算依据": {"badge": "购买标记", "bsr": "BSR", "badge+bsr": "标记+BSR"}.get(how, ""),
            "卖家": r["seller"], "FBA": "是" if r["fba"] else ("否" if r["fba"] == 0 else ""),
            "上架日期": r["date_first_available"], "更新时间": (r["ts"] or "")[:16],
            "演示": "是" if r["demo"] else "",
        })
    tdf = pd.DataFrame(table)
    st.dataframe(tdf, hide_index=True, width="stretch", column_config={
        "价格": st.column_config.NumberColumn(format="A$%.2f"),
        "估月销售额": st.column_config.NumberColumn(format="A$%.0f"),
    })
    csv_download(tdf, "tracked-products.csv")
    st.caption("估月销量：" + model.describe())

    st.divider()
    pick = st.selectbox("查看历史走势", [f"{r['asin']} · {(r['title'] or '')[:60]}" for r in rows])
    asin = pick.split(" · ")[0]
    hist = pd.DataFrame(db.history(conn, asin))
    if len(hist) < 2:
        st.info("至少要更新两次才有走势图。可以每天点一次“更新全部”，或按说明设置自动更新。")
    else:
        hist["ts"] = pd.to_datetime(hist["ts"])
        hist = hist.set_index("ts")
        c1, c2, c3 = st.columns(3)
        c1.caption("价格 A$")
        c1.line_chart(hist["price"])
        c2.caption("BSR 排名（越小越好）")
        c2.line_chart(hist["bsr"])
        c3.caption("评论数")
        c3.line_chart(hist["reviews"])
    p = db.product(conn, asin) or {}
    notes = st.text_area("备注（差评痛点、改进想法等）", value=p.get("notes") or "", key=f"n{asin}")
    c1, c2 = st.columns(2)
    if c1.button("保存备注"):
        db.set_notes(conn, asin, notes)
        flash("已保存。")
    if c2.button("停止追踪这个商品"):
        db.set_tracked(conn, asin, False)
        flash("已停止追踪（历史数据保留）。")
    st.markdown(f"[在亚马逊打开 ↗](https://www.amazon.com.au/dp/{asin})" if not asin.startswith("DEMO") else "")

# ------------------------------------------------------------------ page 3
elif page == "③ 利润计算":
    st.header("③ 利润计算（澳洲站 FBA）")
    st.caption("所有金额 A$/件。FBA 配送费请用 Seller Central 的“FBA 收入计算器”查准确值，这里只做测算。")
    rows = db.tracked_products(conn)
    prefill = 49.99
    if rows:
        opts = ["（手动输入）"] + [f"{r['asin']} · {money(r['price'])} · {(r['title'] or '')[:50]}" for r in rows]
        choice = st.selectbox("用竞品价格作为参考售价", opts)
        if choice != opts[0]:
            r = rows[opts.index(choice) - 1]
            prefill = float(r["price"] or prefill)
    c1, c2, c3 = st.columns(3)
    price = c1.number_input("售价（含 GST）", 1.0, 5000.0, prefill, step=1.0)
    landed = c1.number_input("到仓成本（货款+头程+关税，不含 GST）", 0.0, 5000.0, 12.0, step=0.5)
    fba = c2.number_input("FBA 配送费（不含 GST）", 0.0, 200.0, 7.50, step=0.1)
    referral = c2.number_input("销售佣金 %", 0.0, 50.0, 15.0, step=0.5)
    storage = c2.number_input("仓储费分摊/件", 0.0, 50.0, 0.30, step=0.05)
    ads = c3.number_input("广告费占销售额 %（TACoS）", 0.0, 100.0, 10.0, step=1.0)
    returns = c3.number_input("退货损失 %", 0.0, 50.0, 3.0, step=0.5)
    gst = c3.toggle("已注册 GST", value=True)
    try:
        res = profit(ProfitInput(price, landed, fba, referral, storage, ads, returns, gst))
    except ValueError as e:
        st.error(str(e))
        st.stop()
    m = st.columns(4)
    m[0].metric("每件净利润", money(float(res["net"])))
    m[1].metric("净利率", f"{res['margin_pct']}%")
    m[2].metric("ROI（按到仓成本）", f"{res['roi_pct']}%")
    m[3].metric("盈亏平衡广告占比", f"{res['breakeven_acos_pct']}%")
    st.table(pd.DataFrame([
        ["销售收入" + ("（不含 GST）" if gst else ""), res["revenue"]],
        ["代收 GST（交给 ATO）", res["gst_collected"]],
        ["销售佣金" + ("" if gst else "（含 GST）"), -res["referral"]],
        ["FBA 配送费" + ("" if gst else "（含 GST）"), -res["fba"]],
        ["仓储费" + ("" if gst else "（含 GST）"), -res["storage"]],
        ["广告费", -res["ads"]],
        ["退货损失", -res["returns"]],
        ["到仓成本", -res["landed"]],
        ["净利润", res["net"]],
    ], columns=["项目", "A$/件"]).astype({"A$/件": float}))
    st.caption("经验值：净利率 ≥ 20%、ROI ≥ 100% 才有余地应对降价和广告竞争。达人带货的佣金/样品费要另外加进广告费里。")

# ------------------------------------------------------------------ page 4
elif page == "④ 导入页面":
    st.header("④ 导入已保存的页面")
    st.markdown(
        "自动读取被亚马逊拦住时，或者你想 **零风险** 收集数据时用这个：\n\n"
        "1. 用平时的浏览器打开亚马逊澳洲站的**搜索结果页**或**商品详情页**\n"
        "2. 按 **Ctrl+S**（Mac：**Cmd+S**），格式选“网页，完整”或“网页，仅 HTML”\n"
        "3. 把保存的 `.html` 文件拖到下面（可以一次拖多个）"
    )
    kw = st.text_input("如果是搜索页，关键词是？（留空则从页面标题识别）")
    files = st.file_uploader("HTML 文件", type=["html", "htm"], accept_multiple_files=True)
    if files and st.button("导入", type="primary"):
        for f in files:
            raw = f.getvalue()
            html = raw.decode("utf-8", errors="replace")
            try:
                st.success(f"{f.name} → " + pipeline.import_html(conn, html, kw.strip() or None))
            except ValueError as e:
                st.error(f"{f.name}：{e}")
        st.caption("导入的商品页如需持续追踪，到“② 商品追踪”添加对应 ASIN。")

# ------------------------------------------------------------------ settings
else:
    st.header("⚙️ 设置与说明")
    st.markdown(f"""
| 项目 | 状态 |
|---|---|
| 读取方式（FETCH_MODE） | `{settings.fetch_mode}` |
| 每页间隔 | {settings.min_delay_s:.0f}–{settings.max_delay_s:.0f} 秒 |
| 每日上限 | {settings.daily_page_limit} 页（今天剩余 {fetcher.remaining_today()}） |
| SP-API（官方接口） | {'✅ 已配置' if settings.has_spapi else '未配置（开了卖家账号后再配）'} |
| 数据文件 | `{settings.db_path}` |
""")
    st.subheader("销量模型")
    st.write(model.describe())
    st.caption("原理：月销量 ≈ A × BSR^-0.85，A 按类目不同。每次读取详情页时，如果页面同时有 BSR 和“X+ bought in past month”，就会成为一个校准点。")
    st.subheader("演示数据")
    if st.button("清除所有演示数据"):
        db.clear_demo(conn)
        flash("已清除演示数据。")
    st.subheader("合规提醒")
    st.markdown(
        "- 亚马逊的使用条款不允许用机器人批量抓取页面。本工具只做**个人、低频**的读取（默认每页间隔 8–15 秒、每天最多 150 页），"
        "遇到机器人验证立即停止，**不会**尝试破解验证码。即便如此，你的网络 IP 仍可能被亚马逊临时限制（频繁弹出验证码），这时停一两天就好。\n"
        "- 最稳妥的方式：开了卖家账号后用官方 **SP-API**（读 BSR、价格），或者用“④ 导入页面”。\n"
        "- 不要把读取到的数据转售或公开发布。"
    )
