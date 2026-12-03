"""Demo UI entry point. Run: .venv/bin/streamlit run solution/app.py

Inventory (the product database) is the landing page; Registration is the sorting station that fills it.
"""

import streamlit as st

st.set_page_config(page_title="Sorting station", layout="wide")
st.navigation([
    st.Page("inventory_page.py", title="Inventory", icon=":material/inventory_2:", default=True),
    st.Page("registration.py", title="Registration", icon=":material/add_box:"),
]).run()
