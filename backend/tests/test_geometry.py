import math

from backend.geometry import Point, orient2d, in_circle


def test_point_unpack_and_index():
    p = Point(3.0, 4.0)
    x, y = p
    assert (x, y) == (3.0, 4.0)
    assert p[0] == 3.0 and p[1] == 4.0


def test_orient2d_ccw():
    a, b, c = Point(0, 0), Point(1, 0), Point(0, 1)
    assert orient2d(a, b, c) == 1


def test_orient2d_cw():
    a, b, c = Point(0, 0), Point(0, 1), Point(1, 0)
    assert orient2d(a, b, c) == -1


def test_orient2d_collinear_horizontal():
    a, b, c = Point(0, 0), Point(1, 0), Point(2, 0)
    assert orient2d(a, b, c) == 0


def test_orient2d_collinear_diagonal():
    a, b, c = Point(0, 0), Point(2, 2), Point(5, 5)
    assert orient2d(a, b, c) == 0


def test_orient2d_coincident():
    a = Point(1.0, 1.0)
    assert orient2d(a, a, a) == 0
    assert orient2d(a, a, Point(2.0, 3.0)) == 0


def test_orient2d_cyclic_rotation_preserves_sign():
    a, b, c = Point(0, 0), Point(4, 1), Point(2, 5)
    s = orient2d(a, b, c)
    assert orient2d(b, c, a) == s
    assert orient2d(c, a, b) == s


def test_orient2d_swap_flips_sign():
    a, b, c = Point(0, 0), Point(4, 1), Point(2, 5)
    assert orient2d(a, b, c) == -orient2d(a, c, b)


REF_A = Point(0.0, 0.0)
REF_B = Point(1.0, 0.0)
REF_C = Point(0.0, 1.0)


def test_in_circle_inside():
    assert in_circle(REF_A, REF_B, REF_C, Point(0.5, 0.5)) == 1


def test_in_circle_on_circle():
    assert in_circle(REF_A, REF_B, REF_C, Point(1.0, 1.0)) == 0


def test_in_circle_outside():
    assert in_circle(REF_A, REF_B, REF_C, Point(2.0, 2.0)) == -1


def test_in_circle_just_inside_just_outside():
    eps = 1e-9
    inward = Point(1.0 - eps, 1.0 - eps)
    outward = Point(1.0 + eps, 1.0 + eps)
    assert in_circle(REF_A, REF_B, REF_C, inward) == 1
    assert in_circle(REF_A, REF_B, REF_C, outward) == -1


def test_in_circle_cyclic_rotation_preserves_sign():
    d = Point(0.5, 0.5)
    s = in_circle(REF_A, REF_B, REF_C, d)
    assert in_circle(REF_B, REF_C, REF_A, d) == s
    assert in_circle(REF_C, REF_A, REF_B, d) == s


def test_in_circle_unit_circle_samples():
    a = Point(1.0, 0.0)
    b = Point(0.0, 1.0)
    c = Point(-1.0, 0.0)
    assert orient2d(a, b, c) == 1
    assert in_circle(a, b, c, Point(0.0, 0.0)) == 1
    assert in_circle(a, b, c, Point(2.0, 0.0)) == -1
    assert in_circle(a, b, c, Point(0.0, -1.0)) == 0


def test_in_circle_cocircular_via_trig():
    pts = [Point(math.cos(t), math.sin(t))
           for t in (0.0, math.pi / 2, math.pi, 3 * math.pi / 2)]
    a, b, c, d = pts
    assert orient2d(a, b, c) == 1
    assert in_circle(a, b, c, d) == 0


def test_in_circle_cocircular_arbitrary_angles():
    angles = [0.3, 1.7, 2.9, 4.6]
    pts = [Point(math.cos(t), math.sin(t)) for t in angles]
    a, b, c, d = pts
    assert orient2d(a, b, c) == 1
    assert in_circle(a, b, c, d) == 0


def test_orient2d_collinear_via_trig():
    theta = 0.4
    cs, sn = math.cos(theta), math.sin(theta)
    a = Point(0.0, 0.0)
    b = Point(2.0 * cs, 2.0 * sn)
    c = Point(5.0 * cs, 5.0 * sn)
    assert orient2d(a, b, c) == 0


def test_predicates_scale_invariance():
    a = Point(0.0, 0.0)
    b = Point(1.0, 0.0)
    c = Point(0.0, 1.0)
    inside = Point(0.5, 0.5)
    outside = Point(2.0, 2.0)
    on = Point(1.0, 1.0)
    for K in (1e-9, 1e-3, 1.0, 1e3, 1e6, 1e9):
        sa = Point(a.x * K, a.y * K)
        sb = Point(b.x * K, b.y * K)
        sc = Point(c.x * K, c.y * K)
        s_in = Point(inside.x * K, inside.y * K)
        s_out = Point(outside.x * K, outside.y * K)
        s_on = Point(on.x * K, on.y * K)

        assert orient2d(sa, sb, sc) == 1, K
        assert in_circle(sa, sb, sc, s_in) == 1, K
        assert in_circle(sa, sb, sc, s_out) == -1, K
        assert in_circle(sa, sb, sc, s_on) == 0, K


def test_filter_does_not_swallow_real_differences():
    a = Point(0.0, 0.0)
    b = Point(1.0, 0.0)
    c = Point(0.0, 1.0)
    diag = math.sqrt(2.0) / 2.0
    delta = 1e-6 / diag
    inward = Point(1.0 - 0.5 * delta, 1.0 - 0.5 * delta)
    assert in_circle(a, b, c, inward) == 1
