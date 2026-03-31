import pytest

from bootstrap_method.kias import kias_to_kcas, kias_to_kcas_delta_bracket


def test_kias_to_kcas_interpolates():
    pairs = [(40.0, 41.0), (50.0, 52.0), (60.0, 62.0)]
    assert kias_to_kcas(40.0, pairs) == 41.0
    assert kias_to_kcas(50.0, pairs) == 52.0
    assert kias_to_kcas(45.0, pairs) == pytest.approx(46.5)


def test_kias_to_kcas_out_of_range():
    with pytest.raises(ValueError):
        kias_to_kcas(30.0, [(40.0, 41.0)])


def test_kias_to_kcas_delta_bracket_next_knot():
    pairs = [(40.0, 42.0), (50.0, 51.0)]
    assert kias_to_kcas_delta_bracket(40.0, pairs) == 42.0
    assert kias_to_kcas_delta_bracket(39.0, pairs) == 41.0
    assert kias_to_kcas_delta_bracket(45.0, pairs) == 46.0
    assert kias_to_kcas_delta_bracket(50.0, pairs) == 51.0
    assert kias_to_kcas_delta_bracket(99.0, pairs) == 100.0
