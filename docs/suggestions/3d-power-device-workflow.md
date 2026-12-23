# Suggestion: 3D Power Device Workflow (SUPREM-IV + GDS → Genius 3D)

## Goal
Simulate large power devices in 3D to verify:
- **Junction isolation** (punch-through, dopant overlap, isolation tub integrity)
- **3D corner electric-field crowding** (spherical/toroidal junction breakdown at mask corners, guard rings, racetrack terminations, and field-plate crossings)

without rewriting SUPREM-IV's 2D process engine into 3D or migrating to ViennaPS.

---

## Core Insight
Corner breakdown in power devices is ~90% a **3D electrostatic problem** (Poisson's equation on curved/spherical junctions)—which **Genius already solves in 3D**—and only ~10% a **3D process problem** (lateral dopant spreading and dilution at mask corners). We can keep 2D SUPREM-IV unchanged for calibrated vertical/lateral process physics and reconstruct accurate 3D structures directly from the GDS layout.

---

## Recommended Approaches

### 1. Sweet Spot: 2D SUPREM-IV + Per-Depth GDS Mask Convolution ("Smart 3D")
Naive 2.5D extrusion fails at corners because it only sweeps a 2D cut along a straight line. Instead, combine 2D SUPREM-IV profiles with 2D FFT convolution of the GDS masks:

1. **Run 2D SUPREM-IV (unchanged)** on a mask-edge test cut for each implant/diffusion step (p-well, p+ isolation, n-drift, guard rings, etc.).
2. **Extract per-step profiles** from the 2D `.str` result:
   - Exact vertical profile $C_{\text{1D}}(z)$ (preserving SUPREM's calibrated implant tables, TED, segregation, and oxide consumption).
   - Effective lateral straggle/diffusion length $L_{\text{lat}}(z)$ fitted from the 2D lateral roll-off at the mask edge.
3. **Reconstruct 3D doping from GDS**:
   - Rasterize each GDS mask polygon $M_k(x, y) \in \{0, 1\}$ over the 3D region of interest.
   - At each depth slice $z$, convolve $M_k(x, y)$ with a 2D Gaussian kernel of width $L_{\text{lat}}(z)$ via 2D FFT (milliseconds in NumPy/SciPy):
     $$C_k(x, y, z) = C_{\text{1D}, k}(z) \cdot \left(M_k * G_{L_{\text{lat}}(z)}\right)(x, y)$$
   - Superpose species onto a 3D mesh (generated via **Gmsh** from the GDS + SUPREM layer thicknesses and sidewall slopes; optional 2D signed-distance-field mapping for LOCOS bird's beak around corners).
4. **Export to Genius 3D**:
   - Genius already supports 3D import via Gmsh (`Genius-TCAD-Open/src/solution/gmsh_io.cc`), CGNS (`cgns_io.cc`), and TIF3D (`tif3d_io.cc`).

**Why this captures 3D corners accurately:**
- **Straight edges:** 2D Gaussian convolution reduces identically to the 1D $\operatorname{erfc}$ lateral profile.
- **90° convex corners:** Automatically produces the true 3D corner dilution $\frac{1}{4}\operatorname{erfc}(x/L)\operatorname{erfc}(y/L)$, yielding the shallower, tighter-radius spherical junction at the corner that drives E-field crowding.
- **Concave corners, T-junctions, and guard-ring gaps:** Automatically captures 3D dopant overlap and pinch-off between adjacent features.

---

### 2. Zero-3D-Mesh Shortcut: Axisymmetric (Cylindrical 2D) in Genius
Genius already includes cylindrical/axisymmetric 2D FVM elements (`Genius-TCAD-Open/src/geom/face_cy_tri3_fvm.cc`, `meshgen/mesh_generation_cy2d.cc`).

- A rounded corner of radius $R_{\text{corner}}$ on an isolation ring, guard ring, or racetrack termination is locally axisymmetric.
- Place the existing 2D SUPREM-IV cross-section at $r = R_{\text{corner}}$ in cylindrical coordinates $(r, z)$ and solve in Genius.
- Captures 3D spherical/toroidal field crowding at 2D simulation speed (seconds).
- **Best used for:** Fast corner-radius and edge-termination sweeps. (Does not model asymmetric 3D interactions such as bus crossovers or intersecting L-shaped junctions.)

---

### 3. Optional Upgrade for Nonlinear 3D Diffusion: Fixed-Mesh 3D PETSc Post-Pass
If concentration-dependent diffusion (e.g., very high-dose p+ isolation) causes noticeable error in linear convolution:
- Keep 2D SUPREM-IV for oxidation, implants, and layer geometry.
- Solve only the nonlinear 3D diffusion equation $\partial C/\partial t = \nabla \cdot (D(C)\nabla C)$ on the fixed 3D silicon mesh using **PETSc** (already built in Open TCAD for Genius), avoiding 3D moving boundaries and 3D oxidation mechanics.

---

## Scaling to Large Power Devices: 3D Corner Sub-Modeling
To avoid meshing an entire mm-scale power die in 3D:
- Extend the GDS view of the **Devices…** dialog (`suprem_viewer/webapp/static/js/fab/project.js`) with **3D clip boxes** (e.g., $50 \times 50 \times 50\,\mu\text{m}$) placed around each critical corner, isolation crossing, or termination end.
- Apply Neumann (symmetry) boundary conditions on the box cut faces, refine the 3D mesh locally around junctions and corners in Gmsh, and run reverse-bias breakdown / punch-through simulations in Genius 3D.
