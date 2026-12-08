import pytest

from cabinet import (DOOR, DRAWER, ROD, SHELF, build_panels, cut_list, default_col_widths,
                     even_shelves, price)
from view3d import figure

W, H, D, T, B = 1000, 2000, 600, 18, 8


def build(n_cols=1, items=()):
    return build_panels(W, H, D, T, B, default_col_widths(W, T, n_cols), list(items))


def test_empty_cabinet_is_carcass_plus_back():
    panels = build()
    assert sorted(p.name for p in panels) == sorted(["דופן", "דופן", "תחתית", "תקרה", "גב"])
    top = next(p for p in panels if p.name == "תקרה")
    assert (top.w, top.d, top.h) == (W - 2 * T, D - B, T)


def test_dividers_per_column_count():
    assert sum(p.name == "מחיצה" for p in build(3)) == 2


def test_shelf_width_matches_column():
    widths = default_col_widths(W, T, 2)
    shelf = [p for p in build(2, [{"col": 2, "type": SHELF, "z": 500, "height": None}]) if p.kind == "shelf"]
    assert len(shelf) == 1 and shelf[0].w == widths[1] and shelf[0].x == T + widths[0] + T


def test_drawer_has_front_and_box():
    names = [p.name for p in build(items=[{"col": 1, "type": DRAWER, "z": 100, "height": 200}])]
    assert names.count("חזית מגירה") == 1 and names.count("צד מגירה") == 2
    assert "גב מגירה" in names and "תחתית מגירה" in names


def test_rod_not_in_cut_list():
    panels = build(items=[{"col": 1, "type": ROD, "z": 1700, "height": None}])
    assert any(p.kind == "rod" for p in panels)
    assert "מוט תלייה" not in set(cut_list(panels)["שם"])


def test_cut_list_groups_identical():
    df = cut_list(build())
    assert df.loc[df["שם"] == "דופן", "כמות"].item() == 2


def test_price():
    panels = build(items=[{"col": 1, "type": DOOR, "z": T, "height": H - 2 * T}])
    r = price(panels, price_m2_board=100, price_m2_back=10, drawer_rail=0, hinge_per_door=30)
    assert r["back_m2"] == pytest.approx(W * H / 1e6)
    assert r["hardware"] == 30
    assert r["total"] == pytest.approx(r["board_m2"] * 100 + r["back_m2"] * 10 + 30)


@pytest.mark.parametrize("item", [
    {"col": 1, "type": SHELF, "z": H, "height": None},
    {"col": 5, "type": SHELF, "z": 500, "height": None},
    {"col": 1, "type": DRAWER, "z": 100, "height": None},
])
def test_invalid_item_raises(item):
    with pytest.raises(ValueError):
        build(items=[item])


def test_bad_col_widths_raise():
    with pytest.raises(ValueError):
        build_panels(W, H, D, T, B, [400, 400], [])


def test_even_shelves_equal_gaps():
    zs = even_shelves(H, T, 3)
    edges = [T] + [e for z in zs for e in (z, z + T)] + [H - T]
    gaps = [edges[i + 1] - edges[i] for i in range(0, len(edges), 2)]
    assert gaps == pytest.approx([gaps[0]] * 4)


RED = "שינוי ממתין לאישור"


def test_figure_changed_panel_is_red_only():
    panels = build(1, [{"col": 1, "type": SHELF, "z": 500, "height": None}])
    shelf = next(p for p in panels if p.kind == "shelf")
    red = [t for t in figure(panels, changed={shelf}).data if t.name == RED]
    assert len(red) == 1 and len(red[0].x) == 8
    assert all(t.name != "מדפים" for t in figure(panels, changed={shelf}).data)
    assert all(t.name != RED for t in figure(panels).data)


def test_app_change_needs_approval():
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file("app.py", default_timeout=30).run()
    assert not at.exception and not [b for b in at.button if b.label == "אשר שינויים"]
    next(n for n in at.number_input if n.label == "רוחב").set_value(1200).run()
    assert [b for b in at.button if b.label == "אשר שינויים"]
    next(b for b in at.button if b.label == "אשר שינויים").click().run()
    assert not at.exception and not [b for b in at.button if b.label == "אשר שינויים"]


# ---- overlaps / rescale / app ----
from pathlib import Path

from cabinet import find_overlaps, rescale_items


def it(col, typ, z, h=None):
    return {"col": col, "type": typ, "z": z, "height": h}


def test_overlap_drawer_shelf():
    msgs = find_overlaps([it(1, DRAWER, 100, 200), it(1, SHELF, 250)], T)
    assert len(msgs) == 1


def test_overlap_message_has_col_and_rows():
    msg = find_overlaps([it(2, DRAWER, 100, 200), it(2, SHELF, 250)], T)[0]
    assert "עמודה 2" in msg and "שורה 1" in msg and "שורה 2" in msg


def test_door_in_front_of_shelf_ok():
    assert find_overlaps([it(1, DOOR, 18, 1000), it(1, SHELF, 500), it(1, ROD, 600)], T) == []


def test_door_and_drawer_flagged():
    assert len(find_overlaps([it(1, DOOR, 18, 1000), it(1, DRAWER, 100, 200)], T)) == 1


def test_touching_not_flagged():
    assert find_overlaps([it(1, DRAWER, 18, 200), it(1, DRAWER, 218, 200)], T) == []


def test_different_columns_not_flagged():
    assert find_overlaps([it(1, DRAWER, 100, 200), it(2, DRAWER, 100, 200)], T) == []


def test_even_spacing_preserved():
    old = [it(1, SHELF, round(z, 6)) for z in even_shelves(2000, T, 3)]
    new = rescale_items(old, 2000, 1200, T, T)
    assert [i["z"] for i in new] == pytest.approx(even_shelves(1200, T, 3), abs=0.1)


def test_rod_proportional():
    new = rescale_items([it(1, ROD, 1000)], 2000, 1000, 18, 18)
    assert new[0]["z"] == pytest.approx(1000 * (1000 - 18) / (2000 - 18), abs=0.1)


def test_floor_drawer_stays_on_floor():
    new = rescale_items([it(1, DRAWER, 18, 200)], 2000, 2000, 18, 25)
    assert new[0]["z"] == 25 and new[0]["height"] == 200


def test_full_height_door_stretches():
    new = rescale_items([it(1, DOOR, 18, 1964)], 2000, 1500, 18, 18)
    assert new[0]["z"] == 18 and new[0]["height"] == pytest.approx(1500 - 18 - 18)


def test_out_of_range_clamped():
    new = rescale_items([it(1, SHELF, 5000)], 2000, 2000, 18, 18)
    assert new[0]["z"] == 2000 - 18 - 18


def test_rescale_does_not_mutate():
    src = [{**it(1, ROD, 1000), "x": 1}]
    out = rescale_items(src, 2000, 1000, 18, 18)
    assert src[0]["z"] == 1000 and out[0]["x"] == 1 and out[0] is not src[0]


APP = str(Path(__file__).parent / "app.py")


def _at():
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest
    return AppTest.from_file(APP, default_timeout=30)


def test_app_loads_clean():
    at = _at().run()
    assert not at.exception and not at.error


def test_app_height_change_no_error():
    at = _at().run()
    at.number_input[1].set_value(1200).run()
    assert not at.exception and not at.error


def test_app_overlap_warning():
    import pandas as pd
    at = _at()
    at.session_state["items"] = pd.DataFrame(
        [[1, SHELF, 500, None], [1, SHELF, 510, None]],
        columns=["עמודה", "סוג", "גובה מהרצפה (מ\"מ)", "גובה רכיב (מ\"מ)"])
    at.run()
    assert not at.exception
    assert any("התנגשות" in w.value for w in at.warning)
