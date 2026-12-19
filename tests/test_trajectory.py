import numpy as np
import pytest

from sonar_integrity.trajectory import compose


def test_turn_then_forward():
    np.testing.assert_allclose(
        compose([[1, 0, np.pi / 2], [2, 0, 0]]), [1, 2, np.pi / 2]
    )


def test_composition_independent_of_chunking():
    edges = np.random.default_rng(9).normal(size=(27, 3))
    for cut in range(1, len(edges)):
        np.testing.assert_allclose(
            compose([compose(edges[:cut]), compose(edges[cut:])]),
            compose(edges),
            atol=1e-12,
        )


@pytest.mark.parametrize("edges", [[], [[1, 2]], [[np.nan, 1, 0]]])
def test_bad_edges(edges):
    with pytest.raises(ValueError):
        compose(edges)
