# UCB CMOS161 2.5D — 2 µm × 2 µm NMOS (Multi-Cut 2D→2.5D, Poly over LOCOS)

Multi-cut 2.5D TCAD example demonstrating **multiple orthogonal 2D SUPREM-IV process cuts → one extruded 2.5D Genius `PRISM6_FVM` device** on a **2 µm × 2 µm UCB CMOS161 NMOS** (`NMOS_2X2` GDS cell):

- **`nmos_2x2_xy`** (horizontal X–Y cut at $y = 0$, $0 \le x \le 10.15\text{ µm}$): Source → 2.0 µm PolySi Gate → Drain, providing the base 2.5D prism mesh, S/D junctions, LDD, and `source`/`gate`/`drain`/`body` contacts.
- **`nmos_2x2_zy`** (vertical Z–Y cut at mid-channel $x = 5.05\text{ µm}$, $0 \le z \le 2.4\text{ µm}$): Active channel ($0 \le z \le 1.0\text{ µm}$) → real SUPREM-IV **LOCOS bird's beak** + **`PFIELD` boron channel-stop implant** + **PolySi gate over LOCOS** ($1.0 \le z \le 2.4\text{ µm}$).
- **`nmos_2x2_sd_zy`** (vertical Z–Y cut through S/D diffusion at $x = 2.75\text{ µm}$, $0 \le z \le 2.4\text{ µm}$): S/D active region → LOCOS + `PFIELD` without poly.

## Running the Multi-Cut 2.5D Flow in the Open TCAD Workbench GUI

1. Open **Examples → UCB CMOS161 2.5D (2×2 µm NMOS, Poly over LOCOS)**.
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
