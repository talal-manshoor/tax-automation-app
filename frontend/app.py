import base64
import os
import time
from pathlib import Path

import requests
import streamlit as st

BACKEND_URL = os.environ.get("BACKEND_URL", "http://127.0.0.1:8000")

st.set_page_config(page_title="Bank Statement Converter", page_icon="bank", layout="wide")

st.markdown("""
<style>
    .main-header { font-size: 2.2rem; font-weight: 700; color: #2F5496; margin-bottom: 0.5rem; }
    .sub-header { font-size: 1.1rem; color: #666; margin-bottom: 2rem; }
    .stat-number { font-size: 1.8rem; font-weight: 700; color: #2F5496; }
    div[data-testid="stFileUploader"] { border: 2px dashed #2F5496; border-radius: 10px; padding: 1rem; }
</style>
""", unsafe_allow_html=True)

st.markdown('<div class="main-header">Bank Statement PDF to Excel</div>', unsafe_allow_html=True)
st.markdown(
    '<div class="sub-header">Upload bank statement PDFs, select your bank, '
    'and convert to clean Excel files with metadata, transactions, and analytics.</div>',
    unsafe_allow_html=True,
)


@st.cache_data(ttl=60)
def fetch_banks():
    resp = requests.get(f"{BACKEND_URL}/banks", timeout=10)
    resp.raise_for_status()
    return resp.json()


try:
    banks = fetch_banks()
except requests.RequestException as e:
    st.error(f"Can't reach the backend at {BACKEND_URL}. Is it running?\n\n{e}")
    st.stop()

bank_by_display_name = {b["display_name"]: b for b in banks}

# -- Sidebar --
with st.sidebar:
    st.header("Settings")
    selected_bank_name = st.selectbox(
        "Select Bank",
        options=list(bank_by_display_name.keys()),
        index=0,
    )
    selected_bank = bank_by_display_name[selected_bank_name]
    st.info(selected_bank["description"])

    st.divider()
    st.caption("Supported banks")
    for bank_name in bank_by_display_name:
        marker = " (selected)" if bank_name == selected_bank_name else ""
        st.text(f"  {bank_name}{marker}")

# -- File upload --
uploaded_files = st.file_uploader(
    "Upload PDF Statement(s)",
    type=["pdf"],
    accept_multiple_files=True,
    help="You can upload multiple PDF files at once.",
)

if not uploaded_files:
    st.markdown("---")
    st.markdown("#### How it works")
    col1, col2, col3 = st.columns(3)
    with col1:
        st.markdown("**1. Upload**")
        st.markdown("Drop one or more bank statement PDFs above.")
    with col2:
        st.markdown("**2. Convert**")
        st.markdown("Select your bank and hit the Convert button.")
    with col3:
        st.markdown("**3. Download**")
        st.markdown("Get Excel files with 3 sheets: Info, Transactions, Summary.")
    st.stop()

# -- Show uploaded files --
st.markdown("---")
st.markdown(f"#### {len(uploaded_files)} file(s) uploaded")
for f in uploaded_files:
    st.text(f"  {f.name} ({f.size / 1024:.1f} KB)")

st.markdown("")

# -- Convert button --
convert_clicked = st.button(
    f"Convert {len(uploaded_files)} file(s) with {selected_bank_name} parser",
    type="primary",
    use_container_width=True,
)

if not convert_clicked and "results" not in st.session_state:
    st.info("Click the button above to start conversion.")
    st.stop()

# -- Processing: each file is sent to the backend's /convert endpoint --
if convert_clicked:
    results = []

    progress_bar = st.progress(0, text="Starting conversion...")
    status_text = st.empty()

    for i, pdf_file in enumerate(uploaded_files):
        progress_bar.progress(i / len(uploaded_files), text=f"Parsing: {pdf_file.name}")
        status_text.text(f"Processing file {i + 1} of {len(uploaded_files)}: {pdf_file.name}")

        try:
            pdf_file.seek(0)
            response = requests.post(
                f"{BACKEND_URL}/convert",
                params={"bank": selected_bank["key"]},
                files={"file": (pdf_file.name, pdf_file.read(), "application/pdf")},
                timeout=120,
            )
            if response.status_code != 200:
                detail = response.json().get("detail", response.text)
                raise RuntimeError(detail)

            data = response.json()
            results.append({**data, "error": None})
        except Exception as e:
            results.append({"filename": pdf_file.name, "error": str(e)})

    progress_bar.progress(1.0, text="Conversion complete!")
    time.sleep(0.5)
    progress_bar.empty()
    status_text.empty()

    st.session_state["results"] = results

# -- Results --
if "results" in st.session_state:
    results = st.session_state["results"]

    success_count = sum(1 for r in results if r["error"] is None)
    fail_count = len(results) - success_count

    st.markdown("### Results")
    col_s1, col_s2, col_s3 = st.columns(3)
    with col_s1:
        st.metric("Files Processed", len(results))
    with col_s2:
        st.metric("Successful", success_count)
    with col_s3:
        st.metric("Failed", fail_count)

    st.markdown("---")

    for idx, result in enumerate(results):
        if result["error"]:
            with st.expander(f"FAILED: {result['filename']}", expanded=True):
                st.error(f"Error: {result['error']}")
            continue

        with st.expander(f"{result['filename']}", expanded=True):
            c1, c2, c3, c4, c5 = st.columns(5)
            with c1:
                st.markdown("**Account**")
                st.caption(result["account_title"] or "N/A")
            with c2:
                st.markdown("**Transactions**")
                st.caption(f"{result['transaction_count']:,}")
            with c3:
                st.markdown("**Total Debit**")
                st.caption(f"PKR {result['total_debit']:,.2f}")
            with c4:
                st.markdown("**Total Credit**")
                st.caption(f"PKR {result['total_credit']:,.2f}")
            with c5:
                st.markdown("**Period**")
                st.caption(f"{result['from_date']} to {result['to_date']}")

            st.download_button(
                label=f"Download {result['output_name']}",
                data=base64.b64decode(result["excel_base64"]),
                file_name=result["output_name"],
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                type="primary",
                use_container_width=True,
                key=f"download_{idx}",
            )

            if result["preview"]:
                st.markdown("**Preview (first 10 transactions):**")
                preview_data = []
                for t in result["preview"]:
                    desc = t["description"] or ""
                    preview_data.append({
                        "Date": t["date"],
                        "Description": (desc[:60] + "...") if len(desc) > 60 else desc,
                        "Debit": t["debit"],
                        "Credit": t["credit"],
                        "Balance": t["balance"],
                    })
                st.dataframe(preview_data, use_container_width=True, hide_index=True)