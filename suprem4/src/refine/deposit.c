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
/*   deposit.c                Version 5.1     */
/*   Last Modification : 7/3/91 15:40:39 */

#include <math.h>
#include "suprem_options.h"
#include <stdio.h>
#include <stdlib.h>
#include <assert.h>
#include <string.h>
#include <float.h>
#include "global.h"
#include "constant.h"
#include "geom.h"
#include "conservative_transfer.h"	/* material.h and impurity.h too */
#include "regrid.h"
#include "refine.h"
#include "poly.h"
#include "process_surface.h"
#include "matrix.h"
extern int geometry_core_on(void);   /* oxide/geometry_core.c */

/* Boundary subdivisions alone do not constrain interior elements.  A size
 * queue drives conforming longest-edge bisection of the new film, with an
 * h*sqrt(2) diagonal bound.  Lazy keys discard entries invalidated by a split;
 * no O(N^2) repeated whole-mesh scan is needed for fine films. */
struct deposition_edge { int edge; double length2; };
struct deposition_heap {
    struct deposition_edge *entry;
    size_t count,capacity;
};

static int deposition_region_edge(int e,int region)
{
    int k,t;
    if(dead_edg(e))return FALSE;
    for(k=0;k<num_tri_edg(e);k++) {
        t=tri_edg(e,k);
        if(!dead_tri(t) && leaf(tri[t]) && reg_tri(t)==region)return TRUE;
    }
    return FALSE;
}

static void deposition_push(struct deposition_heap *q,int e,int region,double limit)
{
    size_t i,parent;
    struct deposition_edge value,*grown;
    if(!deposition_region_edge(e,region))return;
    value.edge=e;value.length2=len_edg(e)*len_edg(e);
    if(value.length2<=limit)return;
    if(q->count==q->capacity) {
        size_t capacity=q->capacity ? 2*q->capacity:256;
        grown=realloc(q->entry,capacity*sizeof(*grown));
        if(!grown)panic("cannot allocate deposition size queue");
        q->entry=grown;q->capacity=capacity;
    }
    i=q->count++;
    while(i) {
        parent=(i-1)/2;
        if(q->entry[parent].length2>=value.length2)break;
        q->entry[i]=q->entry[parent];i=parent;
    }
    q->entry[i]=value;
}

static struct deposition_edge deposition_pop(struct deposition_heap *q)
{
    struct deposition_edge result=q->entry[0],last=q->entry[--q->count];
    size_t i=0,child;
    while(2*i+1<q->count) {
        child=2*i+1;
        if(child+1<q->count && q->entry[child+1].length2>q->entry[child].length2)child++;
        if(last.length2>=q->entry[child].length2)break;
        q->entry[i]=q->entry[child];i=child;
    }
    if(q->count)q->entry[i]=last;
    return result;
}

static int deposition_incircle(int e)
{
    int t=tri_edg(e,0),u=tri_edg(e,1);
    float *a=cord_arr(pt_nd(vert_tri(t,ewhich(t,e))));
    float *b=cord_arr(pt_edg(e,0)),*c=cord_arr(pt_edg(e,1));
    float *d=cord_arr(pt_nd(vert_tri(u,ewhich(u,e))));
    long double ax=(long double)a[0]-d[0],ay=(long double)a[1]-d[1];
    long double bx=(long double)b[0]-d[0],by=(long double)b[1]-d[1];
    long double cx=(long double)c[0]-d[0],cy=(long double)c[1]-d[1];
    long double al=ax*ax+ay*ay,bl=bx*bx+by*by,cl=cx*cx+cy*cy;
    long double determinant=al*(bx*cy-by*cx)+bl*(cx*ay-cy*ax)+cl*(ax*by-ay*bx);
    long double permanent=al*(fabsl(bx*cy)+fabsl(by*cx))+
                          bl*(fabsl(cx*ay)+fabsl(cy*ax))+
                          cl*(fabsl(ax*by)+fabsl(ay*bx));
    /* A filtered strict decision: leave numerically cocircular edges to
     * the global geometry builder, rather than oscillating a local queue. */
    return orient2d_float_sign(a,b,c)*determinant>64*LDBL_EPSILON*permanent;
}

/* Legalize as points are inserted.  Deferring all flips until the end
 * needlessly refines the long fans produced by a sparse offset boundary.
 * Only the new film is rezoned; every flip uses the existing conservative
 * field transfer and strict convexity check. */
static void deposition_legalize(int point,int region,
                               struct deposition_heap *sizes,double limit)
{
    int *work=NULL,e,t,u,i,j,node,count=0,capacity=0;
    int k,l,m,n,other,side,opposite;
    /* sp_edge updates edge ownership immediately, but deliberately defers
     * triangle neighbor rebuilding. Reconnect this complete point star on
     * all material sides before using the diagonal-swap API. */
    for(i=0;i<num_nd(point);i++)for(j=0;j<num_tri_nd(nd_pt(point,i));j++) {
        t=tri_nd(nd_pt(point,i),j);
        if(dead_tri(t) || !leaf(tri[t]))continue;
        for(k=0;k<3;k++)tri[t]->nb[k]=BC_OFFSET;
    }
    for(i=0;i<num_nd(point);i++)for(j=0;j<num_tri_nd(nd_pt(point,i));j++) {
        t=tri_nd(nd_pt(point,i),j);
        if(dead_tri(t) || !leaf(tri[t]))continue;
        for(k=0;k<3;k++) {
            int p=pt_nd(vert_tri(t,k));
            for(l=0;l<num_nd(p);l++) {
                n=nd_pt(p,l);
                for(m=0;m<num_tri_nd(n);m++) {
                    other=tri_nd(n,m);
                    if(other==t || dead_tri(other) || !leaf(tri[other]))continue;
                    if(tnabor(t,other,&side,&opposite)) {
                        tri[t]->nb[side]=other;tri[other]->nb[opposite]=t;
                    }
                }
            }
        }
    }
#define DEPOSITION_CHECK_EDGE(E) do { \
    if(count==capacity) { \
        int *grown;capacity=capacity?2*capacity:64; \
        grown=realloc(work,capacity*sizeof(*work)); \
        if(!grown)panic("cannot allocate deposition legalization queue"); \
        work=grown; \
    } \
    work[count++]=(E); \
} while(0)
    for(i=0;i<num_nd(point);i++) {
        node=nd_pt(point,i);
        for(j=0;j<num_tri_nd(node);j++) {
            t=tri_nd(node,j);
            if(dead_tri(t) || !leaf(tri[t]) || reg_tri(t)!=region)continue;
            DEPOSITION_CHECK_EDGE(edg_ele(t,nwhich(t,node)));
        }
    }
    while(count) {
        e=work[--count];
        if(dead_edg(e) || num_tri_edg(e)!=2)continue;
        t=tri_edg(e,0);u=tri_edg(e,1);
        if(reg_tri(t)!=region || reg_tri(u)!=region)continue;
        if(!deposition_incircle(e) || ck_flip(e)!=1)continue;
        if(!tri_flip(e,t,u))continue;
        edg[e]->len=l_edge(e);
        for(i=0;i<3;i++) {
            int f=edg_ele(t,i),g=edg_ele(u,i);
            deposition_push(sizes,f,region,limit);
            deposition_push(sizes,g,region,limit);
            if(f!=e)DEPOSITION_CHECK_EDGE(f);
            if(g!=e)DEPOSITION_CHECK_EDGE(g);
        }
    }
    free(work);
#undef DEPOSITION_CHECK_EDGE
}

static int deposition_spacing(int region,double h)
{
    int i,j,k,t,e,point,a,b,splits=0;
    double limit=2*h*h;
    float c[MAXDIM],v[3][MAXDIM];
    struct deposition_heap queue={0};
    struct deposition_edge next;
    if(mode!=TWOD)return 0;
    for(;;) {
      for(e=0;e<ned;e++)deposition_push(&queue,e,region,limit);
      if(!queue.count)break;
      while(queue.count) {
        next=deposition_pop(&queue);e=next.edge;
        if(!deposition_region_edge(e,region) ||
           next.length2!=len_edg(e)*len_edg(e))continue;
        for(j=0;j<MAXDIM;j++)c[j]=0;
        for(j=0;j<2;j++)c[j]=0.5*((double)cordinate(pt_edg(e,0),j)+
                                               cordinate(pt_edg(e,1),j));
        /* Reject an unrepresentable split instead of silently violating h.
         * Check both children on both material sides before any mutation. */
        for(i=0;i<num_tri_edg(e);i++) {
            t=tri_edg(e,i);
            if(dead_tri(t) || !leaf(tri[t]))continue;
            for(a=0;a<3;a++)if(vert_tri(t,a)==nd_edg(e,0))break;
            for(b=0;b<3;b++)if(vert_tri(t,b)==nd_edg(e,1))break;
            if(a==3 || b==3)panic("deposition spacing: inconsistent edge");
            for(k=0;k<3;k++)memcpy(v[k],cord_arr(pt_nd(vert_tri(t,k))),sizeof(v[k]));
            memcpy(v[a],c,sizeof(c));
            if(orient2d_float_sign(v[0],v[1],v[2])<=0)goto unresolved;
            memcpy(v[a],cord_arr(pt_nd(vert_tri(t,a))),sizeof(c));
            memcpy(v[b],c,sizeof(c));
            if(orient2d_float_sign(v[0],v[1],v[2])<=0)goto unresolved;
        }
        /* Preserve endpoints and prolong all fields on each material side. */
        if(sp_edge_keep(e,c,&point,FALSE,nd_edg(e,0))<0)goto unresolved;
        splits++;
        for(i=0;i<num_nd(point);i++) {
            int node=nd_pt(point,i);
            for(j=0;j<num_edge_nd(node);j++)
                deposition_push(&queue,edge_nd(node,j),region,limit);
        }
        deposition_legalize(point,region,&queue,limit);
      }
      /* Geometry rebuilding legalizes diagonals.  A legal flip can create
       * a longer edge, so size and Delaunay constraints must be satisfied
       * together, not checked on an intermediate triangulation. */
      bd_connect("deposition interior spacing");UpdateSymbolic++;
    }
    free(queue.entry);
    return 0;
unresolved:
    free(queue.entry);
    fprintf(stderr,"ERROR: requested deposition spacing cannot be represented without invalid elements\n");
    return -1;
}

/* Snapshot of pre-deposit nodes so T-junction splits (polygon_deposit) and Delaunay flips
 * (create_db -> bd_connect -> flip) on old triangles conserve every existing material's
 * solver-measure dose before deposit_share_dose() shares the seam with the new film. */
struct dep_old_node {
    float x, y;
    int mat;
    double vol;
    double c[MAXIMP];
};

static int dep_old_cmp(const void *a, const void *b)
{
    const struct dep_old_node *p = (const struct dep_old_node *)a;
    const struct dep_old_node *q = (const struct dep_old_node *)b;
    if (p->x != q->x) return (p->x < q->x) ? -1 : 1;
    if (p->y != q->y) return (p->y < q->y) ? -1 : 1;
    return (p->mat < q->mat) ? -1 : (p->mat > q->mat);
}

static struct dep_old_node *deposit_snapshot_old(int *out_n)
{
    int t, k, n, j, count = 0;
    double *vol;
    struct dep_old_node *snap;
    *out_n = 0;
    if (nn <= 0 || ne <= 0 || n_imp <= 0) return NULL;
    vol = salloc(double, nn + 1);
    for (n = 0; n < nn; n++) vol[n] = 0.0;
    for (t = 0; t < ne; t++) {
        if (tri[t] == NULL) continue;
        for (k = 0; k < nvrt; k++) vol[tri[t]->nd[k]] += tri[t]->earea[k];
    }
    snap = salloc(struct dep_old_node, nn + 1);
    for (n = 0; n < nn; n++) {
        if (!(vol[n] > 0.0)) continue;
        snap[count].x = cordinate(pt_nd(n), 0);
        snap[count].y = cordinate(pt_nd(n), 1);
        snap[count].mat = mat_nd(n);
        snap[count].vol = vol[n];
        for (j = 0; j < MAXIMP; j++) snap[count].c[j] = 0.0;
        for (j = 0; j < n_imp; j++) snap[count].c[soltoimp[j]] = nd[n]->sol[j];
        count++;
    }
    free(vol);
    qsort(snap, (size_t)count, sizeof(*snap), dep_old_cmp);
    *out_n = count;
    return snap;
}

static void deposit_restore_old_dose(int region, const struct dep_old_node *snap, int nsnap)
{
    int t, k, n, j, i, m;
    double *vold;
    char *changed;
    if (!snap || nsnap <= 0) return;
    vold = salloc(double, nn + 1);
    changed = salloc(char, nn + 1);
    for (n = 0; n < nn; n++) { vold[n] = 0.0; changed[n] = 0; }
    for (t = 0; t < ne; t++) {
        if (tri[t] == NULL || tri[t]->regnum == region) continue;
        for (k = 0; k < nvrt; k++) vold[tri[t]->nd[k]] += tri[t]->earea[k];
    }
    for (n = 0; n < nn; n++) {
        struct dep_old_node key;
        const struct dep_old_node *found;
        if (!(vold[n] > 0.0)) continue;
        key.x = cordinate(pt_nd(n), 0);
        key.y = cordinate(pt_nd(n), 1);
        key.mat = mat_nd(n);
        found = (const struct dep_old_node *)bsearch(&key, snap, (size_t)nsnap, sizeof(*snap), dep_old_cmp);
        if (!found || fabs(vold[n] - found->vol) > 1e-12 * fmax(vold[n], found->vol))
            changed[n] = 1;
    }
    for (j = 0; j < n_imp; j++) {
        int imp = soltoimp[j];
        double inv_o[MAXMAT], inv_n[MAXMAT];
        if (imp == V || imp == I) continue;
        for (m = 0; m < MAXMAT; m++) inv_o[m] = inv_n[m] = 0.0;
        for (k = 0; k < nsnap; k++) {
            int mat = snap[k].mat;
            if (conserved_density(imp, mat)) inv_o[mat] += snap[k].c[imp] * snap[k].vol;
        }
        for (n = 0; n < nn; n++) {
            int mat = mat_nd(n);
            if (!(vold[n] > 0.0) || !conserved_density(imp, mat)) continue;
            if (changed[n]) inv_n[mat] += nd[n]->sol[j] * vold[n];
            else            inv_o[mat] -= nd[n]->sol[j] * vold[n];
        }
        for (m = 0; m < MAXMAT; m++) {
            double f;
            if (!(inv_n[m] > 0.0)) continue;
            f = (inv_o[m] > 0.0) ? inv_o[m] / inv_n[m] : 0.0;
            if (fabs(f - 1.0) <= 1e-14) continue;
            for (n = 0; n < nn; n++) {
                if (!changed[n] || mat_nd(n) != m) continue;
                nd[n]->sol[j] *= f;
                for (i = 0; i < n_imp; i++)
                    if (conserved_parent(soltoimp[i]) == imp) nd[n]->sol[i] *= f;
            }
        }
    }
    free(vold);
    free(changed);
}

/* A film on the same material shares the old surface nodes (one node per point and
 * material), whose volume grows by the film's share.  Keeping their concentration there
 * created dopant: undoped oxide on a 5 nm oxide implanted with 1e15 boron tripled the
 * oxide's boron, and the geometry core then restored that inflated inventory by raising
 * the concentrations (2026-12-22).  Each shared node keeps its own dose plus the film's:
 * c = (c Vold + cfilm Vfilm) / (Vold + Vfilm), the active part in proportion.
 * Species a deposit does not dope are absent from the film (cfilm = 0); point defects
 * and ambients keep their values. */
static void deposit_share_dose(int region,int doped,double conc)
{
    int t,i,j,k,n,mater=mat_reg(region);
    double *vold=salloc(double,nn+1),*vfilm=salloc(double,nn+1);
    for(i=0;i<nn;i++)vold[i]=vfilm[i]=0;
    for(t=0;t<ne;t++) {
        if(tri[t]==NULL || mat_reg(tri[t]->regnum)!=mater)continue;
        for(k=0;k<nvrt;k++) {
            n=tri[t]->nd[k];
            if(tri[t]->regnum==region)vfilm[n]+=tri[t]->earea[k];
            else vold[n]+=tri[t]->earea[k];
        }
    }
    for(n=0;n<nn;n++) {
        if(!(vold[n]>0 && vfilm[n]>0))continue;
        for(j=0;j<n_imp;j++) {
            int imp=soltoimp[j];
            double c=nd[n]->sol[j],film,shared;
            if(imp==V || imp==I || !conserved_density(imp,mater))continue;
            film=imp==doped?conc:0.0;
            shared=(c*vold[n]+film*vfilm[n])/(vold[n]+vfilm[n]);
            if(c>0)
                for(i=0;i<n_imp;i++)
                    if(conserved_parent(soltoimp[i])==imp)nd[n]->sol[i]*=shared/c;
            else if(shared>0)
                for(i=0;i<n_imp;i++)
                    if(conserved_parent(soltoimp[i])==imp)nd[n]->sol[i]=shared;
            nd[n]->sol[j]=shared;
        }
    }
    free(vold);free(vfilm);
}

/************************************************************************
 *									*
 *	user_deposit( ) - get the parameters for deposition of a new	*
 *  material.								*
 *									*
 *  Original:	CSR	3/86						*
 *		MEL	4/87   rewrote the work portion			*
 *		LCC     4/90   add 1-D mode				*
 ************************************************************************/
user_deposit( par, param )
char *par;
struct par_str *param;
{
    register int mater, ndiv, i;
    double thick;
    struct line *p;
    struct line *op;
    int nump, numop;
    int square = TRUE;
    int iskel;
    extern string_offset();
    char *sfile;
    int imp, impa, sol, r;
    double conc, space;
    static float *old_pts = NULL;   /* pre-deposit points of the deposited material (core path) */
    static int old_pts_n = 0;
    struct dep_old_node *old_snap = NULL;
    int old_snap_n = 0;
    double temp, pressure;
    int oldnn = nn;
    double *construction=NULL;
    int construction_count=0;

    sfile = NULL;
    if( InvalidMeshCheck()) return -1;

    /*increment the process step counter*/
    process_step++;
    GridSave();

#   define chosen(A) (is_specified( param, A) && get_bool( param, A))
    if (chosen ("silicon")) mater = Si;
    if (chosen ("poly")) mater = Poly;
    if (chosen ("oxide")) mater = SiO2;
    if (chosen ("nitride")) mater = SiNi;
    if (chosen ("oxynitride")) mater = OxNi;
    if (chosen ("photoresist")) mater = PhRs;
    if (chosen ("aluminum")) mater = Al;
    if (chosen ("gaas")) mater = GaAs;
    if (chosen ("titanium")) mater = Ti;
    if (chosen ("tisi2")) mater = TiSi2;
    if (chosen ("molybdenum")) mater = Mo;

    thick = 1e-4 * get_float( param, "thick");
    ndiv = get_int( param, "divisions");

    /* check for a string file for deposit */
    sfile = get_string( param, "file" );

    /* A deposit up to a given top line (2026-11-28): with the geometry core, a
     * conformal film thick enough to reach above the line everywhere, then a
     * polygon etch of everything above the line - both robust paths.  The old
     * string deposit triangulated the region under the line itself and failed on
     * post-etch surfaces ("Region has malformed boundary", RIT resist masks). */
    {
        static int planar_depth = 0;
        if (sfile && mode == TWOD && planar_depth == 0 && geometry_core_on() &&
            suprem_option("SUPREM4_PLANAR_DEPOSIT")) {
            struct line *ln = NULL, *sf = NULL;
            int nl = string_offset(sfile, &ln), ns = find_surf(&sf), i, j;
            const char *name = mater == Si ? "silicon" : mater == SiO2 ? "oxide" : mater == SiNi ? "nitride" :
                               mater == Poly ? "poly" : mater == OxNi ? "oxynitride" : mater == PhRs ? "photoresist" :
                               mater == Al ? "aluminum" : mater == GaAs ? "gaas" : mater == Ti ? "titanium" : mater == TiSi2 ? "tisi2" : mater == Mo ? "molybdenum" : NULL;
            if (name && nl >= 2 && ns >= 1) {
                double need = 0, top = 1e30, x, yl, t;
                char cmd[256];
                for (i = 0; i < ns; i++) {   /* line height over each surface point (y grows downward) */
                    x = sf[i].x;
                    for (j = 0; j + 1 < nl && !(ln[j].x <= x && x <= ln[j + 1].x); j++);
                    if (j + 1 >= nl) j = nl - 2;
                    t = ln[j + 1].x != ln[j].x ? (x - ln[j].x) / (ln[j + 1].x - ln[j].x) : 0;
                    yl = ln[j].y + t * (ln[j + 1].y - ln[j].y);
                    if (sf[i].y - yl > need) need = sf[i].y - yl;
                }
                for (j = 0; j < nl; j++) if (ln[j].y < top) top = ln[j].y;
                need += 0.05e-4;   /* 0.05 um above the line everywhere */
                planar_depth++;
                {   /* (2026-12-02) keep the film's doping and spacing (they were dropped) */
                    static const char *dop[] = {"arsenic","phosphorus","antimony","boron","gallium",NULL};
                    char extra[128] = "";
                    int d;
                    for (d = 0; dop[d]; d++)
                        if (get_bool(param, (char *)dop[d])) {
                            snprintf(extra, sizeof extra, " %s conc=%.9g", dop[d], get_float(param, "concentrat"));
                            break;
                        }
                    if (is_specified(param, "space"))
                        snprintf(extra + strlen(extra), sizeof extra - strlen(extra), " space=%.9g", get_float(param, "space"));
                    snprintf(cmd, sizeof cmd, "deposit %s thick=%.6g divisions=%d%s", name, need * 1e4, ndiv > 0 ? ndiv : 1, extra);
                }
                do_str(cmd);
                snprintf(cmd, sizeof cmd, "etch %s start x=%.9g y=%.9g", name, ln[0].x * 1e4, top * 1e4 - 10);
                do_str(cmd);
                for (j = 0; j < nl; j++) {
                    snprintf(cmd, sizeof cmd, "etch continue x=%.9g y=%.9g", ln[j].x * 1e4, ln[j].y * 1e4);
                    do_str(cmd);
                }
                snprintf(cmd, sizeof cmd, "etch done x=%.9g y=%.9g", ln[nl - 1].x * 1e4, top * 1e4 - 10);
                do_str(cmd);
                planar_depth--;
                free(ln); free(sf);
                return 0;
            }
            free(ln); free(sf);
        }
    }

    if (sfile == NULL)  {
	if ( is_specified( param, "space" ) )
	    space = get_float( param, "space" ) * 1.0e-4;
	else
	    space = thick / ndiv;

	/* People have been known to forget vital information */
	if (thick <= 0 || space <= 0) {
	    fprintf( stderr, "Bad deposition parameters: thick %e spacing %e\n",
		thick*1e4, space*1e4);
	    return(-1);
	}

	if ( is_specified( param, "square" ) )
	    square = get_bool( param, "square" );
	else
	    square = TRUE;
    }

    /*work out which impurity to use in the doping*/
    imp = -1;
    if      ( get_bool( param, "arsenic" ))    imp = As;
    else if ( get_bool( param, "phosphorus" )) imp = P;
    else if ( get_bool( param, "antimony" ))   imp = Sb;
    else if ( get_bool( param, "boron" ))      imp = B;
    else if ( get_bool( param, "gallium" ))    imp = Ga;
    else if ( get_bool( param, "beryllium" ))	imp = iBe;
    else if ( get_bool( param, "magnesium" ))	imp = iMg;
    else if ( get_bool( param, "selenium" ))	imp = iSe;
    else if ( get_bool( param, "isilicon" ))	imp = iSi;
    else if ( get_bool( param, "tin" ))		imp = iSn;
    else if ( get_bool( param, "germanium" ))	imp = iGe;
    else if ( get_bool( param, "zinc" ))	imp = iZn;
    else if ( get_bool( param, "carbon" ))	imp = iC;
    else if ( get_bool( param, "generic" ))	imp = iG;

    /* Polygon deposit through the geometry core (2026-11-28): the film as a polygon,
     * triangulated and stitched; SUPREM's region, surface line, offset and skeleton gridder
     * below are the fallback.  It runs before SUPREM's offset construction, which panicked
     * on some surfaces ("domain deposition cannot represent the requested coating") before
     * the core was asked.  Poly included: poly_init is a stub in this build (diffuse/poly.c). */
    if (!sfile && mode == TWOD && mater == Ti) {
        /* titanium (TSUPREM-4 silicide model): the first 2 nm of TiSi2 on the exposed
         * silicon and poly, then the titanium over everything; the titanium left to react
         * is its thickness less the 2 nm's share (2 / 2.43 nm) */
        extern int geometry_core_silicide_init(void);
        extern void geometry_core_silicide_titanium(double);
        int ri = geometry_core_silicide_init();
        geometry_core_silicide_titanium(thick * 1e4 - (ri > 0 ? 0.002 / 2.43 : 0.0));
    }
    /*get the concentration (2026-12-02: before the core path, which jumped over it and doped the
     *film with an uninitialized value)*/
    conc = get_float( param, "concentrat" );

    if (!sfile && mode == TWOD) {
        extern int geometry_core_polygon_deposit(int, double, double, int);
        /* points already carrying the deposited material: if the core merges the film into an
         * existing region of that material, only the new film's nodes may be doped */
        int k, fr;
        old_pts_n = 0;
        if (imp > 0) {
            old_pts = salloc(float, 2 * (nn + 1));
            for (k = 0; k < nn; k++)
                if (mat_nd(k) == mater) {
                    old_pts[2*old_pts_n] = cordinate(pt_nd(k), 0);
                    old_pts[2*old_pts_n+1] = cordinate(pt_nd(k), 1);
                    old_pts_n++;
                }
        }
        old_snap = deposit_snapshot_old(&old_snap_n);
        fr = geometry_core_polygon_deposit(mater, thick, space, ndiv);
        if (fr >= 0) {
            r = fr;
            process_surface_clear();
            goto film_built;
        }
        if (old_snap) { free(old_snap); old_snap = NULL; old_snap_n = 0; }
        if (old_pts) { free(old_pts); old_pts = NULL; old_pts_n = 0; }
    }

    /*make a new region*/
    r = mk_reg( mater );

    /*generate the line of the surface*/
    nump = find_surf( &p );


    /*generate the offset line*/
    if (sfile)  {
        numop = string_offset( sfile, &op );
        thick = p[0].y - op[0].y;
    }
    else
        numop = gen_offset( nump, p, &op, thick, space);

#ifdef SUPREM_DOMAIN_OFFSET
    if(!sfile && mode==TWOD && suprem_option("SUPREM4_PROCESS_SURFACE") &&
       !strcmp(suprem_option("SUPREM4_PROCESS_SURFACE"),"1") &&
       suprem_option("SUPREM4_DEPOSITION_GEOMETRY") &&
       !strcmp(suprem_option("SUPREM4_DEPOSITION_GEOMETRY"),"domain")) {
        extern int suprem_nominal_offset(int,const double *,double,double,double **);
        double *input=salloc(double,2*nump);
        for(i=0;i<nump;i++){input[2*i]=p[i].x;input[2*i+1]=p[i].y;}
        construction_count=suprem_nominal_offset(nump,input,thick,space,&construction);
        free(input);
        if(construction_count<2)panic("cannot construct nominal deposition surface");
    }
#endif
    process_surface_clear();

    /*build a skeleton region and go at it*/
    iskel = build_skel( nump, p, numop, op, ndiv, r, (double)thick/ndiv, square );

    free(op);

    /*do the triangulation of the skeleton region*/
    grid( iskel, r, FALSE, TRUE );

    /*remove the original skeleton*/
    free_skel(iskel);

    /*clean up mesh*/
    bd_connect_material( "after deposit" );
    /* `space` is the point spacing along the outer edge of the deposit and
     * `divisions` the number of vertical layers (SUPREM-IV.GS manual); the
     * offset line and skeleton above already honour both.  Enforcing `space`
     * as a maximum edge length throughout the film (and on the interface
     * beneath it) is optional: SUPREM4_DEPOSITION_INTERIOR_SPACING=1. */
    if(!sfile && suprem_option("SUPREM4_DEPOSITION_INTERIOR_SPACING") &&
       deposition_spacing(r,space)<0)return -1;
    if(construction) {
        process_surface_record(mater,construction_count,construction);
        free(construction);
    }

film_built:
    /*deposit new nodes with dopant*/
    if ( imp > 0 ) {
	add_impurity( imp, 1.0e5, -1 );

	switch( imp ) {
	case As  : impa = Asa;  break;
	case Sb  : impa = Sba;  break;
	case B   : impa = Ba;   break;
	case P   : impa = Pa;   break;
	case iBe : impa = iBea; break;
	case iMg : impa = iMga; break;
	case iSe : impa = iSea; break;
	case iSi : impa = iSia; break;
	case iSn : impa = iSna; break;
	case iGe : impa = iGea; break;
	case iZn : impa = iZna; break;
	case iC  : impa = iCa;  break;
	case iG  : impa = iGa;  break;
	default  : impa = 0;    break;
	}
	if ( impa && (imptosol[impa] == -1)) {
	    add_impurity(impa, 1.0, -1);
	    SET_FLAGS(impa, ACTIVE);
	}

	sol = imptosol[imp];
	for(i = 0; i < num_nd_reg(r); i++) {
	    int k, old = 0, n = nd_reg(r,i);
	    float x = cordinate(pt_nd(n), 0), y = cordinate(pt_nd(n), 1);
	    for (k = 0; k < old_pts_n && !old; k++)
		old = old_pts[2*k] == x && old_pts[2*k+1] == y;
	    if (!old) set_sol_nd( n, sol, conc );
	}
    }
    if (old_pts) { free(old_pts); old_pts = NULL; old_pts_n = 0; }
    if (old_snap) {
        deposit_restore_old_dose( r, old_snap, old_snap_n );
        free(old_snap); old_snap = NULL; old_snap_n = 0;
    }
    deposit_share_dose( r, imp, conc );

    /*make sure things are okey-dokey*/
    mtest1( "after deposit" );
    mtest2( "after deposit" );

    /*if we deposited poly, calculate the initial grain size*/
    if ( mater == Poly ) {
	temp = pressure = 0.0;

	/* get parameters */
	if ( is_specified( param, "temperature" ) )
	    temp = get_float(param, "temperature");
	if ( is_specified( param, "pressure" ) )
	    pressure = get_float(param, "pressure");

	/*add the grain size*/
        add_impurity( GRN, 0.0, -1 );

	/*inititialize the grain size*/
	poly_init( oldnn, temp, pressure, thick, imp,conc,ndiv );
    }
    {   /* the geometry core rebuilds the new film in layers (its region, material, thickness, divisions) */
	extern void suprem_core_set_param(const char *, double) __attribute__((weak));
	extern int geometry_core_after_geometry(const char *);
	if (suprem_core_set_param && !sfile && geometry_core_on()) {
	    suprem_core_set_param("deposit_region", (double)r);
	    suprem_core_set_param("deposit_material", (double)mater);
	    suprem_core_set_param("deposit_layers", (double)ndiv);
	    suprem_core_set_param("deposit_thick_um", thick * 1e4);
	}
	geometry_core_after_geometry("deposit");
    }
    return(0);
}





/************************************************************************
 *									*
 *	build_skel() - Build a skeleton out of the surface line and	*
 *  the offset outer line.						*
 *									*
 *  Original:	MEL	4/87						*
 *									*
 ************************************************************************/
build_skel( nump, p, numop, op, div, rn, sp, square )
int nump;
struct line *p;
int numop;
struct line *op;
int div;
int rn;
double sp;
int square;
{
    register int i, j;
    int ir;
    int mat = mat_reg(rn);
    int node, n1, gasnd, matnd;
    int e, ln, ip, e1, ef;
    float c[3];
    int sq;

#define min3(A,B,C) (A<B)?((B<C)?B:C):((A<C)?A:C)
#define min2(A,B) ((A<B)?(A):(B))

    /*create the initial skeleton shape*/
    ir = cr_sreg(mat);

    /*go through all the points on the surface and fix the nodes there*/
    ln = -1;
    for( i = 0; i < nump; i++ ) {
	/*find the gas node and maybe the mater node*/
	for( matnd = -1, j = 0; j < num_nd(p[i].p); j++ ) {
	    node = pt[ p[i].p ]->nd[j];
	    if ( mat_nd(node) == GAS )   gasnd = j;
	    if ( mat_nd(node) == mat ) matnd = j;
	}

	/*mark the point as non surface*/
	clr_surf( p[i].p );

	/*if we have no node of mater - change the gas node*/
	if ( matnd == -1 ) {
	    node = nd_pt(p[i].p, gasnd);
	    nd[ node ]->mater = mat;
	    p[i].p = node;
	}
	else {
	    /*destroy the gas node*/
	    n1 = nd_pt(p[i].p, gasnd);
	    fing_nd( n1 );

	    /*save the material node*/
	    node = nd_pt(p[i].p, matnd);

	    /*fix the node list up*/
	    sub_nd_pt(n1, p[i].p);

	    /*store the material node number at p*/
	    p[i].p = node;
	}

	/*build the skeleton by adding edges*/
	if ( ln != -1 ) {
	    /*find the correct edge to add...*/
	    for(ef = -1, e1 = 0; e1 < num_edge_nd(ln) && ef == -1; e1++) {
		e = edge_nd(ln, e1);
		if ( (nd_edg(e,0) == node) || (nd_edg(e,1) == node) ) ef = e;
	    }
	    if ( ef == -1 )
		ef = mk_edg(ln, node);
	    else
		clr( edg[ef], ESURF );

	    ad_edge( ir, ef, sreg[ir]->bnd, MAYBE, BEFORE );
	    set_space(pt_nd(node), len_edg(ef));
	    set_space(pt_nd(ln), min2(len_edg(ef),get_space(pt_nd(ln))));
	}
	else {
	    set_space(pt_nd(node), sp);
	}
	ln = node;
    }

    /*now go up the separator...*/
    for(i = 0; i < div-1; i++) {
	/*figure the coordinates*/
	c[0] = p[nump-1].x + (op[numop-1].x - p[nump-1].x) * (i + 1) / div;
	c[1] = p[nump-1].y + (op[numop-1].y - p[nump-1].y) * (i + 1) / div;

	if ((mode != ONED) && square && (c[0] > p[nump-1].x))
	    c[0] = p[nump-1].x;

	/*make a point and a node*/
	ip = mk_pt( 2, c );
	set_space(ip, sp);
	node = mk_nd( ip, mat );

	/*make the edge and add it*/
	e = mk_edg(ln, node);
	ad_edge( ir, e, sreg[ir]->bnd, MAYBE, BEFORE );
	set_space(pt_nd(node), len_edg(e));
	set_space(pt_nd(ln), min2(len_edg(e),get_space(pt_nd(ln))));

	ln = node;
    }

    /*now walk the offset line*/
    for(i = numop-1; i >= 0; i--) {
	c[0] = op[i].x;
	c[1] = op[i].y;

	if ((mode != ONED) && square && ((c[0] - p[nump-1].x) > 1.0e-8) ) {
	    c[0] = p[nump-1].x;
	    ip = mk_pt( 2, c );
	    sq = FALSE;
	}
	else if ( (mode != ONED) && square && (p[0].x - c[0] > 1.0e-8) ) {
	    c[0] = p[0].x;
	    ip = mk_pt( 2, c );
	    sq = FALSE;
	}
	else {
	    ip = mk_pt( 2, c );
	    set_surf(ip);
	    node = mk_nd( ip, GAS );
	    sq = TRUE;
	}

	node = mk_nd( ip, mat );

	/*make the edge and add it*/
	e = mk_edg(ln, node);
	if ( (mode != ONED) && sq ) set(edg[e], ESURF);
	ad_edge( ir, e, sreg[ir]->bnd, MAYBE, BEFORE );
	set_space(pt_nd(node), len_edg(e));
	set_space(pt_nd(ln), min2(len_edg(e),get_space(pt_nd(ln))));
	ln = node;
    }

    if ( mode == TWOD ) {
	/*finally back down the divider*/
	for(i = div-1; i > 0; i--) {
	    /*figure the coordinates*/
	    c[0] = p[0].x + (op[0].x - p[0].x) * i / div;
	    c[1] = p[0].y + (op[0].y - p[0].y) * i / div;

	    if ((mode != ONED) && square && (c[0] < p[0].x))
		c[0] = p[0].x;

	    /*make a point and a node*/
	    ip = mk_pt( 2, c );
	    set_space(ip, sp);
	    node = mk_nd( ip, mat );

	    /*make the edge and add it*/
	    e = mk_edg(ln, node);
	    ad_edge( ir, e, sreg[ir]->bnd, MAYBE, BEFORE );
	    set_space(pt_nd(node), len_edg(e));
	    set_space(pt_nd(ln), min2(len_edg(e),get_space(pt_nd(ln))));
	    ln = node;
	}

	/*and connect the region*/
	e = mk_edg(ln, p[0].p);
	ad_edge( ir, e, sreg[ir]->bnd, MAYBE, BEFORE );
    }

    /*fix up the region nice*/
    ck_clock(ir, TRUE);

    return(ir);
}



