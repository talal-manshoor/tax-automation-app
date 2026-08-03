"""
Bank Statement PDF to Excel Converter

Streamlit app that converts bank statement PDFs into structured Excel
workbooks with Account Info, Transactions, and Summary sheets.

Supported banks: Bank Alfalah, Meezan Bank, UBL, Faisal Bank
"""

import time
from pathlib import Path

import streamlit as st

from parsers.bank_alfalah import parse_statement as parse_alfalah
from parsers.meezan_bank import parse_statement as parse_meezan
from parsers.ubl_bank import parse_statement as parse_ubl
from parsers.faisal_bank import parse_statement as parse_faisal
from parsers.askari_bank import parse_statement as parse_askari
from parsers.mcb_bank import parse_statement as parse_mcb
from excel_writer import create_excel


SUPPORTED_BANKS = {
    "Bank Alfalah": {
        "parser": parse_alfalah,
        "description": "Supports 'Statement Of Account' PDFs from Bank Alfalah (any page count).",
    },
    "Meezan Bank": {
        "parser": parse_meezan,
        "description": "Supports 'Account Statement' PDFs from Meezan Bank.",
    },
    "UBL (United Bank)": {
        "parser": parse_ubl,
        "description": "Supports 'Account Statement' PDFs from United Bank Limited.",
    },
    "Faisal Bank": {
        "parser": parse_faisal,
        "description": "Supports 'Account Statement' PDFs from Faysal Bank Limited.",
    },
    "Askari Bank": {
    "parser": parse_askari,
    "description": "Supports 'iNet Account Statement' PDFs from Askari Bank.",
    },
    "MCB Bank": {
    "parser": parse_mcb,
    "description": "Supports 'Account Statement' PDFs from MCB Bank.",
    },
}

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

# -- Sidebar --
with st.sidebar:
    st.header("Settings")
    selected_bank = st.selectbox(
        "Select Bank",
        options=list(SUPPORTED_BANKS.keys()),
        index=0,
    )
    bank_info = SUPPORTED_BANKS[selected_bank]
    st.info(bank_info["description"])

    st.divider()
    st.caption("Supported banks")
    for bank_name in SUPPORTED_BANKS:
        marker = " (selected)" if bank_name == selected_bank else ""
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
    f"Convert {len(uploaded_files)} file(s) with {selected_bank} parser",
    type="primary",
    use_container_width=True,
)

if not convert_clicked and "results" not in st.session_state:
    st.info("Click the button above to start conversion.")
    st.stop()

# -- Processing --
if convert_clicked:
    parser_fn = bank_info["parser"]
    results = []

    progress_bar = st.progress(0, text="Starting conversion...")
    status_text = st.empty()

    for i, pdf_file in enumerate(uploaded_files):
        file_label = pdf_file.name
        progress = (i) / len(uploaded_files)
        progress_bar.progress(progress, text=f"Parsing: {file_label}")
        status_text.text(f"Processing file {i + 1} of {len(uploaded_files)}: {file_label}")

        try:
            # Reset file position
            pdf_file.seek(0)
            metadata, transactions = parser_fn(pdf_file)
            excel_bytes = create_excel(metadata, transactions)

            stem = Path(pdf_file.name).stem
            output_name = f"{stem}.xlsx"

            results.append({
                "filename": pdf_file.name,
                "output_name": output_name,
                "excel_bytes": excel_bytes,
                "metadata": metadata,
                "transactions": transactions,
                "error": None,
            })
        except Exception as e:
            results.append({
                "filename": pdf_file.name,
                "output_name": None,
                "excel_bytes": None,
                "metadata": None,
                "transactions": None,
                "error": str(e),
            })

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

    for result in results:
        if result["error"]:
            with st.expander(f"FAILED: {result['filename']}", expanded=True):
                st.error(f"Error: {result['error']}")
            continue

        meta = result["metadata"]
        txns = result["transactions"]
        total_debit = sum(t.debit or 0 for t in txns)
        total_credit = sum(t.credit or 0 for t in txns)

        with st.expander(f"{result['filename']}", expanded=True):
            c1, c2, c3, c4, c5 = st.columns(5)
            with c1:
                st.markdown("**Account**")
                st.caption(meta.account_title or "N/A")
            with c2:
                st.markdown("**Transactions**")
                st.caption(f"{len(txns):,}")
            with c3:
                st.markdown("**Total Debit**")
                st.caption(f"PKR {total_debit:,.2f}")
            with c4:
                st.markdown("**Total Credit**")
                st.caption(f"PKR {total_credit:,.2f}")
            with c5:
                st.markdown("**Period**")
                st.caption(f"{meta.from_date} to {meta.to_date}")

            st.download_button(
                label=f"Download {result['output_name']}",
                data=result["excel_bytes"],
                file_name=result["output_name"],
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                type="primary",
                use_container_width=True,
            )

            if txns:
                st.markdown("**Preview (first 10 transactions):**")
                preview_data = []
                for t in txns[:10]:
                    preview_data.append({
                        "Date": t.date,
                        "Description": (t.description[:60] + "...") if len(t.description or "") > 60 else t.description,
                        "Debit": t.debit,
                        "Credit": t.credit,
                        "Balance": t.balance,
                    })
                st.dataframe(preview_data, use_container_width=True, hide_index=True)
