/* half_clearance_time (include/half_clearance.h): the oxide step's rule that no clearance shrinks by more
 * than half, on the motion itself.  Lengths in um, times in s. */
#include <stdio.h>
#include "half_clearance.h"

static int bad;
static void check(const char *what, int ok) { printf("%s %s\n", ok ? "PASS" : "FAIL", what); bad += !ok; }

int main(void)
{
    int side;
    double d0, t, limit, linear;
    {   /* the crevice at the bird's beak of UCB CMOS161's width cut, 1440 s into the sacrificial oxidation:
         * its right wall stretches from 4 to 9 nm and turns */
        struct moving_point p = {0.255418, 0.133838, 1.65e-6, -5.36e-6}, tip = {0.255433, 0.135889, -8.93e-7, 5.09e-6},
                            wall = {0.256600, 0.131962, -2.31e-7, -5.12e-6};
        d0 = segment_distance(&p, &tip, &wall, 0.0, &side);
        linear = 548.36;                                /* the step the closing speed at the start allowed */
        t = half_clearance_time(&p, &tip, &wall, d0, linear);
        limit = segment_distance(&p, &tip, &wall, t, &side) / d0;
        printf("  crevice %.3f nm wide, step %.0f s, clearance left %.3f\n", 1e3 * d0, t, limit);
        check("a stretching wall: half of the crevice is left", t > 0 && t < 0.9 * linear && fabs(limit - 0.5) < 0.01);
    }
    {   /* the next vertices of a flat surface that grows, with noise in the last digits: no limit */
        struct moving_point p = {0.03, 1e-9, 1e-12, 1e-6}, a = {0, 0, -1e-12, 1e-6}, b = {0.01, -1e-9, 0, 1.0000001e-6};
        t = half_clearance_time(&p, &a, &b, 0.02, 1000.0);
        check("a flat surface does not limit the step", t == 1000.0);
    }
    {   /* a point that would go through the segment and be far away at the end */
        struct moving_point p = {0, 1, 0, -10}, a = {-1, 0, 0, 0}, b = {1, 0, 0, 0};
        t = half_clearance_time(&p, &a, &b, 1.0, 10.0);
        check("a point that crosses in one step stops at half", fabs(t - 0.05) < 1e-6);
    }
    {   /* two surfaces that move apart */
        struct moving_point p = {0, 1, 0, 1}, a = {-1, 0, 0, -1}, b = {1, 0, 0, -1};
        t = half_clearance_time(&p, &a, &b, 1.0, 10.0);
        check("surfaces that move apart do not limit the step", t == 10.0);
    }
    return bad != 0;
}
