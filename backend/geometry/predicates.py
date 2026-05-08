import sys

from .point import Point

_EPS = sys.float_info.epsilon / 2.0
_ORIENT2D_FILTER = (3.0 + 16.0 * _EPS) * _EPS
_INCIRCLE_FILTER = (10.0 + 96.0 * _EPS) * _EPS


def orient2d(a: Point, b: Point, c: Point) -> int:
    detleft = (b.x - a.x) * (c.y - a.y)
    detright = (b.y - a.y) * (c.x - a.x)
    det = detleft - detright

    permanent = abs(detleft) + abs(detright)
    bound = _ORIENT2D_FILTER * permanent

    if det > bound:
        return 1
    if det < -bound:
        return -1
    return 0


def circumcircle(a: Point, b: Point, c: Point) -> tuple[float, float, float]:
    ax, ay = a.x, a.y
    bx, by = b.x, b.y
    cx_, cy_ = c.x, c.y

    d = 2.0 * (ax * (by - cy_) + bx * (cy_ - ay) + cx_ * (ay - by))
    a2 = ax * ax + ay * ay
    b2 = bx * bx + by * by
    c2 = cx_ * cx_ + cy_ * cy_
    ux = (a2 * (by - cy_) + b2 * (cy_ - ay) + c2 * (ay - by)) / d
    uy = (a2 * (cx_ - bx) + b2 * (ax - cx_) + c2 * (bx - ax)) / d
    r = ((ux - ax) ** 2 + (uy - ay) ** 2) ** 0.5
    return (ux, uy, r)


def in_circle(a: Point, b: Point, c: Point, d: Point) -> int:
    adx, ady = a.x - d.x, a.y - d.y
    bdx, bdy = b.x - d.x, b.y - d.y
    cdx, cdy = c.x - d.x, c.y - d.y

    bdxcdy = bdx * cdy
    cdxbdy = cdx * bdy
    cdxady = cdx * ady
    adxcdy = adx * cdy
    adxbdy = adx * bdy
    bdxady = bdx * ady

    alift = adx * adx + ady * ady
    blift = bdx * bdx + bdy * bdy
    clift = cdx * cdx + cdy * cdy

    det = (
        alift * (bdxcdy - cdxbdy)
        + blift * (cdxady - adxcdy)
        + clift * (adxbdy - bdxady)
    )

    permanent = (
        (abs(bdxcdy) + abs(cdxbdy)) * alift
        + (abs(cdxady) + abs(adxcdy)) * blift
        + (abs(adxbdy) + abs(bdxady)) * clift
    )
    bound = _INCIRCLE_FILTER * permanent

    if det > bound:
        return 1
    if det < -bound:
        return -1
    return 0
