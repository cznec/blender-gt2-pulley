"""GT2 Pulley Generator for Blender 4.3.2+

Single-file add-on. Install via Edit > Preferences > Add-ons > Install...
Then use Add > Mesh > GT2 Pulley. Tweak parameters in the redo panel (F9).

Tooth profile: Gates 2GT (2 mm pitch, 0.254 mm PLD), 21-point polygon per
tooth from the droftarts / prizos OpenSCAD pulley library lineage.
"""

import bpy
import bmesh
import mathutils
from math import cos, sin, pi


bl_info = {
    "name": "GT2 Pulley Generator",
    "author": "cznec",
    "version": (1, 0, 0),
    "blender": (4, 3, 2),
    "location": "View3D > Add > Mesh > GT2 Pulley",
    "description": "Generate parametric GT2 timing-belt pulleys",
    "category": "Add Mesh",
}


GT2_PITCH = 2.0
GT2_PLD = 0.254  # pitch line differential - OR = PR - PLD

# One tooth groove profile in local (tangent, radial) coords.
# Y = 0 sits on the outer cylinder (OR); Y < 0 is depth into the pulley body.
# Source: droftarts/prizos parametric pulley OpenSCAD library.
GT2_PROFILE = [
    (-0.747183,  0.000000),
    (-0.647876, -0.037218),
    (-0.598311, -0.130528),
    (-0.578556, -0.238423),
    (-0.547158, -0.343077),
    (-0.504649, -0.443762),
    (-0.451556, -0.539330),
    (-0.358229, -0.636578),
    (-0.248400, -0.707101),
    (-0.127259, -0.750039),
    ( 0.000000, -0.799880),
    ( 0.127259, -0.750039),
    ( 0.248400, -0.707101),
    ( 0.358229, -0.636578),
    ( 0.451556, -0.539330),
    ( 0.504649, -0.443762),
    ( 0.547158, -0.343077),
    ( 0.578556, -0.238423),
    ( 0.598311, -0.130528),
    ( 0.647876, -0.037218),
    ( 0.747183,  0.000000),
]


def _pulley_radii(teeth):
    pitch_r = teeth * GT2_PITCH / (2.0 * pi)
    outer_r = pitch_r - GT2_PLD
    return pitch_r, outer_r


def _tooth_perimeter(teeth, outer_r):
    """Outer profile as a list of (angle, r) tuples, going CCW around the axis.

    Tangential offsets in GT2_PROFILE are converted to angular offsets via
    arc-length, so the tooth pitch on the OR circle is exactly GT2_PITCH.
    """
    points = []
    tooth_pitch_angle = 2.0 * pi / teeth
    for i in range(teeth):
        theta_center = i * tooth_pitch_angle
        for (px, py) in GT2_PROFILE:
            points.append((theta_center + px / outer_r, outer_r + py))
    return points


def _build_pulley_mesh_data(*, teeth, belt_width,
                            flange_top, flange_bottom,
                            flange_thickness, flange_overhang,
                            hub, hub_diameter, hub_height,
                            bore_diameter):
    """Construct (verts, faces) for the pulley body (without set-screw cuts).

    Strategy: lathe a 2D cross-section in (r, z) around the Z axis, with the
    outer radius modulated per angle by the GT2 tooth profile.
    """
    _, outer_r = _pulley_radii(teeth)
    perimeter = _tooth_perimeter(teeth, outer_r)
    N = len(perimeter)

    bore_r = bore_diameter / 2.0
    flange_r = outer_r + flange_overhang
    hub_r = hub_diameter / 2.0

    # Stack of (kind, z_top) layers from bottom to top.
    layers = []
    z_cur = 0.0
    if hub:
        layers.append(('hub', z_cur + hub_height))
        z_cur += hub_height
    if flange_bottom:
        layers.append(('flange', z_cur + flange_thickness))
        z_cur += flange_thickness
    layers.append(('tooth', z_cur + belt_width))
    z_cur += belt_width
    if flange_top:
        layers.append(('flange', z_cur + flange_thickness))
        z_cur += flange_thickness
    top_z = z_cur

    # Cross-section profile in (r-kind, z), CCW around the 2D polygon:
    # bore_bot -> bottom_cap -> up the outside -> top_cap -> bore_top -> (wraps to bore_bot)
    profile_seq = [('bore', 0.0), (layers[0][0], 0.0)]
    for idx, (kind, z_top) in enumerate(layers):
        profile_seq.append((kind, z_top))
        next_kind = layers[idx + 1][0] if idx + 1 < len(layers) else None
        if next_kind is not None and next_kind != kind:
            profile_seq.append((next_kind, z_top))
    profile_seq.append(('bore', top_z))
    K = len(profile_seq)

    def r_for(kind, angle_idx):
        if kind == 'bore':
            return bore_r
        if kind == 'hub':
            return hub_r
        if kind == 'flange':
            return flange_r
        if kind == 'tooth':
            return perimeter[angle_idx][1]
        raise ValueError(kind)

    verts = []
    for i in range(N):
        angle, _r = perimeter[i]
        ca, sa = cos(angle), sin(angle)
        for (kind, z) in profile_seq:
            r = r_for(kind, i)
            verts.append((r * ca, r * sa, z))

    faces = []
    for i in range(N):
        i_next = (i + 1) % N
        base_i = i * K
        base_n = i_next * K
        for k in range(K - 1):
            # Winding: CCW around cross-section + CCW around axis -> outward normals
            faces.append((base_i + k, base_n + k, base_n + k + 1, base_i + k + 1))
        # Close the bore wall: from top-bore (K-1) back to bottom-bore (0)
        faces.append((base_i + (K - 1), base_n + (K - 1), base_n + 0, base_i + 0))

    return verts, faces


def _make_setscrew_cutter(angle, setscrew_z, setscrew_diameter, cutter_length):
    """Build a horizontal cylinder cutter oriented radially at `angle`, at z=setscrew_z."""
    bm = bmesh.new()
    bmesh.ops.create_cone(
        bm, segments=24,
        radius1=setscrew_diameter / 2.0,
        radius2=setscrew_diameter / 2.0,
        depth=cutter_length,
        cap_ends=True, cap_tris=False,
    )
    # create_cone makes a cylinder along Z; rotate so axis is radial, then around Z, then lift in Z.
    rot_y = mathutils.Matrix.Rotation(pi / 2.0, 4, 'Y')
    rot_z = mathutils.Matrix.Rotation(angle, 4, 'Z')
    trans = mathutils.Matrix.Translation((0.0, 0.0, setscrew_z))
    bmesh.ops.transform(bm, matrix=trans @ rot_z @ rot_y, verts=bm.verts)

    mesh = bpy.data.meshes.new("gt2_setscrew_cutter")
    bm.to_mesh(mesh)
    bm.free()
    return mesh


def _cut_setscrews(context, obj, *, setscrew_count, setscrew_diameter,
                   setscrew_z, hub_diameter):
    if setscrew_count <= 0:
        return

    angles = [0.0] if setscrew_count == 1 else [0.0, pi / 2.0]
    cutter_length = max(hub_diameter * 2.0, 20.0)

    for angle in angles:
        cutter_mesh = _make_setscrew_cutter(angle, setscrew_z, setscrew_diameter, cutter_length)
        cutter_obj = bpy.data.objects.new("gt2_setscrew_cutter", cutter_mesh)
        context.collection.objects.link(cutter_obj)

        mod = obj.modifiers.new("gt2_setscrew", 'BOOLEAN')
        mod.operation = 'DIFFERENCE'
        mod.solver = 'EXACT'
        mod.object = cutter_obj

        with context.temp_override(object=obj, active_object=obj, selected_objects=[obj]):
            bpy.ops.object.modifier_apply(modifier=mod.name)

        bpy.data.objects.remove(cutter_obj, do_unlink=True)


def _create_object(context, name, verts, faces):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    mesh.update()

    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()

    mesh.validate()
    mesh.update()

    obj = bpy.data.objects.new(name, mesh)
    context.collection.objects.link(obj)
    context.view_layer.objects.active = obj
    obj.select_set(True)
    return obj


class GT2_OT_add_pulley(bpy.types.Operator):
    """Add a parametric GT2 timing-belt pulley mesh"""
    bl_idname = "mesh.gt2_pulley_add"
    bl_label = "GT2 Pulley"
    bl_options = {'REGISTER', 'UNDO'}

    # --- Main ---
    teeth: bpy.props.IntProperty(
        name="Teeth", default=20, min=8, max=200,
        description="Number of GT2 teeth",
    )
    belt_width: bpy.props.FloatProperty(
        name="Belt width", default=6.0, min=1.0, max=30.0,
        unit='LENGTH', subtype='DISTANCE',
        description="Width of the toothed section",
    )
    bore_diameter: bpy.props.FloatProperty(
        name="Bore diameter", default=5.0, min=1.0, max=30.0,
        unit='LENGTH', subtype='DISTANCE',
        description="Central shaft hole (5 mm = NEMA17, 8 mm = leadscrew)",
    )

    # --- Hub ---
    hub: bpy.props.BoolProperty(name="Hub", default=True)
    hub_diameter: bpy.props.FloatProperty(
        name="Hub diameter", default=12.0, min=4.0, max=60.0,
        unit='LENGTH', subtype='DISTANCE',
    )
    hub_height: bpy.props.FloatProperty(
        name="Hub height", default=6.0, min=0.5, max=30.0,
        unit='LENGTH', subtype='DISTANCE',
    )

    # --- Flanges ---
    flange_top: bpy.props.BoolProperty(name="Top flange", default=True)
    flange_bottom: bpy.props.BoolProperty(name="Bottom flange", default=True)
    flange_thickness: bpy.props.FloatProperty(
        name="Flange thickness", default=1.0, min=0.3, max=5.0,
        unit='LENGTH', subtype='DISTANCE',
    )
    flange_overhang: bpy.props.FloatProperty(
        name="Flange overhang", default=1.0, min=0.0, max=5.0,
        unit='LENGTH', subtype='DISTANCE',
        description="How far the flange extends beyond the tooth outer radius",
    )

    # --- Set screws (only meaningful with a hub) ---
    setscrew: bpy.props.BoolProperty(
        name="Set screws", default=True,
        description="Cut radial set-screw holes through the hub",
    )
    setscrew_count: bpy.props.IntProperty(
        name="Count", default=1, min=1, max=2,
        description="Number of set-screw holes (1 or 2 at 90 deg apart)",
    )
    setscrew_diameter: bpy.props.FloatProperty(
        name="Diameter", default=3.0, min=2.0, max=6.0,
        unit='LENGTH', subtype='DISTANCE',
        description="Set-screw hole diameter (M3 = 3.0 mm)",
    )
    setscrew_z: bpy.props.FloatProperty(
        name="Height", default=3.0, min=0.0, max=30.0,
        unit='LENGTH', subtype='DISTANCE',
        description="Height of set-screw center above the pulley base",
    )

    def draw(self, context):
        layout = self.layout

        col = layout.column(align=True)
        col.prop(self, "teeth")
        col.prop(self, "belt_width")
        col.prop(self, "bore_diameter")

        box = layout.box()
        box.prop(self, "hub")
        if self.hub:
            sub = box.column(align=True)
            sub.prop(self, "hub_diameter")
            sub.prop(self, "hub_height")

        box = layout.box()
        row = box.row(align=True)
        row.prop(self, "flange_bottom", text="Bottom")
        row.prop(self, "flange_top", text="Top")
        if self.flange_top or self.flange_bottom:
            sub = box.column(align=True)
            sub.prop(self, "flange_thickness")
            sub.prop(self, "flange_overhang")

        # Set screws require a hub - section hides entirely when hub is off
        if self.hub:
            box = layout.box()
            box.prop(self, "setscrew")
            if self.setscrew:
                sub = box.column(align=True)
                sub.prop(self, "setscrew_count")
                sub.prop(self, "setscrew_diameter")
                sub.prop(self, "setscrew_z")

    def _validate(self):
        _, outer_r = _pulley_radii(self.teeth)
        bore_r = self.bore_diameter / 2.0
        if bore_r >= outer_r - 0.4:
            self.report({'ERROR'},
                        f"Bore too large for {self.teeth} teeth "
                        f"(OR={outer_r:.2f}mm, bore={bore_r:.2f}mm)")
            return False
        if self.hub and bore_r >= self.hub_diameter / 2.0:
            self.report({'ERROR'}, "Bore diameter must be smaller than hub diameter")
            return False
        return True

    def execute(self, context):
        if not self._validate():
            return {'CANCELLED'}

        verts, faces = _build_pulley_mesh_data(
            teeth=self.teeth,
            belt_width=self.belt_width,
            flange_top=self.flange_top,
            flange_bottom=self.flange_bottom,
            flange_thickness=self.flange_thickness,
            flange_overhang=self.flange_overhang,
            hub=self.hub,
            hub_diameter=self.hub_diameter,
            hub_height=self.hub_height,
            bore_diameter=self.bore_diameter,
        )

        obj = _create_object(context, f"GT2_Pulley_{self.teeth}T", verts, faces)

        # Booleans run with both meshes at world origin - cut first, then move.
        # Set screws are tied to the hub: no hub -> no set-screw holes.
        if self.hub and self.setscrew:
            _cut_setscrews(
                context, obj,
                setscrew_count=self.setscrew_count,
                setscrew_diameter=self.setscrew_diameter,
                setscrew_z=self.setscrew_z,
                hub_diameter=self.hub_diameter,
            )

        obj.location = context.scene.cursor.location
        return {'FINISHED'}


def menu_func(self, context):
    self.layout.operator(GT2_OT_add_pulley.bl_idname,
                         text="GT2 Pulley", icon='MESH_CYLINDER')


def register():
    bpy.utils.register_class(GT2_OT_add_pulley)
    bpy.types.VIEW3D_MT_mesh_add.append(menu_func)


def unregister():
    bpy.types.VIEW3D_MT_mesh_add.remove(menu_func)
    bpy.utils.unregister_class(GT2_OT_add_pulley)


if __name__ == "__main__":
    register()
