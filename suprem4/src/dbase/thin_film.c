/*************************************************************************
 * thin_film.c - through-thickness resolution of dielectric films.
 *
 * Dopant transport through a thin dielectric (a gate oxide between n+ poly
 * and the channel) is a barrier problem: the diffusion length in the film
 * is a fraction of its thickness. A film meshed one element thick couples
 * its two interfaces directly, and the discrete transport through it is
 * grossly wrong. For the RIT gate stack (16.9 nm oxide, P-doped poly, 117 min
 * activation) the phosphorus dose entering the channel is
 *     1, 2, 4, 8, 16 element layers:  7.7e10, 2.5e10, 4.3e8, 1.4e8, 1.0e8 cm-2
 * so a one-layer oxide inverts the NMOS channel. Physics and parameters are
 * identical in each case; only the discretization differs.
 *
 * thin_film_conform(L) enforces at least L element layers across every
 * dielectric film that separates two distinct semiconductor regions
 * (see tf_face_class). For each neighbour class c
 * a film coordinate s_c = d_c/(d_c + d_other) is evaluated at every dielectric
 * node, where d_c is the Euclidean distance to the nearest interface segment
 * of class c and d_other the distance to the nearest interface segment of any
 * other class (reflecting sides are not interfaces). s_c depends only on the
 * film geometry, never on the mesh inside it, so the levels are fixed and the
 * construction is idempotent: a film that already has the layers is left alone.
 *
 * An edge of the dielectric (interior or boundary) whose jump |ds_c| exceeds
 * 1/L for some c is split at its crossings of the levels j/M, M = ceil(3L/2),
 * at the exact parametric positions on that edge. Inserted points lie within
 * about one level of their level set, so edges between neighbouring levels
 * jump by about 1/M < 1/L and are not split again; any path between two
 * distinct interfaces therefore crosses at least L edges. Points are added by
 * conforming bisection (sp_gredg), which gives each new node the linear
 * interpolant of every field: the piecewise-linear representation of every
 * dopant is unchanged exactly (but not the film's barrier profile, which the
 * unrefined film does not represent: hence refine once, to the fixed point,
 * before dopant reaches the film; see thin_film_conform, 2026-12-02, barrier
 * layering). Refinement is anisotropic: edges along a film
 * have ds ~ 0 and are never split. A split is made only if every child
 * triangle stays positively oriented (exact predicate).
 *************************************************************************/
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include "global.h"
#include "constant.h"
#include "geom.h"
#include "material.h"
#include "thin_film.h"
extern int sp_gredg();

/* Dielectrics in which dopants diffuse and whose thickness is a barrier. */
static int thin_film_dielectric(int material)
{
    return material==SiO2 || material==OxNi;
}

#define TF_CLASSES MAXREG
#define TF_TMIN 0.1   /* smallest split fraction of an edge (see thin_film_round) */
/* Maximum separation (cm) between two semiconductor reservoirs that counts as a
 * thin dielectric barrier.  Thick films (425 nm TEOS spacers, 500 nm LOCOS field
 * oxides) and single-reservoir S/D oxides far from the poly gate have d1 + d2
 * far above this threshold and must not be layered as barriers. */
static double thin_film_max_thick_cm(void)
{
    const char *e = getenv("SUPREM4_THIN_FILM_MAX_THICK_UM");
    double um = (e && *e) ? atof(e) : 0.03;   /* default 30 nm */
    return um > 0.0 ? um * 1.0e-4 : 0.0;
}

struct tf_segment {double x0,y0,x1,y1; int cls;};
static int tf_face_class(int t,int f);

static double tf_segment_distance(double px,double py,const struct tf_segment *g)
{
    double dx=g->x1-g->x0,dy=g->y1-g->y0,l2=dx*dx+dy*dy,t=0;
    if(l2>0) {
        t=((px-g->x0)*dx+(py-g->y0)*dy)/l2;
        if(t<0)t=0;
        if(t>1)t=1;
    }
    return hypot(px-(g->x0+t*dx),py-(g->y0+t*dy));
}

/* Collect semiconductor-interface segments bounding live dielectric triangles.
 * Returns the number of distinct semiconductor reservoir classes found. */
static int tf_collect_segments(struct tf_segment **out_seg,int *out_nseg,int classes[TF_CLASSES])
{
    int i,f,c,nseg=0,segcap=0,nclass=0;
    struct tf_segment *seg=NULL;
    memset(classes,0,TF_CLASSES*sizeof(int));
    for(i=0;i<ne;i++) {
        if(dead_tri(i) || !leaf(tri[i]) || !thin_film_dielectric(mat_reg(reg_tri(i))))continue;
        for(f=0;f<num_face(i);f++) {
            int cls=tf_face_class(i,f),pa,pb;
            if(cls<0)continue;
            if(nseg==segcap) {
                segcap=segcap?2*segcap:256;
                seg=realloc(seg,(size_t)segcap*sizeof(*seg));
                if(!seg)panic("thin film conformity: out of memory");
            }
            pa=pt_nd(nd_face_ele(i,0,f));pb=pt_nd(nd_face_ele(i,1,f));
            seg[nseg].x0=xcord(pa);seg[nseg].y0=ycord(pa);
            seg[nseg].x1=xcord(pb);seg[nseg].y1=ycord(pb);
            seg[nseg].cls=cls;classes[cls]=1;nseg++;
        }
    }
    for(c=0;c<TF_CLASSES;c++)nclass+=classes[c];
    *out_seg=seg;*out_nseg=nseg;
    return nclass;
}

/* Sum of distances (cm) from (px, py) to the two nearest distinct semiconductor
 * reservoir classes.  Equals the local film thickness inside a barrier between
 * two reservoirs, and is large elsewhere (field oxide, S/D oxide, thick TEOS). */
static double tf_barrier_span(double px,double py,const struct tf_segment *seg,int nseg,const int classes[TF_CLASSES])
{
    double d[TF_CLASSES],d1=INFINITY,d2=INFINITY;
    int c,k;
    for(c=0;c<TF_CLASSES;c++)d[c]=INFINITY;
    for(k=0;k<nseg;k++) {
        double dist=tf_segment_distance(px,py,&seg[k]);
        if(dist<d[seg[k].cls])d[seg[k].cls]=dist;
    }
    for(c=0;c<TF_CLASSES;c++) if(classes[c]) {
        if(d[c]<d1){d2=d1;d1=d[c];}
        else if(d[c]<d2)d2=d[c];
    }
    return d1+d2;
}

/* Interface class of face f of dielectric triangle t: the region across it
 * when that region is a semiconductor (a dopant reservoir), otherwise -1.
 * The barrier problem is transport between two reservoirs through the film:
 * gate oxide between poly and channel, interpoly dielectric, buried oxide.
 * Gas carries no impurities and its surface is a no-flux boundary, metal,
 * nitride and resist are not dopant reservoirs, and a dielectric neighbour,
 * reflecting side or backside is not an interface; a film facing only one
 * reservoir cannot leak and is not refined. Classes are regions, not
 * materials, so two distinct regions of one semiconductor (SOI device layer
 * and substrate) are distinct reservoirs. Edges join material-specific nodes,
 * so the medium across a face is found from the face neighbour. */
static int tf_face_class(int t,int f)
{
    int nb=neigh_fc(t,f),r;
    if(nb<0 || dead_tri(nb))return -1;
    r=reg_tri(nb);
    if(r<0 || r>=TF_CLASSES || INSULATE(mat_reg(r)))return -1;
    return r;
}

/* An edge of at least one live dielectric triangle, with dielectric nodes.
 * Film boundary edges count: an edge along a reflecting side, an end face or
 * a gas surface couples the two film interfaces just as an interior chord
 * does. sp_gredg splits a boundary edge conformingly in every material. */
static int thin_film_interior(int e)
{
    int k,t,dielectric=0;
    if(dead_edg(e) || num_tri_edg(e)<1)return 0;
    for(k=0;k<num_tri_edg(e);k++) {
        t=tri_edg(e,k);
        if(dead_tri(t) || !leaf(tri[t]))return 0;
        if(thin_film_dielectric(mat_reg(reg_tri(t))))dielectric=1;
    }
    return dielectric && thin_film_dielectric(mat_nd(nd_edg(e,0))) &&
           thin_film_dielectric(mat_nd(nd_edg(e,1)));
}

/* Would splitting edge e at c leave every child triangle positive? */
static int thin_film_children_valid_one(int e,const float *c);
/* The partner of edge e: the edge joining the same two points through other nodes (the adjacent
 * material), which sp_gredg splits at the same point (refine/sp_edge.c). */
static int thin_film_partner_edge(int e)
{
    int i,j,p1=pt_edg(e,0),p2=pt_edg(e,1),n1=nd_edg(e,0),tn,et;
    for(i=0;i<num_nd(p1);i++) {
        if((tn=nd_pt(p1,i))==n1)continue;
        for(j=0;j<num_edge_nd(tn);j++) {
            et=edge_nd(tn,j);
            if(pt_edg(et,(pt_edg(et,0)==p1)?1:0)==p2)return et;
        }
    }
    return -1;
}
/* (2026-12-02) Both the dielectric edge and its partner are split: check the children on both sides. */
static int thin_film_children_valid(int e,const float *c)
{
    int o=thin_film_partner_edge(e);
    return thin_film_children_valid_one(e,c) && (o<0 || thin_film_children_valid_one(o,c));
}
static int thin_film_children_valid_one(int e,const float *c)
{
    int k,j,t,a,b,child;
    float v[3][MAXDIM];
    for(k=0;k<num_tri_edg(e);k++) {
        t=tri_edg(e,k);a=b=-1;
        for(j=0;j<3;j++) {
            if(vert_tri(t,j)==nd_edg(e,0))a=j;
            if(vert_tri(t,j)==nd_edg(e,1))b=j;
            memcpy(v[j],cord_arr(pt_nd(vert_tri(t,j))),sizeof(v[j]));
        }
        if(a<0 || b<0)return 0;
        for(child=0;child<2;child++) {
            float saved[MAXDIM];
            j=child?b:a;memcpy(saved,v[j],sizeof(saved));memcpy(v[j],c,sizeof(saved));
            if(orient2d_float_sign(v[0],v[1],v[2])<=0)return 0;
            memcpy(v[j],saved,sizeof(saved));
        }
    }
    return 1;
}

static int thin_film_round(int layers)
{
    int *index=NULL,count=0,nn_orig=nn,i,j,k,e,c,classes[TF_CLASSES],nclass=0,pass=0,splits=0,refused=0;
    int nseg=0,levels_m=(3*layers+1)/2;
    double max_thick=thin_film_max_thick_cm();
    struct tf_segment *seg=NULL;
    double *s=NULL; /* s[class*count + dielectric index], -1 = undefined */
    if(mode!=TWOD || layers<2)return 0;
    /* Interface segments of every class bounding the dielectric. */
    nclass=tf_collect_segments(&seg,&nseg,classes);
    if(nclass<2){free(seg);return 0;}
    /* Film coordinates at every dielectric node. */
    index=malloc((size_t)nn*sizeof(int));
    if(!index)panic("thin film conformity: out of memory");
    for(i=0;i<nn;i++) {
        index[i]=-1;
        if(dead_nd(i) || !thin_film_dielectric(mat_nd(i)) || num_tri_nd(i)==0)continue;
        index[i]=count++;
    }
    s=malloc((size_t)TF_CLASSES*(count?count:1)*sizeof(double));
    if(!s)panic("thin film conformity: out of memory");
    for(i=0;i<nn;i++) if(index[i]>=0) {
        double d[TF_CLASSES],px=xcord(pt_nd(i)),py=ycord(pt_nd(i));
        for(c=0;c<TF_CLASSES;c++)d[c]=INFINITY;
        for(k=0;k<nseg;k++) {
            double dist=tf_segment_distance(px,py,&seg[k]);
            if(dist<d[seg[k].cls])d[seg[k].cls]=dist;
        }
        /* Nearest and second-nearest class: the nearest other class of c. */
        double d1=INFINITY,d2=INFINITY;
        int c1=-1;
        for(c=0;c<TF_CLASSES;c++) if(classes[c]) {
            if(d[c]<d1){d2=d1;d1=d[c];c1=c;}
            else if(d[c]<d2)d2=d[c];
        }
        /* Only dielectric nodes inside a thin barrier (d1 + d2 <= max_thick)
         * receive barrier coordinates.  Thick films (TEOS spacer, LOCOS field
         * oxide) and single-reservoir S/D oxides are left untouched. */
        if(max_thick>0.0 && d1+d2>max_thick) {
            for(c=0;c<TF_CLASSES;c++) s[(size_t)c*count+index[i]]=-1;
            continue;
        }
        for(c=0;c<TF_CLASSES;c++) {
            double other=c==c1?d2:d1,v=-1;
            if(classes[c]) {
                if(d[c]==0)v=0;
                else if(other==0)v=1;
                else if(isfinite(d[c]) && isfinite(other))v=d[c]/(d[c]+other);
            }
            s[(size_t)c*count+index[i]]=v;
        }
    }
    free(seg);
    /* Insert the iso-levels j/K of every coordinate on each original interior
     * dielectric edge that crosses them, at their exact parametric positions.
     * Each original edge receives at most K-1 points per coordinate, so the
     * construction is bounded; the Delaunay pass in bd_connect then connects
     * the inserted points into layers. */
    {
        int limit=ned,nlev,lev;
        double *levels=malloc((size_t)TF_CLASSES*levels_m*sizeof(double));
        if(!levels)panic("thin film conformity: out of memory");
        for(e=0;e<limit;e++) {
            int a,b,q;
            double ax,ay,bx,by;
            if(!thin_film_interior(e))continue;
            a=nd_edg(e,0);b=nd_edg(e,1);
            if(a<0 || b<0 || a>=nn_orig || b>=nn_orig || index[a]<0 || index[b]<0)continue;
            /* Parametric positions (from a) of all level crossings. */
            nlev=0;
            for(c=0;c<TF_CLASSES;c++) {
                double sa=s[(size_t)c*count+index[a]],sb=s[(size_t)c*count+index[b]];
                if(!classes[c] || sa<0 || sb<0 || fabs(sb-sa)*layers<=1+1e-9)continue;
                for(lev=1;lev<levels_m;lev++) {
                    double l=(double)lev/levels_m,t=(l-sa)/(sb-sa);
                    /* (2026-12-02) An endpoint within TF_TMIN of the edge from a level lies on it to a
                     * fraction of a level and serves as the layer node.  The former 1e-6 admitted
                     * crossings ~1e-4 nm from a node already on the level (s = 0.49999 at an oxide's
                     * middle row against level 3/6): after rounding to the stored coordinates the
                     * point was a near-duplicate, its zero-area triangles had couplings ~1e6, and
                     * boron short-circuited through the CMOS161 gate oxide (2.8e17 cm-3 in the channel
                     * after 30 min at 900 C; m64). */
                    if(t>TF_TMIN && t<1-TF_TMIN)levels[nlev++]=t;
                }
            }
            if(!nlev)continue;
            /* Split from the far end so the remaining edge keeps endpoint a. */
            for(i=1;i<nlev;i++)for(j=i;j>0 && levels[j]>levels[j-1];j--) {
                double tmp=levels[j];levels[j]=levels[j-1];levels[j-1]=tmp;
            }
            ax=xcord(pt_nd(a));ay=ycord(pt_nd(a));bx=xcord(pt_nd(b));by=ycord(pt_nd(b));
            {
            double last_t=1.0;   /* splits run from the far end (t = 1) towards a */
            for(q=0;q<nlev;q++) {
                float point_c[MAXDIM]={0};
                int point,node,end=nd_edg(e,1);
                /* (2026-12-02) crossings of different classes closer than TF_TMIN to the previous
                 * accepted split (or to the far end) would make near-duplicate points: skip them. */
                if(last_t-levels[q]<TF_TMIN)continue;
                point_c[0]=ax+levels[q]*(bx-ax);point_c[1]=ay+levels[q]*(by-ay);
                if((point_c[0]==xcord(pt_nd(a)) && point_c[1]==ycord(pt_nd(a))) ||
                   (point_c[0]==xcord(pt_nd(end)) && point_c[1]==ycord(pt_nd(end))) ||
                   !thin_film_children_valid(e,point_c)) {refused++;continue;}
                sp_gredg(e,point_c,&point);
                node=node_mat(nd_pt(point,0),mat_nd(a));
                if(node<0)panic("thin film conformity: split lost its dielectric node");
                splits++;
                last_t=levels[q];
            }
            }
        }
        free(levels);
        pass=0;
    }
    free(s);free(index);
    if(splits) {
        bd_connect("thin film conformity");
        if(getenv("SUPREM4_MESH_DIAG") || getenv("SUPREM4_THIN_FILM_DIAG"))
            fprintf(stderr,"[thin-film] layers=%d splits=%d refused=%d passes=%d\n",layers,splits,refused,pass+1);
    }
    return splits;
}

/* Interface edges the layers made obtuse.  Layer points are inserted only
 * inside the film, so a film interface edge longer than about twice the
 * first layer's thickness faces an obtuse film angle: a negative box
 * coupling across the interface (RIT gate cell: 16 edges of the poly / gate
 * oxide interface, 98-121 deg).  Such an edge is bisected (sp_gredg: in
 * every material, every field interpolated linearly); the Delaunay pass
 * reconnects the half edges to the nearer layer points.  Bounded rounds. */
/* (2026-12-02, audit M2.4) The pass stopped after 6 rounds: an edge of
 * 500 nm is then still 7.8 nm long, obtuse against a 1-2 nm first layer,
 * and the next sweep only reruns this pass if the level rounds inserted
 * points. Run to the fixed point instead; termination is guaranteed by the
 * 1 nm minimum edge (halves stay above 5 A), which any edge up to 1 mm
 * reaches within 20 rounds. Interior film chords are not bisected here on
 * purpose: they are flippable, and geom()'s Delaunay flip handles them. */
#define TF_ENCROACH_ROUNDS 40
static int thin_film_encroached(int budget)
{
    int round,total=0;
    double max_thick=thin_film_max_thick_cm();
    for(round=0;round<TF_ENCROACH_ROUNDS;round++) {
        int t,f,k,splits=0,ne0=ne,ned0=ned,classes[TF_CLASSES],nseg=0,nclass;
        struct tf_segment *seg=NULL;
        int *mark;
        if(budget>0 && total>=budget)break;
        nclass=tf_collect_segments(&seg,&nseg,classes);
        if(nclass<2){free(seg);break;}
        mark=calloc((size_t)(ned>0?ned:1),sizeof(int));
        if(!mark)panic("thin film conformity: out of memory");
        /* (2026-12-02) sp_gredg appends triangles and edges: mark[] covers the edges of the round's
         * start only, so new ones (index >= ned0) were read and written out of bounds. */
        for(t=0;t<ne0;t++) {
            if(dead_tri(t) || !leaf(tri[t]) || !thin_film_dielectric(mat_reg(reg_tri(t))))continue;
            for(f=0;f<num_face(t);f++) {
                int a,b,o,e=-1,newpt;
                double ax,ay,bx,by,ox,oy,ux,uy,vx,vy,cosang,cx,cy;
                float c[MAXDIM]={0};
                if(tf_face_class(t,f)<0)continue;
                a=nd_face_ele(t,0,f);b=nd_face_ele(t,1,f);o=vert_tri(t,f);
                ax=xcord(pt_nd(a));ay=ycord(pt_nd(a));bx=xcord(pt_nd(b));by=ycord(pt_nd(b));
                ox=xcord(pt_nd(o));oy=ycord(pt_nd(o));
                ux=ax-ox;uy=ay-oy;vx=bx-ox;vy=by-oy;
                cosang=(ux*vx+uy*vy)/(hypot(ux,uy)*hypot(vx,vy));
                if(!(cosang < -0.0087))continue;          /* apex below 90.5 deg */
                /* Only bisect interface edges that actually bound a thin barrier;
                 * never chop LOCOS field-oxide or S/D screen-oxide interfaces. */
                if(max_thick>0.0) {
                    cx=(ax+bx+ox)/3.0;cy=(ay+by+oy)/3.0;
                    if(tf_barrier_span(cx,cy,seg,nseg,classes)>max_thick)continue;
                }
                for(k=0;k<3;k++) {
                    int g=edg_ele(t,k);
                    if(g>=0 && ((nd_edg(g,0)==a && nd_edg(g,1)==b) || (nd_edg(g,0)==b && nd_edg(g,1)==a))) {e=g;break;}
                }
                if(e<0 || e>=ned0 || mark[e] || hypot(bx-ax,by-ay)<2*5e-8)continue;   /* halves stay above 5 A */
                if(budget>0 && total+splits>=budget)continue;
                c[0]=0.5*(ax+bx);c[1]=0.5*(ay+by);
                if(!thin_film_children_valid(e,c))continue;
                mark[e]=1;
                sp_gredg(e,c,&newpt);
                splits++;
            }
        }
        free(mark);
        free(seg);
        if(!splits)break;
        bd_connect("thin film interface conformity");
        total+=splits;
    }
    if(total && (getenv("SUPREM4_MESH_DIAG") || getenv("SUPREM4_THIN_FILM_DIAG")))
        fprintf(stderr,"[thin-film] interface edges bisected=%d\n",total);
    return total;
}

#define TF_SWEEPS 12
int thin_film_conform(int layers)
{
    int sweep,round,splits,total=0,settled=0;
    extern int geometry_core_get_max_points(void);
    int max_pts=geometry_core_get_max_points();
    int budget=0;
    /* Cap encroachment splits so an unstructured film can never exceed the global
     * point ceiling (small standalone decks like the barrier test stay unbounded). */
    if(max_pts>0 && np>4000) {
        int room=max_pts-np;
        budget=room>1000?room/2:500;
    }
    for(sweep=0;sweep<TF_SWEEPS;sweep++) {
        int inserted=0;
        for(round=0;round<3;round++) {
            splits=thin_film_round(layers);
            inserted+=splits;
            if(!splits)break;
        }
        if(!inserted){settled=1;break;}
        total+=inserted;
        {
            int rem=budget>0?(budget>total?budget-total:0):0;
            if(budget<=0 || rem>0) total+=thin_film_encroached(rem);
        }
        if(budget>0 && total>=budget) {
            fprintf(stderr,"[thin-film] point budget reached (%d splits, np=%d, max=%d)\n",total,np,max_pts);
            settled=1;
            break;
        }
    }
    if(!settled)
        fprintf(stderr,"[thin-film] layering not settled after %d sweeps (%d points): the next anneal refines "
                "again and interpolates the film's current profile\n",TF_SWEEPS,total);
    return total;
}

/* Anisotropic vertical layering of exposed dielectric films (SiO2/OxNi) on
 * semiconductor (Si/Poly/GaAs) to target thickness target_dz_cm.
 *
 * When the geometry core runs on a wide anisotropic grid (e.g. method keep.grid
 * or a wide planar device), grown oxides can remain 1 element thick because
 * grid_add() is skipped and grid.oxide acts only as a lower bound.  An implant
 * stopping in the top of a 1-element-thick masking oxide then shares an edge
 * directly with the silicon interface and leaks dopant into the channel during
 * the drive-in (and dopant segregation into a 1-element grown oxide is mesh
 * dependent).
 *
 * Unlike thin_film_conform(), this pass:
 *   1. pairs semiconductor interfaces (class 0) with exposed gas surfaces (class 1),
 *      ignoring reflecting sides and backsides (so buried glass substrates are untouched);
 *   2. sets local layer count L = clamp(ceil(thick / target_dz_cm), 2, 10) wherever
 *      thick > 1.25 * target_dz_cm;
 *   3. bisects only edges crossing the film thickness (|ds|*L > 1) via sp_gredg(),
 *      never calling thin_film_encroached(), so silicon gets zero new vertices and
 *      horizontal column counts never explode. */
static int dielectric_layer_round(double target_dz_cm)
{
    int i, j, k, e, f, nseg = 0, segcap = 0, has_semi = 0, has_exp = 0;
    int *index = NULL, *lnode = NULL, count = 0, nn_orig = nn, limit = ned;
    int splits = 0, refused = 0;
    struct tf_segment *seg = NULL;
    double *s = NULL, *tnode = NULL;
    double levels[16];
    if(mode != TWOD || target_dz_cm <= 0.0) return 0;

    for(i = 0; i < ne; i++) {
        if(dead_tri(i) || !leaf(tri[i]) || !thin_film_dielectric(mat_reg(reg_tri(i)))) continue;
        for(f = 0; f < num_face(i); f++) {
            int nb = neigh_fc(i, f), cls = -1, pa, pb;
            if(nb == EXPOSED) {
                cls = 1;
                has_exp = 1;
            } else if(nb >= 0 && !dead_tri(nb)) {
                int r = reg_tri(nb);
                if(r >= 0 && r < TF_CLASSES && !INSULATE(mat_reg(r))) {
                    cls = 0;
                    has_semi = 1;
                }
            }
            if(cls < 0) continue;
            if(nseg == segcap) {
                segcap = segcap ? 2 * segcap : 256;
                seg = realloc(seg, (size_t)segcap * sizeof(*seg));
                if(!seg) panic("dielectric layering: out of memory");
            }
            pa = pt_nd(nd_face_ele(i, 0, f));
            pb = pt_nd(nd_face_ele(i, 1, f));
            seg[nseg].x0 = xcord(pa); seg[nseg].y0 = ycord(pa);
            seg[nseg].x1 = xcord(pb); seg[nseg].y1 = ycord(pb);
            seg[nseg].cls = cls;
            nseg++;
        }
    }
    if(!has_semi || !has_exp) { free(seg); return 0; }

    index = malloc((size_t)nn * sizeof(int));
    if(!index) panic("dielectric layering: out of memory");
    for(i = 0; i < nn; i++) {
        index[i] = -1;
        if(dead_nd(i) || !thin_film_dielectric(mat_nd(i)) || num_tri_nd(i) == 0) continue;
        index[i] = count++;
    }
    if(count == 0) { free(index); free(seg); return 0; }

    s = malloc((size_t)count * sizeof(double));
    tnode = malloc((size_t)count * sizeof(double));
    lnode = malloc((size_t)count * sizeof(int));
    if(!s || !tnode || !lnode) panic("dielectric layering: out of memory");

    for(i = 0; i < nn; i++) if(index[i] >= 0) {
        double d0 = INFINITY, d1 = INFINITY, thick;
        double px = xcord(pt_nd(i)), py = ycord(pt_nd(i));
        int idx = index[i], L;
        for(k = 0; k < nseg; k++) {
            double dist = tf_segment_distance(px, py, &seg[k]);
            if(seg[k].cls == 0) { if(dist < d0) d0 = dist; }
            else { if(dist < d1) d1 = dist; }
        }
        thick = d0 + d1;
        if(!isfinite(thick) || thick <= 1.25 * target_dz_cm) {
            s[idx] = -1.0;
            tnode[idx] = 0.0;
            lnode[idx] = 1;
            continue;
        }
        s[idx] = (d0 == 0.0) ? 0.0 : (d1 == 0.0 ? 1.0 : d0 / thick);
        tnode[idx] = thick;
        L = (int)ceil(thick / target_dz_cm);
        if(L < 2) L = 2;
        if(L > 10) L = 10;
        lnode[idx] = L;
    }
    free(seg);

    for(e = 0; e < limit; e++) {
        int a, b, ia, ib, L, nlev = 0, lev, q;
        double sa, sb, ax, ay, bx, by, last_t, elen, ethick;
        if(!thin_film_interior(e)) continue;
        a = nd_edg(e, 0); b = nd_edg(e, 1);
        if(a < 0 || b < 0 || a >= nn_orig || b >= nn_orig) continue;
        ia = index[a]; ib = index[b];
        if(ia < 0 || ib < 0) continue;
        sa = s[ia]; sb = s[ib];
        if(sa < 0.0 || sb < 0.0) continue;
        L = lnode[ia] > lnode[ib] ? lnode[ia] : lnode[ib];
        /* Only refine under-resolved films (1-2 vertical layers across the full thickness);
         * already multi-layered films (e.g. deposited with divisions >= 3) are left alone. */
        if(L < 2 || fabs(sb - sa) <= 0.45 || fabs(sb - sa) * L <= 1.0 + 1e-9) continue;
        ax = xcord(pt_nd(a)); ay = ycord(pt_nd(a));
        bx = xcord(pt_nd(b)); by = ycord(pt_nd(b));
        /* Only bisect near-vertical column edges (not shallow diagonals spanning wide
         * tensor-grid columns or sloped bird's-beak shoulders): splitting off-vertical
         * edges places off-column vertices that encroach the silicon interface. */
        elen = hypot(bx - ax, by - ay);
        ethick = 0.5 * (tnode[ia] + tnode[ib]);
        if(elen > 1.15 * fabs(sb - sa) * ethick || fabs(bx - ax) > 0.25 * fabs(by - ay)) continue;
        for(lev = 1; lev < L && nlev < 16; lev++) {
            double l = (double)lev / (double)L;
            double t = (l - sa) / (sb - sa);
            if(t > TF_TMIN && t < 1.0 - TF_TMIN) levels[nlev++] = t;
        }
        if(!nlev) continue;
        for(i = 1; i < nlev; i++)
            for(j = i; j > 0 && levels[j] > levels[j - 1]; j--) {
                double tmp = levels[j]; levels[j] = levels[j - 1]; levels[j - 1] = tmp;
            }
        last_t = 1.0;
        for(q = 0; q < nlev; q++) {
            float point_c[MAXDIM] = {0};
            int point, node, end = nd_edg(e, 1);
            if(last_t - levels[q] < TF_TMIN) continue;
            point_c[0] = ax + levels[q] * (bx - ax);
            point_c[1] = ay + levels[q] * (by - ay);
            if((point_c[0] == xcord(pt_nd(a)) && point_c[1] == ycord(pt_nd(a))) ||
               (point_c[0] == xcord(pt_nd(end)) && point_c[1] == ycord(pt_nd(end))) ||
               !thin_film_children_valid(e, point_c)) { refused++; continue; }
            sp_gredg(e, point_c, &point);
            node = node_mat(nd_pt(point, 0), mat_nd(a));
            if(node < 0) panic("dielectric layering: split lost its dielectric node");
            splits++;
            last_t = levels[q];
        }
    }
    free(s); free(tnode); free(lnode); free(index);
    if(splits) {
        bd_connect("dielectric layering");
        if(getenv("SUPREM4_MESH_DIAG") || getenv("SUPREM4_THIN_FILM_DIAG"))
            fprintf(stderr, "[dielectric-layer] target_dz=%.3g um splits=%d refused=%d\n",
                    target_dz_cm * 1e4, splits, refused);
    }
    return splits;
}

int dielectric_layer_conform(double target_dz_cm)
{
    int pass, splits, total = 0;
    for(pass = 0; pass < 3; pass++) {
        splits = dielectric_layer_round(target_dz_cm);
        total += splits;
        if(!splits) break;
    }
    return total;
}
