"""Optional single-password access gate for controlled hosted deployments.

Set PROJECT_CONTROL_REQUIRE_AUTH=true and PROJECT_CONTROL_ACCESS_PASSWORD in
the hosting provider's secret environment. Local development remains unchanged
when the gate is disabled. This is a lightweight shared-password gate, not
per-user identity, role-based authorization, or an audit-grade identity system.
"""
from __future__ import annotations

import hmac
import os

import streamlit as st


def require_access() -> bool:
    """Stop page execution until the configured shared access password is supplied."""
    enabled = os.getenv("PROJECT_CONTROL_REQUIRE_AUTH", "false").strip().lower()
    if enabled not in {"1", "true", "yes", "on"}:
        return True

    expected = os.getenv("PROJECT_CONTROL_ACCESS_PASSWORD", "")
    if not expected:
        st.error(
            "Aplikasi dikunci: PROJECT_CONTROL_ACCESS_PASSWORD belum dikonfigurasi "
            "pada environment hosting."
        )
        st.stop()
        return False

    if st.session_state.get("pc_access_authenticated") is True:
        with st.sidebar:
            st.caption("Authenticated session")
            if st.button("Log out", key="pc_access_logout"):
                st.session_state.pop("pc_access_authenticated", None)
                st.rerun()
        return True

    st.title("AI Project Control — Secure Access")
    st.caption("Masukkan password akses yang diberikan oleh administrator workspace.")
    with st.form("pc_access_login"):
        supplied = st.text_input("Access password", type="password")
        submitted = st.form_submit_button("Sign in")
    if submitted:
        if hmac.compare_digest(supplied.encode("utf-8"), expected.encode("utf-8")):
            st.session_state["pc_access_authenticated"] = True
            st.rerun()
        else:
            st.error("Password tidak sesuai.")
    st.stop()
    return False
