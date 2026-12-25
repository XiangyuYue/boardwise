import json, math, collections
from pathlib import Path

def iter_records_text(txt):
    for raw in txt.splitlines():
        if "||" not in raw: continue
        a, b = raw.split("||", 1)
        if b.endswith("|"): b = b[:-1]
        yield json.loads(a), (json.loads(b) if b.strip() else {})

def rot_xy(px, py, deg):
    deg %= 360
    if deg == 0: return px, py
    if deg == 90: return -py, px
    if deg == 180: return -px, -py
    if deg == 270: return py, -px
    a = math.radians(deg)
    return px*math.cos(a)-py*math.sin(a), px*math.sin(a)+py*math.cos(a)

def pt_seg_dist(pt, s):
    x,y=pt; x1,y1,x2,y2=s
    dx,dy=x2-x1,y2-y1
    l2=dx*dx+dy*dy
    if l2==0: return math.hypot(x-x1,y-y1)
    t=max(0.0,min(1.0,((x-x1)*dx+(y-y1)*dy)/l2))
    return math.hypot(x-(x1+t*dx), y-(y1+t*dy))

p = Path(".tmp_ref_calib/runs/ldo/pages_erc/sch/Schematic1/P1.esch2")
docs=[]; cur=None
for m,pay in iter_records_text(p.read_text(encoding="utf-8")):
    if m.get("type")=="DOCHEAD":
        cur={"uuid":pay.get("uuid"),"docType":pay.get("docType"),"recs":[]}; docs.append(cur)
    elif cur is not None:
        cur["recs"].append((m,pay))
by_uuid={d["uuid"]:d for d in docs}
page=[d for d in docs if d["docType"]=="SCH_PAGE"][0]
recs=page["recs"]
attrs=collections.defaultdict(dict)
for m,pay in recs:
    if m.get("type")=="ATTR" and pay.get("parentId"):
        attrs[pay["parentId"]][pay.get("key")]=pay

lines=[]
wsegs=collections.defaultdict(list)
for m,pay in recs:
    if m.get("type")=="LINE":
        s=(pay["startX"],-pay["startY"],pay["endX"],-pay["endY"])
        lines.append((m["id"],pay.get("lineGroup"),s,pay))
        wsegs[pay.get("lineGroup")].append(s)

print("line sample keys:", list(lines[0][3].keys()) if lines else None)
for m,pay in recs:
    if m.get("type")!="COMPONENT": continue
    cid=m["id"]; aa=attrs[cid]
    ref=(aa.get("Designator") or {}).get("value")
    if ref!="U1": continue
    suuid=(aa.get("Symbol") or {}).get("value")
    sdoc=by_uuid.get(suuid)
    print("U1 suuid in by_uuid:", sdoc is not None, "cx,cy,rot,mir:", pay.get("x"),pay.get("y"),pay.get("rotation"),pay.get("isMirror"), "comp attrs keys:", list(pay.get("attrs",{}).keys()))
    sattrs=collections.defaultdict(dict)
    for sm,sp in sdoc["recs"]:
        if sm.get("type")=="ATTR" and sp.get("parentId"): sattrs[sp["parentId"]][sp.get("key")]=sp
    cnt=0
    for sm,sp in sdoc["recs"]:
        if sm.get("type")!="PIN": continue
        sa=sattrs[sm["id"]]
        num=(sa.get("Pin Number") or {}).get("value")
        px,py=sp["x"],sp["y"]; L=sp.get("length") or 0; pr=sp.get("rotation") or 0
        cx,cy_s=float(pay["x"]),float(pay["y"]); crot=pay.get("rotation") or 0; mir=bool(pay.get("isMirror"))
        ddx,ddy=rot_xy(px,py,crot)
        if mir: ddx=-ddx
        ax,ay= cx+ddx, -(cy_s+ddy)
        # outward dir
        th=math.radians(pr)
        ux_s,uy_s=-math.cos(th),math.sin(th)
        vx,vy=rot_xy(ux_s,uy_s,crot)
        if mir: vx=-vx
        vx2,vy2=-vx,-uy_s # placeholder
        # inner base = tip - outward*L in canvas: outward canvas = (vx, -vy)
        inw_x, inw_y = -vx, vy
        base=(ax+inw_x*L, ay+inw_y*L)
        d_a=min(pt_seg_dist((ax,ay),s) for s in lines_seg) if False else min(pt_seg_dist((ax,ay),s) for _,_,s,_ in lines)
        d_b=min(pt_seg_dist(base,s) for _,_,s,_ in lines)
        if cnt<12: print(f"pin {num}: len={L} prot={pr} xy_canvas=({ax},{ay}) d_seg={d_a:.2f} base={ (round(base[0],2),round(base[1],2)) } d_base={d_b:.2f} rawpin={ {k:sp.get(k) for k in ('x','y','length','rotation','partId')} }")
        cnt+=1
    break

# visible NET attrs anchor distance to wire group
dists=[]
for m,pay in recs:
    if m.get("type")=="ATTR" and pay.get("key")=="NET" and pay.get("valueVisible") is True and pay.get("x") is not None:
        wid=pay.get("parentId")
        pt=(float(pay["x"]), -float(pay["y"]))
        ds=[pt_seg_dist(pt,s) for s in wsegs.get(wid,[])]
        dists.append((pay.get("value"), wid, round(min(ds) if ds else -1,3), pay.get("rotation")))
print("visible NET count:", len(dists), "sample:", dists[:15])
print("max min-dist:", max(d[2] for d in dists) if dists else None)
# check LINE keys for any junction/wire type fields
print("LINE sample pay:", {k:v for k,v in lines[0][3].items() if v not in (None,False,"")} if lines else None)
# list non-LINE wire types?
types=collections.Counter(m.get("type") for m,_ in recs)
print("page types:", dict(types))
