import bpy, sys, math
exec(open("/home/claude/armour1/common.py").read().split("def setup():")[0])
exec("def render(" + open("/home/claude/armour1/common.py").read().split("def render(", 1)[1])
bpy.ops.extensions.package_install_files(filepath="/home/claude/work/v054/tw_unit_bridge-0.5.7.zip", repo="user_default", enable_on_install=True)
bpy.ops.wm.open_mainfile(filepath="/home/claude/leopard/leopard_guard.blend")
ob = bpy.data.objects
for o in ob:
    if o.type == "MESH" and (o.get("tw_ca_reference") or o.name == "ca_kilt"): o.hide_render = True
sets = {1: ("headcloth", "leopard_pelt"), 2: ("wig_diadem", "scale_and_collar")}
for k, (h, a) in sets.items():
    other = sets[3 - k]
    for n in other: ob[n].hide_render = True
    for n in (h, a): ob[n].hide_render = False
    for az in (0, 50, 180):
        render(f"/tmp/leo_{k}_{az}.png", az=az, z=1.15, dist=3.0, res=(520, 860))
    render(f"/tmp/leo_{k}_close.png", az=-35, z=1.35, dist=1.3, res=(700, 700)); render(f"/tmp/leo_{k}_side.png", az=-95, z=1.2, dist=1.6, res=(600, 700))
