"""Cafe Forecast DSS — dashboard Streamlit.

Jalankan:  streamlit run app.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import streamlit as st

from lib import auth, ui

st.set_page_config(page_title="Cafe Forecast DSS", layout="wide", initial_sidebar_state="collapsed")


ui.theme_selector()
ui.inject_css()
if not auth.login_gate():
    st.stop()
auth.user_bar()

pages = [
    st.Page("views/overview.py", title="Overview", default=True),
    st.Page("views/pattern.py", title="Pola dan Kalender", url_path="pola"),
    st.Page("views/weather.py", title="Dampak Cuaca", url_path="cuaca"),
    st.Page("views/forecast.py", title="Forecast Menu", url_path="forecast"),
    st.Page("views/evaluation.py", title="Evaluasi Model", url_path="evaluasi"),
]
if auth.is_admin():          # halaman khusus admin: unggah data baru, prediksi, kelola berkas
    pages += [
        st.Page("views/predict.py", title="Prediksi dan Unggah", url_path="prediksi"),
        st.Page("views/manage.py", title="Kelola Data", url_path="kelola"),
    ]
try:
    nav = st.navigation(pages, position="top")      # menu di bagian atas (Streamlit 1.46+)
except TypeError:
    nav = st.navigation(pages)
nav.run()
ui.footer()
