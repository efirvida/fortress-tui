"""Long texts cut into pages."""

from fortress_tui.reading import pages, same_place, torn


def test_a_short_text_is_one_page_and_an_empty_one_is_none():
    assert pages("  one\n\ntwo", 10, 3) == ["  one\n\ntwo"]
    assert pages("", 10, 3) == []
    assert pages("\n\n", 10, 3) == []


def test_pages_end_with_a_paragraph_if_one_ends_far_enough_down():
    assert pages("a\nb\nc\n\nd\ne", 10, 4) == ["a\nb\nc", "d\ne"]
    assert pages("a\nb\nc\nd\n\ne", 10, 4) == ["a\nb\nc\nd", "e"]
    assert pages("a\n\nb\nc\nd\ne", 10, 4) == ["a\n\nb\nc", "d\ne"]


def test_long_lines_are_wrapped_and_a_page_may_have_one_line():
    assert pages("  one two three", 9, 5) == ["  one two\nthree"]
    assert pages("one\n\ntwo", 9, 1) == ["one", "two"]


def test_the_place_is_kept_when_the_pages_change():
    old = pages("a b\nc d\ne f\ng h", 10, 2)
    new = pages("a b\nc d\ne f\ng h", 10, 1)
    assert [same_place(old, n, new) for n in (0, 1)] == [0, 2]
    assert [same_place(new, n, old) for n in range(4)] == [0, 0, 1, 1]
    assert same_place([], 0, old) == 0


def test_a_torn_edge_is_always_the_same():
    edge = torn(200, "█", "▌▙", 3)
    assert edge == torn(200, "█", "▌▙", 3) != torn(200, "█", "▌▙", 4)
    assert set(edge) == set("█▌▙")
    assert 90 < edge.count("█") < 150
