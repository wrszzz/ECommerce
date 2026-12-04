"""跨境电商工具箱 - one Streamlit app with two tools (run: streamlit run app.py).

- 选品雷达 Amazon AU: keyword market research, product tracking, sales estimates, profit calculator
- KOL Finder 达人助手: find Instagram influencers, score them, draft outreach
"""

import streamlit as st

st.set_page_config(page_title="跨境电商工具箱", page_icon="🧰", layout="wide")

pages = [
    st.Page("apps/radar_app.py", title="选品雷达 Amazon AU", icon="📡", url_path="radar", default=True),
    st.Page("apps/kol_app.py", title="KOL Finder 达人助手", icon="🔎", url_path="kol"),
]
st.navigation({"工具": pages}).run()
