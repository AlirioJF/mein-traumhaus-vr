# V13: aislamiento extra en muros altos (32 -> 42 cm, cara interior fija) y grifo sobrante fuera. Autonomo: ejecutar sobre V12 abierta.
import bpy,math
from mathutils import Vector
O=bpy.data.objects; T0,T1=.32,.42
def cara_ext(p,d,name):
    dg=bpy.context.evaluated_depsgraph_get(); q=Vector(p); d=Vector(d); h=[]
    for _ in range(12):
        ok,l,_n,_i,o,_m=bpy.context.scene.ray_cast(dg,q,d)
        if not ok: break
        if o.name==name: h.append((l-Vector(p)).length)
        q=l+d*.003
    return h[0],h[1]
for n,p,d in (('PA_Muro_Organico',(3,3,5.2),(0,1,0)),('V9N_PA_Muro_Organico',(-8,4,5.2),(-1,0,0))):
    m=O[n].modifiers['Espesor']; a0=cara_ext(p,d,n)
    if abs(m.thickness-T0)>1e-3: print('ya aplicado',n); continue
    m.thickness=T1; m.offset=(T1-T0)/T1; bpy.context.view_layer.update(); a1=cara_ext(p,d,n)
    if abs(a1[0]-a0[0])>.02: m.offset=-m.offset; bpy.context.view_layer.update(); a1=cara_ext(p,d,n)
    print(n,a0,a1)
o=O['V12_Muro_Norte_Centro']; mw=o.matrix_world; im=mw.inverted(); R=[]
for v in o.data.vertices:
    w=mw@v.co; R.append(math.hypot(w.x,w.y+14))
if not o.get('v13'):
    mid={}
    for v,r in zip(o.data.vertices,R):
        w=mw@v.co; k=round(math.atan2(w.x,w.y+14),3); mid.setdefault(k,[]).append(r)
    for v,r in zip(o.data.vertices,R):
        w=mw@v.co; k=round(math.atan2(w.x,w.y+14),3); L=[x for kk,l in mid.items() if abs(kk-k)<.03 for x in l]
        if r>(max(L)+min(L))/2: s=(r+.10)/r; v.co=im@Vector((w.x*s,(w.y+14)*s-14,w.z))
    o['v13']=1; o.data.update()
ret=bpy.data.collections.get('V13_Retirado') or bpy.data.collections.new('V13_Retirado')
if ret.name not in bpy.context.scene.collection.children: bpy.context.scene.collection.children.link(ret)
for n in('Bano_Lavabo_2_Grifo_Cano','Bano_Lavabo_2_Grifo_Columna','Bano_Lavabo_2_Desague'):
    k=O.get(n)
    if k:
        for c in list(k.users_collection): c.objects.unlink(k)
        ret.objects.link(k); k.hide_render=True
def lc(r):
    for c in r.children:
        if c.collection==ret: return c
        x=lc(c)
        if x: return x
lc(bpy.context.view_layer.layer_collection).exclude=True
print('V13 OK')
