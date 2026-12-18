# /// script
# requires-python = ">=3.11"
# dependencies = ["sympy>=1.13,<2"]
# ///
"""Find 2D source positions from two signed TDoAs. Coordinates in metres by default, delays in µs."""

import argparse
from fractions import Fraction

import sympy as sp
from sympy.geometry import Line, Point, Ray


METRES_PER_INCH = sp.Rational("0.0254")


def number(text):
    """Keep decimal input exact during the intersection calculation."""
    return sp.Rational(Fraction(str(text)))


def measurement(values, speed):
    x1, y1, x2, y2, delay_us = map(number, values)
    a, b = Point(x1, y1), Point(x2, y2)
    if a == b:
        raise ValueError("Each microphone pair needs two distinct positions.")
    delta = speed * delay_us / 1_000_000  # distance to b minus distance to a
    axis = b - a
    length2 = axis.dot(axis)
    if delta**2 > length2:
        raise ValueError(f"Delay {delay_us} µs exceeds this pair's physical limit "
                         f"of {float(sp.sqrt(length2) / speed * 1_000_000):.9g} µs.")
    if delta == 0:
        midpoint = (a + b) / 2
        return Line(midpoint, midpoint + Point(-axis.y, axis.x))
    # Put the earlier mic second, so both signed hyperbolas use a negative delta.
    if delta > 0:
        a, b, delta = b, a, -delta
    if delta**2 == length2:
        return Ray(b, b + (b - a))
    return a, b, delta


def positions(first, second):
    """Return all finite solutions as points. None denotes infinitely many."""
    if isinstance(second, (Line, Ray)):
        if isinstance(first, (Line, Ray)):
            common = first.intersection(second)
            return common if all(isinstance(p, Point) for p in common) else None
        first, second = second, first

    t = sp.Symbol("t", real=True)
    if isinstance(first, (Line, Ray)):
        origin, step = first.p1, first.p2 - first.p1
        x, y, w = origin.x + t * step.x, origin.y + t * step.y, sp.Integer(1)
    else:
        a, b, d = first
        axis = b - a
        # Parameterize rays from a by their direction (u,v)/h on the unit circle.
        # The one omitted direction points away from b and cannot reach this branch.
        u = (1 if axis.x >= 0 else -1) * (1 - t**2)
        v, h = 2 * t, 1 + t**2
        k = axis.dot(axis) - d**2
        w = 2 * (axis.x * u + axis.y * v + d * h)
        x, y = a.x * w + k * u, a.y * w + k * v  # source = (x/w, y/w)

    a, b, d = second
    axis = b - a
    dx, dy = x - a.x * w, y - a.y * w
    # Squaring the second range difference gives a polynomial of degree at most 4.
    # On the measured branch, side/w = 2*d*distance(source, a) is negative.
    side = (axis.dot(axis) - d**2) * w - 2 * (axis.x * dx + axis.y * dy)
    poly = sp.Poly(side**2 - 4 * d**2 * (dx**2 + dy**2), t)
    if poly.is_zero:  # Same nondegenerate conic, possibly opposite branches.
        return None if first == second else []

    # Remove poles before isolating real roots, including repeated (tangent) roots.
    poly = poly.sqf_part()
    finite = poly.exquo(poly.gcd(sp.Poly(w, t)))
    result = []
    for root in finite.real_roots(radicals=False):
        if isinstance(first, Ray) and root < 0:
            continue
        scale = w.subs(t, root)
        if scale > 0 and side.subs(t, root) < 0:
            result.append(Point(x.subs(t, root) / scale, y.subs(t, root) / scale, evaluate=False))
    return result


def prompt_pair(i, j, unit_name="metres"):
    values = []
    for mic in (i, j):
        xy = input(f"M{mic} x y ({unit_name}): ").replace(",", " ").split()
        if len(xy) != 2:
            raise ValueError("Enter two coordinates, for example 1.5 2.")
        values.extend(xy)
    return [*values, input(f"TDoA t{j} - t{i} (microseconds): ").strip()]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name, i, j in [("--pair12", 1, 2), ("--pair34", 3, 4)]:
        parser.add_argument(name, nargs=5, metavar=(f"X{i}", f"Y{i}", f"X{j}", f"Y{j}", "US"),
                            help=f"mic coordinates followed by t{j} minus t{i} in microseconds")
    parser.add_argument("--imperial", action="store_true",
                        help="use inches for microphone and source coordinates (default metres)")
    parser.add_argument("--speed", default="343", help="speed of sound in m/s in either mode (default 343)")
    args = parser.parse_args()
    if bool(args.pair12) != bool(args.pair34):
        parser.error("Supply both pairs or omit both for interactive entry.")
    unit_name, unit_symbol = ("inches", "in") if args.imperial else ("metres", "m")
    try:
        speed = number(args.speed)
        if speed <= 0:
            raise ValueError("Sound speed must be positive.")
        if args.imperial:
            speed /= METRES_PER_INCH
        first = measurement(args.pair12 or prompt_pair(1, 2, unit_name), speed)
        second = measurement(args.pair34 or prompt_pair(3, 4, unit_name), speed)
        solutions = positions(first, second)
    except (ValueError, ZeroDivisionError, EOFError) as exc:
        parser.exit(2, f"Input error: {exc}\n")
    if solutions is None:
        print("Infinitely many source positions satisfy both measurements.")
    elif not solutions:
        print("No source position satisfies both signed delays in 2D.")
    else:
        print("Unique source position:" if len(solutions) == 1 else f"{len(solutions)} possible source positions:")
        for point in solutions:
            print(f"  (x, y) = ({point.x.evalf(12)}, {point.y.evalf(12)}) {unit_symbol}")


if __name__ == "__main__":
    main()
