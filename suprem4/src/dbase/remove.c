/*************************************************************************
 *									 *
 *     Copyright c 1984 The board of trustees of the Leland Stanford 	 *
 *                      Junior University. All rights reserved.		 *
 *     This subroutine may not be used outside of the SUPREM4 computer	 *
 *     program without the prior written consent of Stanford University. *
 *									 *
 *     Copyright c 1991 The board of regents of the University of 	 *
 *                      Florida.  All rights reserved.			 *
 *     This subroutine may not be used outside of the SUPREM4 computer	 *
 *     program without the prior written consent of the University of 	 *
 *     Florida.								 *
 *									 *
 *									 *
 *************************************************************************/
/*   remove.c                Version 5.1     */
/*   Last Modification : 7/3/91 08:21:13 */

#include <stdio.h>
#include "suprem_options.h"
#include <math.h>
#include "global.h"
#include "constant.h"
#include "dbaccess.h"
#include "material.h"
#include "impurity.h"
#include "mesh_patch.h"

/************************************************************************
 *									*
 *	rem_nd( n ) - This routine removes a node and eliminates	*
 * all the data associated with it. THIS IS NOT A SAFE ENTRY POINT!!!	*
 *									*
 * Original:	MEL	8/90						*
 *									*
 ************************************************************************/
rem_1nd( n )
int n;
{
    register int p, n1;

    if ( dead_nd(n) ) return;

    /*remove the node from the point list*/
    p = pt_nd(n);
    sub_nd_pt(n, p);

    /*discard the node*/
    fing_nd(n);

    /*remove the parent node if this is the last node...*/
    if ( num_nd(p) == 0 ) fing_pt(p);

    /*if only a gas node left, kill the node and point*/
    if ( num_nd(p) == 1 ) {
	n1 = nd_pt(p, 0);
	if ( mat_nd(n1) == GAS ) rem_1nd(n1);
    }
}
	




/************************************************************************
 *									*
 *	rem_ele( t ) - This routine removes an element and eliminates	*
 * all the data associated with it. This does not maintain region	*
 * information.								*
 *									*
 * Original:	MEL	8/90						*
 *									*
 ************************************************************************/
rem_ele( t, expos )
int t;
{
    register int i, n, j, k, n1;

    /*start off with the nodes*/
    for(i = 0; i < num_vert(t); i++) {
	n = vert_tri(t,i);
	sub_tri_nd(n, t);
	if (num_tri_nd(n) == 0) rem_1nd(n);
    }

    /*fix up the neighbor triangles*/
    for(i = 0; i < num_face(t); i++) {
	n = neigh_fc(t, i);

	/*if there is a neighbor to fix*/
	if ( n >= 0 ) {
	    j = twhich(n, t);

	    /*fix the boundary code of this location*/
	    if ( expos ) {
		set_face_exp( n, j );

		for(k = 0; k < num_nd_fc(n, j); k++) {
		    n1 = nd_face_ele(n,j,k);
		    set_surf( pt_nd(n1) );
		    /*add a gas node if one doesn't exist*/
		    if( node_mat(n1, GAS) == -1 ) (void)mk_nd( pt_nd(n1), GAS );
		}
	    }

	    /*fix the boundary code of this location*/
	    tri[n]->nb[j] = BC_OFFSET;
	    clr( tri[n], NEIGHB );
	    neigh_dirty = TRUE;
	}
    }

    /*finally, discard the triangle*/
    fing_tri(t);
    sub_tri_reg(reg_tri(t),t);
    if (num_tri_reg(reg_tri(t)) == 0) fing_reg(reg_tri(t));
    edge_dirty = TRUE;
}
	


/************************************************************************
 *									*
 *	rem_ele( t ) - This routine removes an element and eliminates	*
 * all the data associated with it. This does not maintain region	*
 * information.								*
 *									*
 * Original:	MEL	8/90						*
 *									*
 ************************************************************************/
rem_reg( r )
int r;
{
    register int i;

    /*eliminate all the triangles*/
    while(num_tri_reg(r) > 0) rem_ele( tri_reg(r, 0), TRUE );
    fing_reg(r);
}


#define mag(A) ((mode==ONED)?(sqrt(A[0]*A[0])):sqrt(A[0]*A[0]+A[1]*A[1]))

/************************************************************************
 *									*
 *	rem_edg( ie ) - This routine removes an edge and eliminates	*
 * all the data associated with it. This does not maintain region	*
 * information.								*
 *									*
 * Original:	MEL	8/90						*
 *									*
 ************************************************************************/
static unsigned long patch_committed, patch_pinned;
static int patch_enabled(void)
{
    const char *value=suprem_option("SUPREM4_MESH_PATCH_REMOVAL");
    return value && value[0]=='1' && value[1]=='\0';
}
static int patch_remove(int point)
{
    const char *reason;
    int status=mesh_patch_remove_point(point,&reason);
    if(status==MESH_PATCH_OK)patch_committed++;
    else if(status==MESH_PATCH_PINNED)patch_pinned++;
    else {
        fprintf(stderr,"[mesh-patch] point=%d rejected invalid preparation: %s\n",point,reason);
        panic(status==MESH_PATCH_NOMEM ? "Out of memory" : "Invalid mesh patch input");
    }
    return status;
}
void mesh_patch_removal_report(void)
{
    if(patch_enabled())
        fprintf(stderr,"[mesh-patch] committed=%lu pinned=%lu\n",patch_committed,patch_pinned);
}

/* (2026-12-02, audit M7) Collapsing p1 onto p2 moves every triangle that
 * has a vertex at p1 but none at p2. rem_edg_end() only deleted triangles
 * whose area became exactly zero; an inverted one was later re-ordered by
 * clock_tri() into an overlapping element. Exact orientation test on the
 * stored float coordinates, before anything is changed. */
extern int orient2d_float_sign(const float *, const float *, const float *);
static int collapse_inverts(int p1, int p2)
{
    int i, k, j, n, t, s0, s1, has2;
    float *v[3];
    if (mode != TWOD) return FALSE;
    for(i = 0; i < num_nd(p1); i++) {
	n = nd_pt(p1,i);
	for(k = 0; k < num_tri_nd(n); k++) {
	    t = tri_nd(n,k);
	    if (dead_tri(t)) continue;
	    for(has2 = FALSE, j = 0; j < 3; j++) {
		v[j] = cord_arr(pt_nd(vert_tri(t,j)));
		if (pt_nd(vert_tri(t,j)) == p2) has2 = TRUE;
	    }
	    if (has2) continue;
	    s0 = orient2d_float_sign(v[0], v[1], v[2]);
	    for(j = 0; j < 3; j++)
		if (pt_nd(vert_tri(t,j)) == p1) v[j] = cord_arr(p2);
	    s1 = orient2d_float_sign(v[0], v[1], v[2]);
	    if (s0 * s1 < 0) return TRUE;
	}
    }
    return FALSE;
}

rem_edg( ie )
int ie;
{
    int nr, i;
    int p1, p2, n1, n2;
    int newnd[20], l;
    double v1, v2;

    if(mode==TWOD && patch_enabled()) {
        int first,second,status;
        if(ie<0 || ie>=ned || dead_edg(ie))return;
        n1=nd_edg(ie,0);n2=nd_edg(ie,1);
        if(n1<0 || n1>=nn || n2<0 || n2>=nn || dead_nd(n1) || dead_nd(n2))return;
        p1=pt_nd(n1);p2=pt_nd(n2);
        if(dead_pt(p1) || dead_pt(p2))return;
        /* Constraints decide admissibility before velocity preference. Each
         * candidate is re-read from current incidence, not the stale edge star. */
        first=p1;second=p2;
        if(mag(pt[p2]->vel)<mag(pt[p1]->vel)){first=p2;second=p1;}
        status=patch_remove(first);
        if(status==MESH_PATCH_PINNED)patch_remove(second);
        return;
    }
    /*compute the magnitude of the point velocities*/
    v1 = mag( pt[(pt_edg(ie,0))]->vel );
    v2 = mag( pt[(pt_edg(ie,1))]->vel );

    /*pick the node moving slower*/
    if ( v1 > v2 ) nr = 1;
    else nr = 0;

    p1 = pt_edg(ie, nr);
    p2 = pt_edg(ie,(nr+1)%2);
    n1 = nd_edg(ie, nr);
    n2 = nd_edg(ie,(nr+1)%2);

    /*if either end is dead...*/
    if ( dead_pt(p1) || dead_pt(p2) ) return;
    if ( dead_nd(n1) || dead_nd(n2) ) return;

    /*figure out if joined node will be a triple*/
    for(l = i = 0; i < num_nd(p1); i++) {
	n1 = nd_pt(p1,i);
	if ( (n2 = node_mat( nd_pt(p2,0), mat_nd(n1))) == -1 ) {
	    newnd[l++] = n1;
	}
    }

    /*just remove the point, unless material goes away....*/
    if ( l + num_nd(p2) > 2 ) {
	for(i = 0; i < num_ele_edg(ie); i++)
	    if (dead_tri(ele_edg(ie,i))) return;
	/* (2026-12-02, audit M7) refuse a collapse that inverts an element */
	if (collapse_inverts(p1, p2)) return;

	for(i = 0; i < l; i++) {
	    add_nd_pt(p2, newnd[i]);
	    sub_nd_pt(newnd[i], p1);
	    pt_nd(newnd[i]) = p2;
	}

	rem_edg_end(ie, nr);
    }
    else {
        if (getenv("SUPREM4_REMOVAL_TRACE_POINT") &&
            atoi(getenv("SUPREM4_REMOVAL_TRACE_POINT")) == p1)
            fprintf(stderr, "[removal-trace] caller=rem_edg edge=%d removed_endpoint=%d survivor=%d velocity_removed=%a velocity_survivor=%a\n",
                    ie, p1, p2, v1, v2);
	rem_pt(p1);
    }
}




rem_edg_end(ie, nr)
int ie, nr;
{
    int i, j, k, t, doit;
    int p1, p2, n1, n2, dl[20], l=0;

    n1 = nd_edg(ie,nr);
    n2 = nd_edg(ie,(nr+1)%2);
    p1 = pt_edg(ie,nr);
    p2 = pt_edg(ie,(nr+1)%2);
    if ( is_surf(p1) ) set_surf(p2);
    if ( is_back(p1) ) set_back(p2);

    /*update all neighbor triangles to have the new node*/
    for( i = 0; i < num_tri_nd(n1); i++ ) {
	t = tri_nd(n1,i);
	doit = TRUE;
	for(k = 0; k < num_ele_edg(ie); k++) 
	    if (ele_edg(ie,k) == t) doit = FALSE;

	/*add these triangles to the other node*/
	if ( doit ) {
	    for(j = 0; j < num_vert(t); j++) {
		if ( vert_tri(t,j) == n1 ) {
		    vert_tri(t,j) = n2;
		    add_tri_nd(n2, t);
		}
	    }

	    if ( vol_ele(t) == 0.0 ) {
		dl[l++] = t;
	    }
	    else {
		clr(tri[t], GEOMDN);
		clr(tri[t], NEIGHB);
		clr(tri[t], CLKWS);
		geom_dirty = clkws_dirty = neigh_dirty = TRUE;
	    }
	}
	else {
	    dl[l++] = t;
	}
    }

    if (l > 2) panic("too many triangles depend on edge");
    for(i = 0; i < l; i++) rem_ele(dl[i], FALSE);
    if ( !dead_nd(n1) ) rem_1nd(n1);

    edge_dirty = TRUE;
}



rem_pt(ip)
int ip;
{
    int i;
    int loc[MAXMAT], maxn;

    if ( dead_pt(ip) ) return;
    if(mode==TWOD && patch_enabled()) {
        patch_remove(ip);
        return;
    }
    if ( num_nd(ip) > 2 )
	panic("can't remove triple point");
    else {
	/*find the nodes at this point*/
	for(i = 0; i < num_nd(ip); i++) loc[i] = nd_pt(ip,i);
	maxn = num_nd(ip);
        if (getenv("SUPREM4_REMOVAL_TRACE_POINT") &&
            atoi(getenv("SUPREM4_REMOVAL_TRACE_POINT")) == ip) {
            fprintf(stderr, "[rem-pt-trace] point=%d surface=%d back=%d maxn=%d\n",
                    ip, is_surf(ip), is_back(ip), maxn);
            for(i=0;i<maxn;i++)
                fprintf(stderr, "[rem-pt-trace] step=%d node=%d material=%d triangles=%d\n",
                        i, loc[i], mat_nd(loc[i]), num_tri_nd(loc[i]));
        }

	/*for each node at this point*/
	for(i = 0; i < maxn; i++)  {
	    if (num_tri_nd(loc[i]) == 0 )
		rem_1nd(loc[i]);
	    else
		kill_node(loc[i]);
	}

    }
}



