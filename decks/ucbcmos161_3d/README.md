# UCB CMOS161 1D / 2D / 2.5D / 3D — 2 µm × 2 µm NMOS (Poly over LOCOS)

One process deck and one GDS cell (`NMOS_2X2`) demonstrating all four simulation dimensions in the Wafer Fab (`tcad-fab`):

- **1D (`nmos_2x2_1d`, `nmos_2x2_sd_1d`):** vertical 1D columns at a single `(x, y)` point of `NMOS_2X2` (mid-channel MOS C–V with `genius/nmos_2x2_1d.inp`, and S/D diffusion monitor).
- **2D (`nmos_2x2_xy`, `nmos_2x2_zy`, `nmos_2x2_sd_zy`):** cross-section cuts along the channel and across the width (LOCOS bird's beak + `PFIELD` channel stop + poly over field oxide).
- **2.5D (`nmos_2x2_25d`):** the 2D channel cut extruded into 3D across the width, shaped by the gate and S/D width cuts (off by default).
- **3D (`nmos_2x2_3d`):** full 3D process and device simulation via `process3d` on a 3D window of `NMOS_2X2` (off by default).

## True 3D in the Wafer Fab

The device `nmos_2x2_3d` is a 3D window of the `NMOS_2X2` cell. In the Wafer Fab, turn it on under **Devices** in the DOE panel: it shows as *nmos_2x2_3d (3D)*. **Run wafers** then runs the deck in process3d on that window and the transfer test of `genius/nmos_2x2_3d.inp` on its 3D mesh (hybrid prisms, `mesh3d` in `layout/devices.json`). It is off by default because a full run takes hours: the process takes about 3.5 h with the fine active-edge grid, and the Id–Vg takes hours more at a few GB. Use **3D mesh…** in the Electrical view to crop the window or coarsen the mesh for a quicker run. An earlier full 3D run gave VT lin 0.744 V, against 0.72 V measured. See docs/wafer-fab.md, 3D wafers.

## 2.5D in the Wafer Fab

The device `nmos_2x2_25d` joins the three 2D cuts below into one 3D device: the channel cut `nmos_2x2_xy` extruded across the width, the gate width cut `nmos_2x2_zy` on the poly span and the S/D width cut `nmos_2x2_sd_zy` on both sides (where each applies follows from the layout; **Devices** shows it). Turn it on under **Devices** in the DOE panel: **Run wafers** runs the three cuts in SUPREM-IV, joins them in the **⊕ 2.5D assembly** row and runs the transfer test of `genius/nmos_2x2_25d.inp` on the joined mesh. **2.5D mesh…** in the Electrical view sets the Z plane spacing, crop and X ranges. See docs/wafer-fab.md, 2.5D wafers.

## 2.5D (multi-cut extrusion, Tk workbench)

Multi-cut 2.5D TCAD example demonstrating **multiple orthogonal 2D SUPREM-IV process cuts → one extruded 2.5D Genius `PRISM6_FVM` device** on a **2 µm × 2 µm UCB CMOS161 NMOS** (`NMOS_2X2` GDS cell):

- **`nmos_2x2_xy`** (horizontal X–Y cut at $y = 0$, $0 \le x \le 10.15\text{ µm}$): Source → 2.0 µm PolySi Gate → Drain, providing the base 2.5D prism mesh, S/D junctions, LDD, and `source`/`gate`/`drain`/`body` contacts.
- **`nmos_2x2_zy`** (vertical Z–Y cut at mid-channel $x = 5.05\text{ µm}$, $0 \le z \le 2.4\text{ µm}$): Active channel ($0 \le z \le 1.0\text{ µm}$) → real SUPREM-IV **LOCOS bird's beak** + **`PFIELD` boron channel-stop implant** + **PolySi gate over LOCOS** ($1.0 \le z \le 2.4\text{ µm}$).
- **`nmos_2x2_sd_zy`** (vertical Z–Y cut through S/D diffusion at $x = 2.75\text{ µm}$, $0 \le z \le 2.4\text{ µm}$): S/D active region → LOCOS + `PFIELD` without poly.

## Running the Multi-Cut 2.5D Flow in the Open TCAD Workbench GUI

1. Open **Examples → UCB CMOS161 3D and 2.5D (2×2 µm NMOS, Poly over LOCOS)**.
2. Click **Devices** to select `nmos_2x2_xy` and `nmos_2x2_zy` (default selection), run `process.in` in SUPREM-IV, and export each cut's `silicide.str` to a 2D Genius `.tif` via **Process wizards → Assign contacts to checkpoint**.
3. Launch **Process wizards → Extrude 2D device to 2.5D…** (or **Electrical wizards → Extrude 2D device to 2.5D…**):
   - **2D device.tif:** select the `nmos_2x2_xy` `device.tif` and click **Auto-crop to gate**.
   - **Active width W:** `2.0` µm, **Isolation:** `None (uniform)` (since the LOCOS bird's beak comes directly from the Z–Y cut!) or `LOCOS field oxide`, **Body contact:** checked (bottom of silicon).
   - Under **Additional 2D Cuts**, click **`+ Add Cut…`**:
     - Pick the `nmos_2x2_zy` `.tif`
     - **Orientation:** `Z-Y (width cut)`
     - **Doping blend:** `max` (fuses the `PFIELD` channel-stop boron without double-counting the p-well)
     - **Carve Oxide (LOCOS / STI):** checked, **Auto-align Si top Y:** checked, **Origin shift:** `0.0`
     - (Optionally add `nmos_2x2_sd_zy` restricted to the S/D `X range`!)
   - Click **Preview 2.5D Structure** to inspect the fused 2.5D prism mesh, or **Create & Open 2.5D Deck** → **Run deck**.
4. Open the resulting `.vtu` in **Structure viewer** and click **Interactive 2.5D (WebGL 60 FPS)** to explore live **2.5D Cutaway** (`X ≤ / Y ≥ / Z ≤`, `Mirror Z=0`, `Fade Oxide`) and **2D Slice** (`Z cut`, `X cut`, `Y cut` + 1D line cuts).
