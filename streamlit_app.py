"""MarketLens: Streamlit entry point. Run with `streamlit run streamlit_app.py`."""

import streamlit as st

from dashboard.theme import inject_css

st.set_page_config(page_title="MarketLens", page_icon="📈", layout="wide")
inject_css()

pages = [
    st.Page("dashboard/views/overview.py", title="Market overview", icon="🌐", default=True),
    st.Page("dashboard/views/deep_dive.py", title="Stock deep-dive", icon="🔎", url_path="deep-dive"),
    st.Page("dashboard/views/screener.py", title="Screener", icon="🧮", url_path="screener"),
    st.Page("dashboard/views/pipeline_status.py", title="Pipeline", icon="🛠️", url_path="pipeline"),
]
st.navigation(pages).run()
