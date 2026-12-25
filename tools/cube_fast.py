"""CUBE surfaces from the bundled BathyCube, for the comparison in noaa_methods.py.

BathyCube handles one sounding at a time. Its log messages and NumPy calls on
single numbers take most of the time on long lines. The module is loaded a second
time without the messages and with plain floats. The arithmetic stays the same, and
tests/test_noaa_methods.py compares the result with the original.
"""

import ast
import inspect
import math
import types

import numpy as np

from sonar_integrity import _cube


def divide(a, b):
    """Divide like NumPy: no error for a zero divisor."""
    try:
        return a / b
    except ZeroDivisionError:
        if a == 0 or math.isnan(a):
            return math.nan
        return math.copysign(math.inf, a) * math.copysign(1, b)


class Numbers:
    """NumPy, with two functions replaced by their versions for single numbers."""

    isnan = staticmethod(math.isnan)

    def __getattr__(self, name):
        return getattr(np, name)

    @staticmethod
    def sqrt(value):
        return math.sqrt(value) if value >= 0 else math.nan


class Plain(ast.NodeTransformer):
    def visit_Expr(self, node):
        call = node.value
        if isinstance(call, ast.Call) and ast.unparse(call.func).endswith("logger.log"):
            return ast.copy_location(ast.Pass(), node)
        return self.generic_visit(node)

    def visit_BinOp(self, node):
        self.generic_visit(node)
        if not isinstance(node.op, ast.Div) or isinstance(node.right, ast.Constant):
            return node
        name = ast.Name("divide", ast.Load())
        return ast.copy_location(ast.Call(name, [node.left, node.right], []), node)


def load():
    tree = Plain().visit(ast.parse(inspect.getsource(_cube)))
    module = types.ModuleType("bathycube_plain")
    code = compile(ast.fix_missing_locations(tree), module.__name__, "exec")
    exec(code, module.__dict__)  # noqa: S102
    module.divide, module.np = divide, Numbers()
    module.CubeGrid._validate_insert_points = lambda self, *values: [
        np.asarray(v, float).tolist() for v in values
    ]
    return module


class Quiet:
    def log(self, *args, **kwargs):
        pass

    debug = info = warning = error = log


FAST = load()


def surface(x, y, z, size, spread, box, module=FAST):
    """Depth at every node. The uncertainties are assumed shares of the depth."""
    left, top, columns, rows = box
    parameters = module.CubeParameters()
    parameters.initialize(
        iho_order="order1a", grid_resolution_x=size, grid_resolution_y=size
    )
    grid = module.CubeGrid(
        left, top, columns, rows, size, size, parameters, use_queue=True
    )
    grid.logger = quiet = Quiet()
    for row in grid.grid:
        for node in row:
            node.logger = quiet
    with np.errstate(all="ignore"):
        grid.insert_points(z, (0.01 * z) ** 2, (spread * z) ** 2, x, y)
        grid.flush_node_queues()
        return np.asarray(grid.get_grid_values(("depth",), method="local")[0], float)


def at(depth, x, y, size, box):
    """Interpolate the node depths linearly. Empty nodes are left out."""
    across, down = (x - box[0]) / size - 0.5, (box[1] - y) / size - 0.5
    row, column = np.floor(down).astype(int), np.floor(across).astype(int)
    a, b = down - row, across - column
    total = weights = 0.0
    for i, j, weight in (
        (0, 0, (1 - a) * (1 - b)),
        (0, 1, (1 - a) * b),
        (1, 0, a * (1 - b)),
        (1, 1, a * b),
    ):
        r, c = row + i, column + j
        inside = (r >= 0) & (c >= 0) & (r < depth.shape[0]) & (c < depth.shape[1])
        value = np.full(len(x), np.nan)
        value[inside] = depth[r[inside], c[inside]]
        there = np.isfinite(value)
        total = total + np.where(there, value * weight, 0)
        weights = weights + np.where(there, weight, 0)
    with np.errstate(all="ignore"):
        return total / weights
