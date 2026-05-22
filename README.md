# blender-gt2-pulley

Blender 4.3.2+ add-on that generates parametric **GT2 timing-belt pulleys** as
mesh objects. One operator under `Add > Mesh > GT2 Pulley`, all parameters
exposed in the redo panel (F9) - number of teeth, belt width, optional hub,
optional flanges, central bore, and radial set-screw holes.

The GT2 tooth profile is a 21-point polygon per tooth, matching the Gates 2GT
specification (2 mm pitch, 0.254 mm pitch-line differential) from the
[droftarts / prizos OpenSCAD pulley library](https://github.com/prizos/openscad/blob/master/Pulley_T-MXL-XL-HTD-GT2_N-tooth.scad).
Output dimensions match the standard GT2 sizes - e.g. 20-tooth OD = 12.22 mm,
16-tooth OD = 9.68 mm.

## Screenshots

**Add menu**

![Add > Mesh > GT2 Pulley](screenshots/preview-add-mesh.png)

**Redo panel (F9)**

![Redo panel with all parameters](screenshots/preview-f9.png)

## Installation

1. Download [`gt2_pulley.py`](gt2_pulley.py) (Right click → Save As, or clone the repo).
2. In Blender: **Edit → Preferences → Add-ons → Install...**
3. Select `gt2_pulley.py`.
4. Tick the checkbox to enable **"GT2 Pulley Generator"** in the Add Mesh category.

The add-on appears under **Add → Mesh → GT2 Pulley** in the 3D viewport.

## Usage

1. In the 3D viewport: **Add → Mesh → GT2 Pulley**.
2. A default 20-tooth pulley appears at the 3D cursor.
3. Press **F9** (or expand the bottom-left redo panel) to tweak parameters -
   the mesh regenerates immediately on each change.

## Parameters

| Group | Parameter | Default | Notes |
|---|---|---|---|
| **Main** | Teeth | 20 | 8–200 |
|  | Belt width | 6.0 mm | Height of the toothed section (6 / 9 / 10 mm common) |
|  | Bore diameter | 5.0 mm | 5 mm = NEMA 17 shaft, 8 mm = leadscrew |
| **Hub** | Hub | on | Cylindrical extension below the toothed section |
|  | Hub diameter | 12.0 mm | |
|  | Hub height | 6.0 mm | |
| **Flanges** | Bottom / Top | on / on | Belt-retaining lips, each toggled independently |
|  | Flange thickness | 1.0 mm | |
|  | Flange overhang | 1.0 mm | How far the flange extends beyond the tooth tip radius |
| **Set screws** | Set screws | on | Radial M3-style holes through the hub (requires Hub enabled) |
|  | Count | 1 | 1 or 2 holes (90° apart) |
|  | Diameter | 3.0 mm | M3 = 3.0 mm |
|  | Height | 3.0 mm | Centre height above the pulley base |

Set screws are only available when the hub is enabled; the section hides
automatically when the hub is turned off.

## How it works

The body is built directly as a manifold mesh (no boolean ops for the main
form) by lathing a 2-D cross-section in the *(r, z)* plane around the Z axis,
with the outer radius modulated per angle by the GT2 tooth profile. Set-screw
holes are then cut with a Boolean modifier using the **EXACT** solver, which
produces clean radial holes through the hub wall.

Tooth-pitch on the outer-radius circle is exactly 2 mm: tangent offsets in the
profile polygon are mapped to angles via arc length, so even low-tooth-count
pulleys keep correct pitch.

## License

MIT - do whatever you like, attribution appreciated.

## Credits

- Tooth profile data: [droftarts](https://www.thingiverse.com/thing:16627) /
  [prizos OpenSCAD pulley](https://github.com/prizos/openscad) - the de-facto
  community reference for parametric GT2 pulleys.
