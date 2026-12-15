# UCB CMOS161 3D — 2 µm × 2 µm NMOS (Multi-Cut 2D→3D, Poly over LOCOS)

Tier-1 / Multi-Cut 3D TCAD example demonstrating **multiple orthogonal 2D SUPREM-IV process cuts → one 3D Genius `PRISM6_FVM` device** on a **2 µm × 2 µm UCB CMOS161 NMOS** (`NMOS_2X2` GDS cell):

- **`nmos_2x2_xy`** (horizontal X–Y cut at $y = 0$, $0 \le x \le 10.15\text{ µm}$): Source → 2.0 µm PolySi Gate → Drain, providing the base 3D prism mesh, S/D junctions, LDD, and `source`/`gate`/`drain`/`body` contacts.
- **`nmos_2x2_zy`** (vertical Z–Y cut at mid-channel $x = 5.05\text{ µm}$, $0 \le z \le 2.4\text{ µm}$): Active channel ($0 \le z \le 1.0\text{ µm}$) → real SUPREM-IV **LOCOS bird's beak** + **`PFIELD` boron channel-stop implant** + **PolySi gate over LOCOS** ($1.0 \le z \le 2.4\text{ µm}$).
- **`nmos_2x2_sd_zy`** (vertical Z–Y cut through S/D diffusion at $x = 2.75\text{ µm}$, $0 \le z \le 2.4\text{ µm}$): S/D active region → LOCOS + `PFIELD` without poly.

## Running the Multi-Cut 3D Flow in the Open TCAD Workbench GUI

1. Open **Examples → UCB CMOS161 3D (2×2 µm NMOS, Poly over LOCOS)**.
2. Click **Devices** to select `nmos_2x2_xy` and `nmos_2x2_zy` (default selection), run `process.in` in SUPREM-IV, and export each cut's `silicide.str` to a 2D Genius `.tif` via **Process wizards → Assign contacts to checkpoint**.
3. Launch **Process wizards → Extrude 2D device to 3D…** (or **Electrical wizards → Extrude 2D device to 3D…**):
   - **2D device.tif:** select the `nmos_2x2_xy` `device.tif` and click **Auto-crop to gate**.
   - **Active width W:** `2.0` µm, **Isolation:** `None (uniform)` (since the LOCOS bird's beak comes directly from the Z–Y cut!) or `LOCOS field oxide`, **Body contact:** checked (bottom of silicon).
   - Under **Additional 2D Cuts**, click **`+ Add Cut…`**:
     - Pick the `nmos_2x2_zy` `.tif`
     - **Orientation:** `Z-Y (width cut)`
     - **Doping blend:** `max` (fuses the `PFIELD` channel-stop boron without double-counting the p-well)
     - **Carve Oxide (LOCOS / STI):** checked, **Auto-align Si top Y:** checked, **Origin shift:** `0.0`
     - (Optionally add `nmos_2x2_sd_zy` restricted to the S/D `X range`!)
   - Click **Preview 3D Structure** to inspect the fused 3D prism mesh, or **Create & Open 3D Deck** → **Run deck**.
4. Open the resulting `nmos_2x2_3d.vtu` in **Structure viewer** to explore **3D View** (`3D Cut X≤ / Y≥ / Z≤`, `Mirror Z=0`, `Fade Oxide`) and **2D Slice** (`Z cut`, `X cut`, `Y cut` + 1D line cuts).
