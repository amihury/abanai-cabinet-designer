"""Streamlit cabinet designer. Run: streamlit run app.py"""
import pandas as pd
import streamlit as st

from cabinet import (DRAWER, ITEM_TYPES, KERF, ROD, SHEET_H, SHEET_W, SHELF, TRIM, build_panels, cut_list,
                     default_col_widths, even_shelves, find_overlaps, nest_panels, price, rescale_items,
                     sheet_usage)
from cabinet import baseline_panels, changed_panels
from view3d import figure, sheets_figure

st.set_page_config(page_title="תכנון ארון", layout="wide")
st.markdown("<style>.stApp, [data-testid='stSidebar'] {direction: rtl; text-align: right;}</style>",
            unsafe_allow_html=True)
st.title("🪚 תכנון ארון")

COL, TYPE, Z, HEIGHT = "עמודה", "סוג", "גובה מהרצפה (מ\"מ)", "גובה רכיב (מ\"מ)"

with st.sidebar:
    st.header("מידות (מ\"מ)")
    W = st.number_input("רוחב", 300, 5000, 1000, 10)
    H = st.number_input("גובה", 300, 3000, 2000, 10)
    D = st.number_input("עומק", 200, 1000, 600, 10)
    t = st.number_input("עובי לוח", 6, 40, 18)
    back_t = st.number_input("עובי גב", 3, 20, 8)
    n_cols = st.number_input("מספר עמודות", 1, 8, 2)
    st.header("מחירים (₪)")
    p_board = st.number_input("לוח למ\"ר", 0.0, value=120.0)
    p_back = st.number_input("גב למ\"ר", 0.0, value=40.0)
    p_rail = st.number_input("זוג מסילות למגירה", 0.0, value=60.0)
    p_hinge = st.number_input("צירים לדלת", 0.0, value=30.0)
    st.header("לוחות וקנטים")
    sheet_l = st.number_input("אורך לוח (מ\"מ)", 500, 6000, SHEET_W, 10)
    sheet_w = st.number_input("רוחב לוח (מ\"מ)", 300, 3000, SHEET_H, 10)
    kerf = st.number_input("רוחב להב (מ\"מ)", 0, 20, KERF)
    trim = st.number_input("שוליים לגיזום (מ\"מ)", 0, 50, TRIM)
    allow_rotate = st.toggle("מותר לסובב חלקים (בלי כיוון סיבים)", True)
    p_band = st.number_input("קנט למטר (₪)", 0.0, value=3.0)
    p_sheet = st.number_input("מחיר לוח שלם (₪)", 0.0, value=350.0)
    p_sheet_back = st.number_input("מחיר לוח גב שלם (₪)", 0.0, value=120.0)
    by_sheets = st.radio("חישוב חומר לפי", ["לוחות שלמים", "מ\"ר"]) == "לוחות שלמים"

if "items" not in st.session_state:
    st.session_state["items"] = pd.DataFrame(
        [[1, ROD, 1700, None], *[[2, SHELF, z, None] for z in even_shelves(H, t, 3)],
         [2, DRAWER, t, 200], [2, DRAWER, t + 200, 200]],
        columns=[COL, TYPE, Z, HEIGHT])

left, right = st.columns([2, 3])
with left:
    st.subheader("רוחב עמודות (מ\"מ)")
    cols_df = st.data_editor(
        pd.DataFrame({"רוחב": [round(w, 1) for w in default_col_widths(W, t, n_cols)]},
                     index=range(1, n_cols + 1)),
        key=f"cols_{W}_{t}_{n_cols}", use_container_width=True)
    inner = W - 2 * t - (n_cols - 1) * t
    st.caption(f"סכום נדרש: {inner:.0f} מ\"מ")

    st.subheader("רכיבים")
    items_df = st.data_editor(
        st.session_state["items"], key="items_editor", num_rows="dynamic", use_container_width=True,
        column_config={
            COL: st.column_config.NumberColumn(min_value=1, max_value=n_cols, step=1, required=True),
            TYPE: st.column_config.SelectboxColumn(options=ITEM_TYPES, required=True),
            Z: st.column_config.NumberColumn(min_value=0, required=True),
            HEIGHT: st.column_config.NumberColumn(min_value=0, help="למגירה ודלת בלבד"),
        })

    q1, q2, q3 = st.columns(3)
    q_col = q1.number_input("לעמודה", 1, n_cols, 1)
    q_n = q2.number_input("מספר מדפים", 1, 20, 4)
    if q3.button("הוסף מדפים במרווח שווה"):
        new = pd.DataFrame([[q_col, SHELF, round(z, 1), None] for z in even_shelves(H, t, q_n)],
                           columns=items_df.columns)
        st.session_state["items"] = pd.concat([items_df, new], ignore_index=True)
        del st.session_state["items_editor"]  # drop stale editor deltas so the new rows show
        st.rerun()

def df_to_items(df):
    return [{"col": int(r[COL]), "type": r[TYPE], "z": float(r[Z]),
             "height": float(r[HEIGHT]) if pd.notna(r[HEIGHT]) else 0.0}
            for _, r in df.dropna(subset=[COL, TYPE, Z]).iterrows()]


old_dims = st.session_state.setdefault("dims", (H, t))
if old_dims != (H, t):
    valid = items_df.dropna(subset=[COL, TYPE, Z])
    scaled = rescale_items(df_to_items(valid), old_dims[0], H, old_dims[1], t)
    new_df = items_df.copy()
    for idx, it in zip(valid.index, scaled):
        new_df.loc[idx, [Z, HEIGHT]] = [it["z"], it["height"] if it["height"] else None]
    st.session_state["items"] = new_df
    st.session_state["dims"] = (H, t)
    if "approved" in st.session_state:  # keep the baseline in step, so auto-moved items are not "moved by the user"
        ap = st.session_state["approved"]
        st.session_state["approved"] = {**ap, "items": rescale_items(ap["items"], old_dims[0], H, old_dims[1], t)}
    del st.session_state["items_editor"]
    st.rerun()

items = df_to_items(items_df)

try:
    panels = build_panels(W, H, D, t, back_t, cols_df["רוחב"].tolist(), items)
except ValueError as e:
    right.error(str(e))
    st.stop()

if "approved" not in st.session_state:
    st.session_state["approved"] = {"panels": list(panels), "items": list(items)}
ap = st.session_state["approved"]
baseline = baseline_panels(W, H, D, t, back_t, cols_df["רוחב"].tolist(), ap["items"])
changed = changed_panels(panels, ap["panels"], baseline)

with right:
    for msg in find_overlaps(items, t):
        st.warning(msg)
    tab3d, tabcut, tabsheets = st.tabs(["תלת־ממד", "רשימת חיתוך ומחיר", "פריסת לוחות"])
    with tab3d:
        show_doors = st.toggle("הצג דלתות וחזיתות", True)
        if changed:
            st.warning(f"{len(changed)} חלקים השתנו וממתינים לאישור (מסומנים באדום)")
            if st.button("אשר שינויים"):
                st.session_state["approved"] = {"panels": list(panels), "items": list(items)}
                st.rerun()
        st.plotly_chart(figure(panels, show_doors, changed), use_container_width=True)
    with tabcut:
        cl = cut_list(panels)
        st.dataframe(cl, use_container_width=True, hide_index=True)
        st.download_button("הורד CSV", cl.to_csv(index=False).encode("utf-8-sig"),
                           "cut_list.csv", "text/csv")
        nk = dict(sheet_w=sheet_l, sheet_h=sheet_w, kerf=kerf, trim=trim, allow_rotate=allow_rotate)
        try:
            board_sheets, back_sheets = nest_panels(panels, "board", **nk), nest_panels(panels, "back", **nk)
        except ValueError as e:
            st.error(str(e))
            board_sheets = back_sheets = None
        use_sheets = by_sheets and board_sheets is not None
        pr = price(panels, p_board, p_back, p_rail, p_hinge, banding_per_m=p_band,
                   sheets={"board": len(board_sheets), "back": len(back_sheets)} if use_sheets else None,
                   sheet_price_board=p_sheet, sheet_price_back=p_sheet_back)
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("חומר", f"₪{pr['material']:,.0f}", f"{pr['board_m2']:.2f} מ\"ר לוח, {pr['back_m2']:.2f} מ\"ר גב",
                  delta_color="off")
        m2.metric("קנטים", f"₪{pr['banding']:,.0f}", f"{pr['banding_m']:.1f} מטר", delta_color="off")
        m3.metric("פרזול", f"₪{pr['hardware']:,.0f}")
        m4.metric("סה\"כ", f"₪{pr['total']:,.0f}")
        if board_sheets is not None:
            st.write(f"לוחות: {len(board_sheets)} לוחות {t} מ\"מ "
                     f"(ניצול {sheet_usage(board_sheets, sheet_l, sheet_w):.0%}), {len(back_sheets)} לוחות גב")
        st.caption(f"הנחות: לוח {sheet_l}×{sheet_w}, להב {kerf} מ\"מ, שוליים {trim} מ\"מ. "
                   "קנט בחזית גוף ומדפים, 4 צדדים בדלתות וחזיתות, עליון בתיבות מגירה.")
    with tabsheets:
        if board_sheets is None:
            st.info("לא ניתן לחשב פריסה")
        else:
            st.subheader(f"לוחות {t} מ\"מ")
            st.plotly_chart(sheets_figure(board_sheets, sheet_l, sheet_w), use_container_width=True)
            st.subheader("לוחות גב")
            st.plotly_chart(sheets_figure(back_sheets, sheet_l, sheet_w), use_container_width=True)
