from datetime import datetime

from schnellvpn.core import newyear


def test_season_covers_dec25_through_jan31_only():
    assert newyear.is_new_year_season(datetime(2026, 12, 25, 12))
    assert newyear.is_new_year_season(datetime(2026, 12, 31, 23, 59))
    assert newyear.is_new_year_season(datetime(2027, 1, 1, 0, 0))
    assert newyear.is_new_year_season(datetime(2027, 1, 7, 23, 59))
    assert newyear.is_new_year_season(datetime(2027, 1, 31, 23, 59))
    assert not newyear.is_new_year_season(datetime(2026, 12, 24, 12))
    assert not newyear.is_new_year_season(datetime(2027, 2, 1, 0, 0))
    assert not newyear.is_new_year_season(datetime(2026, 6, 15, 12))


def test_season_key_joins_december_and_january():
    assert newyear.season_key(datetime(2026, 12, 30)) == "ny-2026"
    assert newyear.season_key(datetime(2027, 1, 3)) == "ny-2026"
    assert newyear.season_key(datetime(2027, 12, 31)) == "ny-2027"


def test_greeting_shown_once_per_season():
    dec = datetime(2026, 12, 31, 10)
    jan = datetime(2027, 1, 2, 10)
    next_dec = datetime(2027, 12, 28, 10)
    summer = datetime(2027, 7, 1, 10)

    assert newyear.should_show_greeting(dec, None)
    assert not newyear.should_show_greeting(jan, "ny-2026")
    assert newyear.should_show_greeting(next_dec, "ny-2026")
    assert not newyear.should_show_greeting(summer, None)
