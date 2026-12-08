import pytest

from cabinet import (DOOR, DRAWER, ROD, SHELF, Panel, banding_counts, banding_edges, banding_total_m,
                     build_panels, cut_list, default_col_widths, even_shelves, nest, nest_panels, price,
                     sheet_usage)
from view3d import figure, sheets_figure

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


def _first(panels, kind):
    return next(p for p in panels if p.kind == kind)


def test_banding_edges_per_kind():
    panels = build(1, [{"col": 1, "type": DOOR, "z": T, "height": 500},
                       {"col": 1, "type": SHELF, "z": 700, "height": None},
                       {"col": 1, "type": DRAWER, "z": 900, "height": 200},
                       {"col": 1, "type": ROD, "z": 1700, "height": None}])
    door = _first(panels, "door")
    assert banding_edges(door) == [door.w, door.w, door.h, door.h]
    shelf = _first(panels, "shelf")
    assert banding_edges(shelf) == [shelf.w]
    assert banding_edges(_first(panels, "back")) == [] and banding_edges(_first(panels, "rod")) == []
    side = next(p for p in panels if p.name == "צד מגירה")
    assert banding_edges(side) == [side.d]
    assert banding_edges(next(p for p in panels if p.name == "תחתית מגירה")) == []
    assert banding_edges(next(p for p in panels if p.name == "דופן")) == [H]


def test_cut_list_banding_columns():
    df = cut_list(build(1, [{"col": 1, "type": DOOR, "z": T, "height": 500}]))
    assert list(df.columns) == ["שם", "אורך", "רוחב", "עובי", "קנט אורך", "קנט רוחב", "כמות"]
    door = df[df["שם"] == "דלת"].iloc[0]
    assert (door["קנט אורך"], door["קנט רוחב"]) == (2, 2)
    side = df[df["שם"] == "דופן"].iloc[0]
    assert (side["קנט אורך"], side["קנט רוחב"], side["כמות"]) == (1, 0, 2)


def test_banding_counts_square_counts_long_first():
    p = Panel("דלת", 0, 0, 0, 400, 18, 400, "door", "board")
    assert banding_counts(p) == (2, 2)


def test_banding_total_m_by_hand():
    # Empty cabinet: 2 sides (H each) + bottom + top (W-2T each), each edge +30mm
    expected = (2 * (H + 30) + 2 * (W - 2 * T + 30)) / 1000
    assert banding_total_m(build()) == pytest.approx(expected)


def test_nest_single_sheet_and_two_sheets():
    assert len(nest([("a", 500, 300), ("b", 400, 400)])) == 1
    assert len(nest([("a", 2000, 1000), ("b", 2000, 1000)])) == 2


def test_nest_no_overlap_and_inside_usable_area():
    parts = [(f"p{i}", 300 + (i * 137) % 1500, 100 + (i * 89) % 700) for i in range(40)]
    sheets = nest(parts, kerf=4, trim=10)
    assert sum(len(s) for s in sheets) == 40 and nest(parts) == sheets  # deterministic
    for s in sheets:
        for a in s:
            assert a.x >= 10 and a.y >= 10 and a.x + a.w <= 2440 - 10 and a.y + a.h <= 1220 - 10
        for i, a in enumerate(s):
            for b in s[i + 1:]:
                assert (a.x + a.w + 4 <= b.x or b.x + b.w + 4 <= a.x
                        or a.y + a.h + 4 <= b.y or b.y + b.h + 4 <= a.y)
    assert 0 < sheet_usage(sheets, 2440, 1220) <= 1


def test_nest_rotation_control():
    sheets = nest([("a", 1100, 1000), ("b", 1100, 1000)], allow_rotate=False)
    assert all(not pl.rotated for s in sheets for pl in s)
    assert len(sheets) == 1


def test_nest_oversize_raises():
    with pytest.raises(ValueError, match="גדול מהלוח"):
        nest([("ענק", 3000, 500)])
    with pytest.raises(ValueError):
        nest([("רחב", 1300, 1250)], allow_rotate=True)


def test_nest_panels_count_default_cabinet():
    panels = build(2)
    assert sum(len(s) for s in nest_panels(panels, "board")) == sum(p.material == "board" for p in panels)
    assert sum(len(s) for s in nest_panels(panels, "back")) == 1


def test_price_with_sheets_and_banding():
    panels = build()
    r = price(panels, 100, 10, 0, 0, banding_per_m=3.0, sheets={"board": 2, "back": 1},
              sheet_price_board=350, sheet_price_back=120)
    assert r["material"] == 2 * 350 + 120 and r["sheets"] == {"board": 2, "back": 1}
    assert r["banding"] == pytest.approx(r["banding_m"] * 3.0)
    assert r["total"] == pytest.approx(r["material"] + r["banding"])


def test_sheets_figure_builds():
    sheets = nest_panels(build(2), "board")
    fig = sheets_figure(sheets, 2440, 1220)
    assert len(fig.data) == len(sheets) + sum(len(s) for s in sheets)


def test_app_sheets_tab_and_m2_mode():
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file("app.py", default_timeout=30).run()
    assert not at.exception and "פריסת לוחות" in [t.label for t in at.tabs]
    at.radio[0].set_value('מ"ר').run()
    assert not at.exception
