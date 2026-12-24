/* When has the clearance between a moving point and a moving segment halved? (2026-12-24)
 *
 * The oxide step (geometry_core_collision_dt) lets no clearance shrink by more than half.  The closing speed
 * at the start of the step is not enough for that: an edge that stretches and turns closes faster later.  In
 * a 0.6 nm crevice at a bird's beak the walls met after 470 s of a step limited to 548 s, and no shorter step
 * could pass that time (tests/half_clearance_test.c has the numbers). */
#ifndef HALF_CLEARANCE_H
#define HALF_CLEARANCE_H
#include <math.h>

struct moving_point { double x, y, vx, vy; };

/* Distance of p from the segment (a, b) at time t; *side: which side of the segment p is on, 0 when it is
 * beyond an end (the next vertices of a flat surface are). */
static double segment_distance(const struct moving_point *p, const struct moving_point *a,
                               const struct moving_point *b, double t, int *side)
{
    double ax = a->x + t * a->vx, ay = a->y + t * a->vy;
    double ex = b->x + t * b->vx - ax, ey = b->y + t * b->vy - ay;
    double px = p->x + t * p->vx - ax, py = p->y + t * p->vy - ay;
    double l2 = ex * ex + ey * ey, u = l2 > 0 ? (px * ex + py * ey) / l2 : 0, c = ex * py - ey * px;
    *side = (u < 0 || u > 1) ? 0 : (c > 0) - (c < 0);
    if (u < 0) u = 0;
    if (u > 1) u = 1;
    return hypot(px - u * ex, py - u * ey);
}

/* The time, at most lim, at which the clearance d0 at t = 0 is down to half, or p has gone through. */
static double half_clearance_time(const struct moving_point *p, const struct moving_point *a,
                                  const struct moving_point *b, double d0, double lim)
{
    const int samples = 16;
    double t0 = 0, t1, d;
    int i, k, side, was;
    if ((hypot(p->vx, p->vy) + fmax(hypot(a->vx, a->vy), hypot(b->vx, b->vy))) * lim < 0.5 * d0)
        return lim;                                             /* too slow to get there */
    (void)segment_distance(p, a, b, 0.0, &was);
    for (i = 1; i <= samples; i++) {
        t1 = lim * i / samples;
        d = segment_distance(p, a, b, t1, &side);
        if (d >= 0.5 * d0 && side * was >= 0) { t0 = t1; was = side; continue; }
        for (k = 0; k < 40; k++) {
            double tm = 0.5 * (t0 + t1);
            d = segment_distance(p, a, b, tm, &side);
            if (d < 0.5 * d0 || side * was < 0) t1 = tm; else t0 = tm;
        }
        return t0 > 0 ? t0 : t1;
    }
    return lim;
}
#endif
