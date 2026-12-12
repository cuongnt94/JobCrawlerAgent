"""Dashboard. Run: streamlit run dashboard.py"""
import pandas as pd
import streamlit as st

from jobs import ROOT, STATUSES, connect

st.set_page_config(page_title="Job crawler", layout="wide")
db = connect()

st.subheader("Daily run health")
run = db.execute(
    "SELECT *, (julianday('now') - julianday(finished_at)) * 24 AS hours_ago FROM runs ORDER BY id DESC LIMIT 1"
).fetchone()
if run is None:
    st.warning("No run yet.")
else:
    a, b, c, d = st.columns(4)
    a.metric("Last run (UTC)", run["started_at"])
    b.metric("Jobs found", run["found"])
    c.metric("New matches", run["new"])
    d.metric("CVs written", run["cvs"])
    if run["finished_at"] is None:
        st.warning("The last run did not finish.")
    elif run["hours_ago"] > 26:
        st.error(f"The last run finished {run['hours_ago']:.0f} hours ago. Check cron.")
    if run["errors"]:
        with st.expander(f"Errors in the last run ({len(run['errors'].splitlines())} lines)"):
            st.code(run["errors"])

st.subheader("Jobs")
jobs = pd.read_sql(
    "SELECT url, found_at, company, title, location, site, status, notes, cv_path FROM jobs ORDER BY found_at DESC", db)
st.caption(" · ".join(f"{status}: {count}" for status, count in jobs["status"].value_counts().items()))
shown = st.multiselect("Status", STATUSES, default=[s for s in STATUSES if s not in ("skipped", "filtered")])
view = jobs[jobs["status"].isin(shown)].reset_index(drop=True)
edited = st.data_editor(
    view.drop(columns="cv_path"),
    column_config={
        "url": st.column_config.LinkColumn("link", display_text="open"),
        "status": st.column_config.SelectboxColumn(options=STATUSES, required=True),
    },
    disabled=["url", "found_at", "company", "title", "location", "site"],
    hide_index=True,
    use_container_width=True,
)
changed = edited[(edited["status"] != view["status"]) | (edited["notes"] != view["notes"])]
if st.button(f"Save {len(changed)} change(s)", disabled=changed.empty):
    db.executemany("UPDATE jobs SET status = ?, notes = ? WHERE url = ?",
                   changed[["status", "notes", "url"]].values.tolist())
    db.commit()
    st.rerun()

st.subheader("Tailored CV")
with_cv = view[view["cv_path"].notna()]
if with_cv.empty:
    st.caption("No tailored CV for the jobs shown.")
else:
    i = st.selectbox("Job", with_cv.index, format_func=lambda i: f"{view['company'][i]} | {view['title'][i]}")
    path = ROOT / view["cv_path"][i]
    st.download_button("Download PDF", path.read_bytes(), file_name=path.name, mime="application/pdf")
    st.markdown(path.with_suffix(".md").read_text())
