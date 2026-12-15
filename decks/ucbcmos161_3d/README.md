# UCB CMOS161 3D — 2 µm × 2 µm NMOS (Poly over LOCOS)

Tier-1 3D TCAD example demonstrating **2D SUPREM-IV process simulation → 3D Genius `PRISM6_FVM` device simulation** on a **2 µm × 2 µm UCB CMOS161 NMOS** with:

- **Channel length $L = 2.0\text{ µm}$** from the calibrated UCB CMOS161 twin-well LOCOS flow (`nmos_2x2` / `NMOS_L2`).
- **Active width $W = 2.0\text{ µm}$** extruded with half-width symmetry ($0 \le z \le 1.0\text{ µm}$ active Silicon, $1.0 < z \le 1.4\text{ µm}$ LOCOS field oxide, 0.55 µm deep).
- **PolySi gate wrapping over LOCOS** ($0 \le z \le 1.4\text{ µm}$), with `drain` and `source` contacts confined to active Silicon ($z \le 1.0\text{ µm}$).
- **Bottom-of-silicon `body` contact** (no top-side body tap).

## Running in the Open TCAD Workbench GUI

1. Open **Examples → UCB CMOS161 3D (2×2 µm NMOS, Poly over LOCOS)**.
2. Run the 2D `process.in` deck (device `nmos_2x2`) and export the 2D Genius `device.tif` via **Process wizards → Assign contacts to checkpoint** (or open the pre-built 3D deck `genius/nmos_2x2_3d.inp` directly).
3. Launch **Process wizards → Extrude 2D device to 3D…** (or **Electrical wizards → Extrude 2D device to 3D…**):
   - **Active width W:** `2.0` µm
   - **Isolation:** `LOCOS field oxide` (depth `0.55` µm, field width `0.40` µm, corner `dz = 0.025` µm)
   - **Body contact:** checked (bottom of silicon)
   - Click **Preview 3D Structure** to inspect the 3D prism mesh, or **Create & Open 3D Deck** → **Run deck**.
4. Open the resulting `nmos_2x2_3d.vtu` in **Structure viewer** to explore both **3D View** (interactive orbit + `3D Cut X≤ / Y≥ / Z≤` cutaway + `Mirror Z=0` + `Fade Oxide`) and **2D Slice** (`Z cut (X–Y)`, `X cut (Z–Y)`, `Y cut (X–Z)` + 1D line cuts).
