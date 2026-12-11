"""Wave 84 master release verification using the admitted Wave 71 native reference geometry.
Copyright (c) 2026 Timothy Charles Holborn
CC BY-NC-ND 4.0 https://creativecommons.org/licenses/by-nc-nd/4.0/
"""
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from math import sin, cos, pi, sqrt, exp, dist, acos, degrees
from pathlib import Path
from struct import unpack_from, iter_unpack
from importlib.util import spec_from_file_location, module_from_spec
import io
import json
import os
import re
import subprocess
import sys
sys.dont_write_bytecode=True


def sha(path):
    with Path(path).open("rb") as stream:
        from hashlib import file_digest
        return file_digest(stream,"sha256").hexdigest()

def native(args, log, check=True):
    if sha(SYNTH) != SYNTH_SHA:
        raise RuntimeError("Pinned Synth executable digest changed")
    env = dict(os.environ,SYNTH_INPUT_ROOT=r"C:\github",SYNTH_OUTPUT_ROOT=str(HERE))
    result = subprocess.run([str(SYNTH),*map(str,args)],cwd=HERE,env=env,
                            capture_output=True,encoding="utf-8",timeout=2400)
    log.write_text(result.stdout+"\n"+result.stderr,encoding="utf-8")
    if check and result.returncode:
        raise RuntimeError(f"Pinned Synth failed ({result.returncode}), see {log}")
    return result

def invoke(name, operation, args):
    return f'let {name} = capability.invoke("hypermedia.{operation}", {args});'

def source(blocks, resources, inputs=()):
    files=[f'{{key:"{filename}",resource:{resource}}}' for filename,resource in resources.items()]
    files += [f'{{key:"{name}",kind:"{kind}",input:"{name}"}}' for name,kind in inputs]
    return "\n".join([*blocks,"let mut asset = {files:["+",\n".join(files)+"]};",""])

def preflight(vibe):
    denied = r'boolean_3d"\s*,\s*\{[^}]*op\s*:\s*"union"|seal_leaf_assembly_10d|compile_vertebrate_anatomy_10d|import_mesh|fovea_cutter|scale\s*:\s*\[\s*-\d'
    if re.search(denied,vibe):
        raise RuntimeError("Generated Vibe contains a forbidden operation")

def execute_vibe(folder,vibe,out,inputs=()):
    folder.mkdir(parents=True,exist_ok=True)
    preflight(vibe)
    file=folder/"source.vibe"
    if file.exists() and file.read_text(encoding="utf-8") != vibe:
        raise RuntimeError(f"Retain existing source and use a new run: {file}")
    if (folder/out).exists():
        if not (folder/"export").is_dir():
            raise RuntimeError(f"Existing native bundle lacks its export: {folder/out}")
        return
    file.write_text(vibe,encoding="utf-8")
    args=["produce","--profile","files","--quality-profile","production16","--source",file]
    for key,kind,path in inputs:
        args.extend(["--input",key,kind,path])
    native([*args,"--out",folder/out,"--export-dir",folder/"export"],folder/"produce.log")

def inspect_leaf(path):
    raw = path.read_bytes()
    if raw[:6] != b"10d\0\2\0":
        raise RuntimeError(f"Expected v2 10D: {path}")
    table, count = unpack_from("<II", raw, 56)
    sections = {}
    for row in range(table, table + count*24, 24):
        offset, length = unpack_from("<II", raw, row+4)
        sections[raw[row]] = raw[offset:offset+length]
    identity = sections[15]
    typed = {unpack_from("<H", identity, row+8)[0]
             for row in range(112, len(identity), 48)}
    mesh = sections[1]
    flags, vertices, triangles = unpack_from("<HxxII", mesh)
    end = 40 + 6*vertices
    points = list(iter_unpack("<HHH", mesh[40:end]))
    faces = [tuple(points[index] for index in tri)
             for tri in iter_unpack("<HHH" if flags & 1 else "<III", mesh[end:])]
    edges = Counter()
    directed = Counter()
    incident = defaultdict(list)
    for index, (a, b, c) in enumerate(faces):
        for vertex in (a, b, c):
            incident[vertex].append(index)
        for edge in ((a,b), (b,c), (c,a)):
            edges[tuple(sorted(edge))] += 1
            directed[edge] += 1
    pending = set(range(len(faces)))
    shells = []
    while pending:
        active = [pending.pop()]
        six_volume = 0
        size = 0
        while active:
            i = active.pop()
            a, b, c = faces[i]
            size += 1
            six_volume += (a[0]*(b[1]*c[2]-b[2]*c[1])
                           - a[1]*(b[0]*c[2]-b[2]*c[0])
                           + a[2]*(b[0]*c[1]-b[1]*c[0]))
            for point in (a, b, c):
                for neighbor in incident[point]:
                    if neighbor in pending:
                        pending.remove(neighbor)
                        active.append(neighbor)
        shells.append({"triangles": size, "signedSixVolumeQuantized": six_volume})
    return {
        "meshTriangles": triangles, "meshVertices": vertices,
        "coordinateWeldedVertices": len(set(points)), "coordinateWeldedEdges": len(edges),
        "coordinateWeldedEulerCharacteristic": len(set(points))-len(edges)+triangles,
        "hasHolo": 0x306 in typed, "hasSdfb": 0x307 in typed and 0x18 in sections,
        "hasCbld": 0x305 in typed, "hasSkl2": 0x10 in sections, "hasAref": 0x301 in typed,
        "boundaryEdges": sum(n == 1 for n in edges.values()),
        "nonmanifoldEdges": sum(n > 2 for n in edges.values()),
        "unbalancedEdges": sum(directed[a,b] != directed[b,a] for a,b in edges),
        "degenerateFaces": sum(len(set(face)) < 3 for face in faces),
        "shells": sorted(shells, key=lambda shell: abs(shell["signedSixVolumeQuantized"]), reverse=True),
    }

def save(path, data):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps({**RIGHTS,**data},indent=2)+"\n",encoding="utf-8")

def sha_mesh(path):
    raw=path.read_bytes()
    table,count=unpack_from("<II",raw,56)
    for row in range(table,table+count*24,24):
        if raw[row]==1:
            offset,length=unpack_from("<II",raw,row+4)
            return sha256(raw[offset:offset+length]).hexdigest()
    raise RuntimeError(f"No inline mesh in {path}")

def decode_geometry(path):
    raw=path.read_bytes()
    table,count=unpack_from("<II",raw,56)
    entry=next(row for row in range(table,table+count*24,24) if raw[row]==1)
    offset,length=unpack_from("<II",raw,entry+4)
    mesh=raw[offset:offset+length]
    flags,_,nv,nt,*bounds=unpack_from("<HHII6f",mesh)
    end=40+nv*6
    coords=[tuple(lo+(hi-lo)*k/65535 for lo,hi,k in zip(bounds[:3],bounds[3:],vertex))
            for vertex in iter_unpack("<HHH",mesh[40:end])]
    faces=list(iter_unpack("<HHH" if flags&1 else "<III",mesh[end:]))
    if len(faces)!=nt:
        raise RuntimeError(f"Unexpected section mesh layout for {path}")
    return coords,faces

def section_contours(mesh, plane):
    points, faces = mesh
    distances=[sum(a*b for a,b in zip(p,plane))+plane[3] for p in points]
    pivot=max(range(3),key=lambda i:abs(plane[i]))
    u,v=[i for i in range(3) if i != pivot]
    links=defaultdict(set)
    for a,b,c in faces:
        cross=[]
        for i,j in ((a,b),(b,c),(c,a)):
            di,dj=distances[i],distances[j]
            if (di < 0)==(dj < 0):
                continue
            t=di/(di-dj)
            cross.append(tuple(round(points[i][k]+t*(points[j][k]-points[i][k]),8) for k in (u,v)))
        if len(cross)==2 and cross[0] != cross[1]:
            a,b=cross
            links[a].add(b)
            links[b].add(a)
    if any(len(adj)!=2 for adj in links.values()):
        raise ValueError("Non-closed section intersection")
    unseen=set(links)
    rings=[]
    while unseen:
        first=unseen.pop()
        ring=[first]
        prev,current=first,min(links[first])
        while current != first:
            unseen.remove(current)
            ring.append(current)
            prev,current=current,next(p for p in links[current] if p!=prev)
        rings.append(ring)
    def inside(point, ring):
        x,y=point
        return sum((a[1]>y)!=(b[1]>y) and x<(b[0]-a[0])*(y-a[1])/(b[1]-a[1])+a[0]
                   for a,b in zip(ring,ring[1:]+ring[:1]))%2
    results=[]
    for ring in rings:
        nested=sum(inside(ring[0],other) for other in rings if other is not ring)%2==1
        area=abs(sum(a[0]*b[1]-b[0]*a[1] for a,b in zip(ring,ring[1:]+ring[:1])))/(2*abs(plane[pivot]))
        mins=[min(p[k] for p in ring) for k in range(2)]
        maxs=[max(p[k] for p in ring) for k in range(2)]
        results.append(dict(enclosedPositiveContour=nested,areaM2=area,
                            axes=[u,v],boundsM=[mins,maxs],vertices=len(ring)))
    return sorted(results,key=lambda row:-row["areaM2"])

def pin(path):
    return {"path":path.resolve().as_posix(),"sha256":sha(path),"bytes":path.stat().st_size}

def write_doc(run, name, content):
    path=run/name
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(content,encoding="utf-8")

def read_cbor(stream):
    # QBDL v1 writes a definite-length CBOR footer.
    def take(count):
        data = stream.read(count)
        if len(data) != count:
            raise ValueError("Truncated CBOR footer")
        return data

    header = take(1)[0]
    kind, extra = divmod(header, 32)
    if extra >= 28:
        raise ValueError("Unsupported CBOR header")
    value = extra if extra < 24 else int.from_bytes(take(1 << (extra - 24)), "big")
    if kind == 0:
        return value
    if kind == 1:
        return -1 - value
    if kind == 2:
        return take(value)
    if kind == 3:
        return take(value).decode("utf-8")
    if kind == 4:
        return [read_cbor(stream) for _ in range(value)]
    if kind == 5:
        return {read_cbor(stream): read_cbor(stream) for _ in range(value)}
    if kind == 7 and extra in (20, 21, 22):
        return {20: False, 21: True, 22: None}[extra]
    raise ValueError("Unsupported CBOR type in package index")

def verify_hmc_members(bundle, export, names):
    """Verify native bundle contents against their indexed and exported bytes."""
    verified = {}
    with bundle.open("rb") as stream:
        header = stream.read(64)
        version, flags, count, start, size, total = unpack_from("<HHIQQQ", header, 4)
        if header[:4] != b"QBDL" or version != 1 or total != bundle.stat().st_size or start+size != total:
            raise RuntimeError(f"Invalid QBDL bundle structure: {bundle}")
        stream.seek(start)
        index = io.BytesIO(stream.read(size))
        rows = read_cbor(index)
        entries = {row["key"]:row for row in rows}
        if count != len(entries) or index.tell() != size:
            raise RuntimeError(f"Invalid QBDL member index: {bundle}")
        for name in names:
            key = "outputs/" + name
            row = entries[key]
            offset,length = row["offset"],row["length"]
            if offset < 64 or offset%(4096 if flags & 1 else 64) or offset+length > start:
                raise RuntimeError(f"Invalid QBDL member extent: {key}")
            stream.seek(offset)
            data = stream.read(length)
            digest = sha256(data).hexdigest()
            if digest != bytes(row["sha256"]).hex() or digest != sha(export/name):
                raise RuntimeError(f"QBDL member digest mismatch: {key}")
            verified[key] = digest
    return verified

def vibe_data(obj):
    return re.sub(r'"([A-Za-z_][A-Za-z_0-9]*)":', r'\1:', json.dumps(obj,separators=(",",":")))

def sq(value):
    return json.dumps(value,ensure_ascii=False)

def claim(iri, predicate, obj):
    return f"<{iri}> {predicate} {obj} .\n"

def q_hash(iri):
    value=0xcbf29ce484222325
    for char in iri.encode("utf-8"):
        value=((value^char)*0x100000001b3)&0xffffffffffffffff
    return value&0x0fffffffffffffff

def decode_field(field):
    from itertools import product
    from functools import lru_cache
    raw=field.read_bytes()
    version,encoding,count=unpack_from("<HBxI",raw,4)
    if raw[:4]!=b"SDFB" or version not in (2,3) or encoding!=1:
        raise ValueError("Unrecognized native sparse signed field")
    origin=unpack_from("<3f",raw,12)
    basis=unpack_from("<3f",raw,24)
    scale=unpack_from("<f",raw,36)[0]
    stride=(len(raw)-64)//count
    bricks={}
    for byte in range(64,len(raw),stride):
        x,y,z,level=unpack_from("<IIIB",raw,byte)
        bricks[(level,x,y,z)]=byte+64
    top=max(row[0] for row in bricks)
    shape=tuple((n*8-1)*2**top+1 for n in unpack_from("<3I",raw,40))
    spacing=tuple(d/2**top for d in basis)
    @lru_cache(maxsize=180000)
    def sdf(index,level=top):
        x,y,z=index
        key=(level,x//8,y//8,z//8)
        if key in bricks:
            return unpack_from("<h",raw,bricks[key]+2*(x%8+8*(y%8)+64*(z%8)))[0]*scale
        if level==0:
            return 32767*scale
        axes=[[(v//2,1.)] if not v%2 else [(v//2,.5),(v//2+1,.5)] for v in index]
        return sum(wx*wy*wz*sdf((i,j,k),level-1) for (i,wx),(j,wy),(k,wz) in product(*axes))
    def metres(p):
        return tuple(o+i*d for i,o,d in zip(p,origin,spacing))
    def index(p):
        return tuple(max(0,min(n-1,round((w-o)/d))) for w,o,d,n in zip(p,origin,spacing,shape))
    return shape, spacing, sdf, metres, index

def flood_14(start, shape, signed, metres, permitted=lambda p:True, target=None):
    from collections import deque
    from itertools import product
    if signed(start)<=0:
        raise RuntimeError(f"Signed flood seed is not positive: {metres(start)}")
    axial=[tuple(sign*j for j in edge) for edge in product((0,1),repeat=3) if any(edge) for sign in (-1,1)]
    queued=deque((start,)); prev={start:None}
    boundary=False
    while queued:
        point=queued.popleft()
        boundary|=any(i in (0,n-1) for i,n in zip(point,shape))
        if point==target:
            path=[point]
            while prev[path[-1]] is not None:
                path.append(prev[path[-1]])
            return dict(reachedTarget=True,visited=len(prev),pathM=[metres(p) for p in path[::-1]])
        for edge in axial:
            candidate=tuple(i+d for i,d in zip(point,edge))
            if (candidate not in prev and all(0<=i<n for i,n in zip(candidate,shape))
                    and permitted(metres(candidate)) and signed(candidate)>0):
                prev[candidate]=point
                queued.append(candidate)
    pts=[metres(p) for p in prev]
    extrema=[tuple(f(p[c] for p in pts) for c in range(3)) for f in (min,max)]
    return dict(reachedTarget=False,visited=len(prev),boundaryEscape=boundary,boundsM=extrema)

def bind(run, pairs):
    bindings=[]
    for key,kind,path in pairs:
        alias=f"bound-{len(bindings)}"+Path(key).suffix
        bindings.append((key,kind,alias,path))
    blocks=HEADER.copy()
    files=[f'{{key:{sq(key)},kind:{sq(kind)},input:{sq(alias)}}}' for key,kind,alias,_ in bindings]
    vibe="\n".join([*blocks, "let mut asset = {files:["+",\n".join(files)+"]};",""])
    execute_vibe(run,vibe,SLUG+".hmc",[(a,k,p) for _,k,a,p in bindings])
    return [row[0] for row in bindings]

HERE=Path(__file__).resolve().parent
REPO=Path('C:/github/anatomy')
WORK=REPO/'working/medical-atlas'
DISPATCH=WORK/'production-wave-84-dispatch'
BASELINE=WORK/'production-wave-83'
SYNTH=Path('C:/github/synth/target-prod/debug/synth.exe')
SYNTH_SHA='8f482ddbda9bf10644d927b88e6f6a25159f6f4ace2f8bcd087a06382a177e04'
SLUG='x03-clinical-grade-human-anatomy-atlas-one-hundred-five-job-master-release-verification-envelope-skl2'
ASSET='urn:qualia:anatomy:medical-atlas:release:master:'+SLUG+':r6'
JOB='ATLAS-RELEASE'
PRODUCER='w84-p4-atlas-release-master-envelope'
WALL=ASSET+'#master-reference-somatic-wall'
NEUTRAL=ASSET+'#unassigned-mixed-compartment-control'
CAVITIES={
 'cranial':ASSET+'#master-release-cranial-neural-lumen',
 'thoracic':ASSET+'#master-release-thoracic-pleuropericardial-lumen',
 'pelvic':ASSET+'#master-release-abdominopelvic-peritoneal-lumen',
}
SEEDS={'cranial':(0.,1.625,-.012),'thoracic':(.02,1.265,.018),'pelvic':(.001,1.010,.010)}
SECTIONS={
 'midsagittal-master-atlas-datum-oblique-cranial':('cranial',(0.9015230574682737,0.4327310675847713,0.,-.7088134887038554)),
 'coronal-master-coelomic-envelope-oblique-thoracic':('thoracic',(6/sqrt(118),1/sqrt(118),9/sqrt(118),-.21273)),
 'axial-master-pelvic-thoracic-gate':('pelvic',(0.,1.,0.,-.985)),
}
CONTROLS={
 'midsagittal-master-atlas-datum':('neutral',(1.,0.,0.,0.)),
 'coronal-master-coelomic-envelope':('neutral',(0.,0.,1.,0.)),
}
COMPANIONS=dict(zip(CONTROLS,SECTIONS))
RIGHTS={'copyright':'Copyright (c) 2026 Timothy Charles Holborn','license':'CC BY-NC-ND 4.0','licenseUrl':'https://creativecommons.org/licenses/by-nc-nd/4.0/'}
HEADER=['// '+RIGHTS['copyright'],'// '+RIGHTS['license']+' '+RIGHTS['licenseUrl'],'requires [capability("capability.invoke")];']
PRIOR=Path('C:/github/synth/production/anatomy-wave62/adult-male-frame-r1/canonical/native-construction.vibe')
PRIOR_W67=Path('C:/github/synth/production/anatomy-wave67/adult-frames-crosswalk-r2/canonical')
NS='https://schema.qualiadb.org/medical-atlas#'
MEMBER='outputs/'+SLUG+'.10d'
NOTICE="# "+RIGHTS['copyright']+"\n# "+RIGHTS['license']+" "+RIGHTS['licenseUrl']+"\n"

def body_geometry():
    rows=[]
    for line in PRIOR.read_text(encoding="utf-8-sig").splitlines():
        if line.startswith("let sealed_neural"):
            break
        rows.append(line)
    if not any(line.startswith("let wall_mesh") for line in rows):
        raise RuntimeError("Historical complete native construction is absent")
    return rows

def rig_entries():
    rows=[(ASSET,None),(ASSET+'#whole-reference-metre-frame',0),(ASSET+'#cranial-registration',1),
          (ASSET+'#thoracic-registration',1),(ASSET+'#pelvic-registration',1),
          (CAVITIES['cranial'],2),(CAVITIES['thoracic'],3),(CAVITIES['pelvic'],4),(ASSET+'#master-index-address',0)]
    return [dict(iri=iri,swing_twist_rad=[0,0,0,0],**({'parent':parent} if parent is not None else {})) for iri,parent in rows]

def leaf(scope):
    return HERE/("seal-thoracic-full56" if scope=="thoracic" else "seal-"+scope)/"export"/(scope+"-section-source.10d")

GOLD=Path('C:/github/synth/production/anatomy-wave81/atlas-release-master-envelope-r5')
def seal(scope):
    directory="seal-thoracic-full56" if scope=="thoracic" else "seal-"+scope
    authored=(GOLD/directory/"source.vibe").read_text(encoding="utf-8-sig")
    original=ASSET.removesuffix(":r6")+":r5"
    if original not in authored:
        raise ValueError(f"Historical source identity is absent in {scope}")
    execute_vibe(HERE/directory,authored.replace(original,ASSET),scope+".hmc")

if __name__=="__main__" and sys.argv[1]=="seal":
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(seal,(*CAVITIES,"neutral")))

PROJECTION=DISPATCH/"target-index-inventory.json"
ROSTER=DISPATCH/"wave-roster.json"
ACTIVE=BASELINE/"active-release.json"
Q42_SOURCE=BASELINE/"queue.q42"
JOB_BASE='urn:qualia:anatomy:medical-atlas:job:'

def rows_from_projection():
    inventory=json.loads(PROJECTION.read_bytes())["jobs"]
    previous={row["job"]:row for row in json.loads(ACTIVE.read_bytes())["jobs"]}
    fixed={row["job"]:row for row in json.loads(ROSTER.read_bytes())["rows"]}
    current={}
    for row in inventory:
        job=row["job"]
        stem,rev=row["assetId"].split(":")[-2:]
        if job in current or not re.fullmatch(r"[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*",stem) or not re.fullmatch(r"r[0-9]+",rev):
            raise ValueError(f"Invalid master identity {job}")
        if row["jobUri"]!=JOB_BASE+job:
            raise ValueError(f"Noncanonical job identity {job}")
        if row["assetId"]!=(fixed[job] if job in fixed else previous[job])["assetId"]:
            raise ValueError(f"Planned identity differs from authoritative inventory {job}")
        current[job]={**row,"memberKey":"outputs/"+stem+".10d"}
    if set(current)!=set(previous) or fixed[JOB]["assetId"]!=ASSET or set(fixed[JOB]["targets"])!=set(CAVITIES.values()):
        raise ValueError("Final planned identity roster differs from the predecessor or master target contract")
    validate_bindings([dict(row) for row in current.values()],current)
    return current,previous,fixed

def validate_bindings(rows,projected):
    keys=set()
    iris=set()
    for row in rows:
        job=row["job"]
        if job in keys or job not in projected:
            raise ValueError("Duplicate or unrecognized job")
        keys.add(job)
        item=projected[job]
        if any(row[k]!=item[k] for k in ("jobUri","assetId","memberKey")):
            raise ValueError("Asset or member key is outside exact projection")
        iris.add(row["assetId"])
    if len(keys)!=105 or len(iris)!=105 or keys!=set(projected):
        raise ValueError("Incomplete or non-distinct release projection")
    if next(row for row in rows if row["job"]==JOB)["assetId"]!=ASSET:
        raise ValueError("Master self identity differs")
    return True

def projection_tests(records):
    rows=[dict(row,job=key) for key,row in records.items()]
    assert validate_bindings(rows,records)
    altered=[{**rows[0],"memberKey":"outputs/incorrect-filename.10d"},*rows[1:]]
    wrong_asset=[{**rows[0],"assetId":rows[1]["assetId"]},*rows[1:]]
    mistakes={"missing":rows[1:],"duplicate":rows+[rows[0]],"wrong-member-key":altered,"wrong-asset":wrong_asset,
              "unknown-job":[{**rows[0],"job":"X03-UNADMITTED-CONTROL"},*rows[1:]]}
    passed={}
    for name,mutant in mistakes.items():
        try:
            validate_bindings(mutant,records)
        except ValueError as exc:
            passed[name]=str(exc)
        else:
            raise RuntimeError(f"Release index negative accepted: {name}")
    if any("sha256" in row for row in rows):
        raise RuntimeError("Projected identities must avoid tying native index bytes to a final digest cycle")
    return passed

def cuts():
    blocks=HEADER.copy()
    resources={}
    for name,(scope,plane) in {**SECTIONS,**CONTROLS}.items():
        variable=name.replace("-","_")
        blocks.append(invoke(variable,"manifold.configure_interactive_cutaway",
                      "{source:"+sq(scope+".10d")+",plane_abcd:"+json.dumps(plane)+"}"))
        key=("diagnostics/exact/" if name in CONTROLS else "sections/")+name+".json"
        resources[key]=variable+".descriptor"
    inputs=[(scope+".10d","10d",leaf(scope)) for scope in (*CAVITIES,"neutral")]
    execute_vibe(HERE/"native-cuts",source(blocks,resources),"sections.hmc",inputs)

def inspect_cuts():
    report={}
    for name,(scope,plane) in {**SECTIONS,**CONTROLS}.items():
        key=("diagnostics/exact/" if name in CONTROLS else "sections/")+name+".json"
        path=HERE/"native-cuts/export"/key
        doc=json.loads(path.read_bytes())
        positive=[row for row in section_contours(decode_geometry(leaf(scope)),plane) if row["enclosedPositiveContour"]]
        group={str(row["surface_region"]):row["iri"] for row in doc["pick_groups"]}
        exact=name in CONTROLS
        if (doc["source_sha256"]!=sha(leaf(scope)) or group.get("1")!=WALL
           or group.get("2")!=CAVITIES.get(scope,NEUTRAL) or (len(positive)<2 if exact else len(positive)!=1)
           or doc["cut_wall_triangles"]<200 or doc["lumen_triangles"]<350):
            raise RuntimeError(f"Native named section fails picks or geometric contour: {name} {doc} {positive}")
        record=dict(descriptor=pin(path),source=pin(leaf(scope)),planesABCD=plane,
              positiveContours=positive,exactNeutralControl=exact,
              wallTriangles=doc["cut_wall_triangles"],lumenTriangles=doc["lumen_triangles"],pickIris=group)
        if exact:
            replacement=COMPANIONS[name]
            shifted=SECTIONS[replacement][1]
            record.update(companion=replacement,normalAngleDegrees=degrees(acos(sum(a*b for a,b in zip(plane[:3],shifted[:3])))),
                          signedPlaneConstantDifferenceM=shifted[3]-plane[3])
        report[name]=record
    return report

def context_views():
    blocks=body_geometry()
    outputs={}
    for name,(_,plane) in SECTIONS.items():
        normal=plane[:3]
        origin=[-plane[3]*v for v in normal]
        key=name.replace("-","_")
        blocks.append(invoke("clip_"+key,"manifold.bisect_plane",
          "{mesh:wall_mesh,plane_origin:"+json.dumps(origin)+",plane_normal:"+json.dumps(normal)+",clear_outer:true,fill_cap:false}"))
        blocks.append(invoke("asset_"+key,"manifold.compile_10d",f'{{mesh:clip_{key},entity_iri:"{ASSET}#{name}-open-display"}}'))
        outputs[name+".10d"]="asset_"+key
    folder=HERE/"open-section-views"
    execute_vibe(folder,source(blocks,outputs),"open-section-views.hmc")
    for name in SECTIONS:
        if not (folder/name).exists():
            native(["preview","--asset",folder/"export"/(name+".10d"),"--out",folder/name],folder/(name+".log"))

def source_geometry():
    primary=leaf("cranial")
    vertices,triangles=decode_geometry(primary)
    from crossings import surface_pair_screen
    surface_crossing=surface_pair_screen(vertices,triangles)
    if surface_crossing['crossingPairs']:
        raise RuntimeError('Native source failed proper edge-face crossing screen')
    reference=next(p for p in (PRIOR_W67/"export").glob("adult-female-and-male-*.10d") if p.is_file())
    mesh_sha=sha_mesh(primary)
    if any(sha_mesh(p)!=mesh_sha for p in [reference,*[leaf(s) for s in (*CAVITIES,"neutral")]]):
        raise RuntimeError("New full envelope differs from admitted same-frame registered geometry")
    checks={}
    for scope in (*CAVITIES,"neutral"):
        field=leaf(scope).parent/(scope+".sdfb")
        shape,spacing,signed,metres,index=decode_field(field)
        zones={}
        target_scopes=tuple(SEEDS) if scope=="cranial" else (scope,) if scope in CAVITIES else ()
        for name in target_scopes:
            point=SEEDS[name]
            start=index(point)
            outcome=flood_14(start,shape,signed,metres)
            if outcome["boundaryEscape"]:
                raise RuntimeError(f"Signed lumen leaks {scope}/{name}")
            zones[name]=dict(seedM=metres(start),volumeSample=outcome,positiveSeedDistanceM=signed(start))
        nodes=[index(SEEDS[k]) for k in target_scopes]
        if any(flood_14(a,shape,signed,metres,target=b)["reachedTarget"] for i,a in enumerate(nodes) for b in nodes[:i]):
            raise RuntimeError(f"Signed compartments connect in {scope}")
        lo,hi=metres((0,0,0)),metres(tuple(n-1 for n in shape))
        if any(any(v[k]<lo[k] or v[k]>hi[k] for k in range(3)) for v in vertices):
            raise RuntimeError(f"Full field clips registered anatomy in {scope}")
        checks[scope]=dict(encodedLeaf=pin(leaf(scope)),field=pin(field),dimensions=shape,spacingM=spacing,closedComponents=zones)
    return dict(inlineTriangles=len(triangles),surfaceCrossingScreen=surface_crossing,sourceMeshSha256=mesh_sha,
      originalRecipe=pin(PRIOR),independentlyReviewedSameFrameLeaf=pin(reference),nativeFields=checks,
      axes="Metre frame inherited from same-frame Wave 62/67 source, positive X left, Y superior, Z anterior",
      compartmentScope="Reference envelopes with distinct craniospinal, thoracic and abdominopelvic spaces. The thoracic shell represents a combined regional comparison and carries no separate individual pleural or pericardial wall fits.")

DCT="http://purl.org/dc/terms/"
OWNER=ASSET+"#rights-holder"
INDEX=ASSET+"#master-release-index"
HOLD="held-pending-qualified-review"
SCOPES=("qualified F01 identity and applicability","F04 approval","longitudinal developmental growth",
        "material calibration","visitor-host and device qualification","Wellfair real-outcome calibration",
        "specialist clinical release approval")
PREFIX=NOTICE+f"@prefix a: <{NS}> .\n@prefix dct: <{DCT}> .\n@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .\n"
SHAPES=PREFIX+"""@prefix sh: <http://www.w3.org/ns/shacl#> .
a:ActiveJobShape a sh:NodeShape ; sh:targetClass a:MasterIndexedJob ; sh:property a:Binding, a:MemberKey .
a:Binding a sh:PropertyShape ; sh:path <https://schema.qualiadb.org/medical-atlas#activeReleaseAsset> ; sh:minCount 1 ; sh:maxCount 1 ; sh:class a:MasterIndexedAsset .
a:MemberKey a sh:PropertyShape ; sh:path a:activeReleaseMemberKey ; sh:minCount 1 ; sh:maxCount 1 .
"""
SHEX=NOTICE+f"""PREFIX a: <{NS}>
PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>
a:MasterIndexedJob {{ a:activeReleaseAsset @a:MasterIndexedAsset ; a:activeReleaseMemberKey xsd:string }}
a:MasterIndexedAsset {{ a:canonicalMemberKey xsd:string }}
"""

def iri(v):
    return "<"+v+">"

def master_graph(projected,previous,fixed,geometry,sections):
    facts=[PREFIX,claim(ASSET,"a","a:EngineeringMasterReleaseEnvelope"),claim(ASSET,"a:masterIndex",iri(INDEX)),
       claim(ASSET,"dct:creator",sq("Timothy Charles Holborn")),claim(ASSET,"dct:rights",sq(RIGHTS["copyright"])),
       claim(ASSET,"dct:rightsHolder",iri(OWNER)),claim(OWNER,"rdfs:label",sq("Timothy Charles Holborn")),
       claim(ASSET,"dct:license",iri(RIGHTS["licenseUrl"])),claim(ASSET,"a:licenseIdentifier",sq(RIGHTS["license"])),
       claim(INDEX,"a:clinicalReleaseState",sq(HOLD)),claim(INDEX,"a:engineeringIndexState",sq("accepted-active-identity-verification")),
       claim(INDEX,"a:acceptedIdentityMapSha256",sq(sha(PROJECTION))),claim(INDEX,"a:predecessorReleaseSha256",sq(sha(ACTIVE))),
       claim(INDEX,"a:fixedRosterSha256",sq(sha(ROSTER))),claim(ASSET,"a:originalMeshSha256",sq(geometry["sourceMeshSha256"]))]
    for held in SCOPES:
        facts.append(claim(INDEX,"a:openReleaseGate",sq(held)))
    for job,item in sorted(projected.items()):
        jid,aid,key=(item[k] for k in ("jobUri","assetId","memberKey"))
        facts.extend((claim(INDEX,"a:indexesJob",iri(jid)),claim(jid,"a","a:MasterIndexedJob"),
           claim(jid,iri(NS+"activeReleaseAsset"),iri(aid)),claim(jid,"a:activeReleaseMemberKey",sq(key)),
           claim(aid,"a","a:MasterIndexedAsset"),claim(aid,"a:canonicalMemberKey",sq(key)),
           claim(jid,"a:identityAuthority",sq("Wave 84 reconciled and reviewed release index" if job in fixed else "Wave 83 sealed active release"))))
        if item["assetId"]!=previous[job]["assetId"]:
            facts.append(claim(jid,"a:previousActiveAsset",iri(previous[job]["assetId"])))
    targets={
      "cranial":("fma9644","UBERON_0013411"),"thoracic":("fma7565","UBERON_0002224"),
      "pelvic":("fma12267","UBERON_0035819")}
    for name,target in CAVITIES.items():
        fma,uberon=targets[name]
        facts.extend((claim(ASSET,"a:registeredCavity",iri(target)),
            claim(target,"a:anatomicalComparison",iri("http://purl.org/sig/ont/fma/"+fma)),
            claim(target,"a:anatomicalComparison",iri("http://purl.obolibrary.org/obo/"+uberon)),
            claim(target,"a:positiveSeedMetres",sq(json.dumps(SEEDS[name])))))
    for slot,node in enumerate(rig_entries()):
        facts.append(claim(node["iri"],"a:skl2Slot",str(slot)))
    for name,data in sections.items():
        cut=ASSET+"#"+name
        facts.extend((claim(cut,"a:planeCoefficients",sq(json.dumps(data["planesABCD"]))),
                      claim(cut,"a:registeredSignedSourceSha256",sq(data["source"]["sha256"])),
                      claim(cut,"a:nativeLumenPick",iri(data["pickIris"]["2"]))))
        if data["exactNeutralControl"]:
            facts.append(claim(cut,"a:scoredCompanion",iri(ASSET+"#"+data["companion"])))
    return "\n".join(facts)

def write_metadata(run,graph):
    write_doc(run,"element.n3",graph)
    write_doc(run,"authorship.n3",PREFIX+claim(ASSET,"dct:creator",sq("Timothy Charles Holborn"))+
       claim(ASSET,"dct:rights",sq(RIGHTS["copyright"]))+claim(ASSET,"dct:license",iri(RIGHTS["licenseUrl"])))
    write_doc(run,"element.shacl.ttl",SHAPES)
    write_doc(run,"element.shex",SHEX)
    strata=[
      "Whole 56-cubed native reference and three signed compartments",
      "Native static SKL2 master reference and target identities","Regional envelope geometry",
      "Molecular details outside reference scope","Developmental representatives are resolved by the separate index",
      "Public engineering reference anatomy with defined permissions","Quantum details outside reference scope"]
    lines=[NOTICE.rstrip(),"schema: yaml-ld-q42/v2","id: "+sq(ASSET),"strata:"]
    for k,label in zip(("L0","L1","L2","L3","L4","L5","L6QuantumPhysics"),strata):
        lines.append(f"  {k}: {sq(label)}")
    write_doc(run,"manifest.q42.yaml","\n".join(lines)+"\n")
    write_doc(run,"species.md",NOTICE.replace("# ","")+"""
# X03 master release verification

This engineering package joins the accepted 105-job active identity and member-key register with a source-registered whole adult male reference. It retains the original metre geometry and its three connected-internally but mutually separate reference spaces. The cranial target samples the craniospinal conduit, the thoracic target samples a combined thoracic envelope, and the lower target samples the abdominal and pelvic envelope at the exact 985 mm axial datum. The thoracic compartment has no individually fitted pleural or pericardial membranes. Organ contents and population coverage remain outside this reference geometry.

The exact sagittal and coronal controls each intersect multiple true physical spaces. Their neutral lumen identity avoids assigning a named cavity to every crossing. The two oblique companions each isolate one corresponding lumen on an independently signed and geometrically registered source. The 56-cubed whole primary and 48-cubed named secondary fields preserve the original coordinate frame.

Both local Q42 vaults contain the same 105 unique job-to-asset and job-to-member bindings, with explicit machine-readable project copyright, rights holder and CC BY-NC-ND 4.0. The Wave 83 active manifest supplies inherited identities. The frozen Wave 84 target-index inventory supplies the refreshed index identities. The master package uses its own stable IRI and member key for the self entry. Native CBLD and both Q42 vaults reproduce 104 exact predecessor or non-index outer file sets. This index's self entry includes its stable native components and avoids circular outer-container digests.

The fixed release IRI is a catalogue identifier. Clinical approval remains held. Qualified F01 identity, F04 approval, individual longitudinal growth, material calibration, visitor qualification and Wellfair real-outcome calibration remain open.
""")
    for name in ("element",SLUG):
        if not (run/(name+".q42")).exists():
            native(["compile","--source",run/"element.n3","--out",run/(name+".q42"),"--format","n3"],run/("compile-"+name+".log"))

def sparql(run,vault,statement,tag,limit=320):
    result=native(["sparql","--vault",vault,"--query",statement,"--format","json","--limit",limit],run/(tag+".log"))
    return json.loads(result.stdout)["bindings"]

def read_index(run,vault,projected,label):
    query=lambda s,t:sparql(run,vault,s,label+"-"+t)
    p=lambda k:iri(NS+k)
    expected={v["jobUri"]:v for v in projected.values()}
    rows=query(f"SELECT ?job ?asset WHERE {{ ?job {p('activeReleaseAsset')} ?asset }}","active-assets")
    keys=query(f"SELECT ?job ?key WHERE {{ ?job {p('activeReleaseMemberKey')} ?key }}","member-keys")
    index=query(f"SELECT ?job WHERE {{ {iri(INDEX)} {p('indexesJob')} ?job }}","membership")
    assets=query(f"SELECT ?asset ?key WHERE {{ ?asset {p('canonicalMemberKey')} ?key }}","asset-canonical-members")
    if len(rows)!=105 or {row["?job"]:row["?asset"] for row in rows}!={k:v["assetId"] for k,v in expected.items()}:
        raise ValueError("Native Q42 active asset set differs from exact projection")
    if len(index)!=105 or {row["?job"] for row in index}!=set(expected):
        raise ValueError("Native indexed job membership differs from projection")
    if len(keys)!=105 or {row["?job"]:row["?key"] for row in keys}!={k:v["memberKey"] for k,v in expected.items()}:
        raise ValueError("Native exact canonical member-key set differs")
    if len(assets)!=105 or {row["?asset"]:row["?key"] for row in assets}!={v["assetId"]:v["memberKey"] for v in expected.values()}:
        raise ValueError("Native asset-to-canonical-member reconciliation differs")
    self_semantic=query(f"SELECT ?asset WHERE {{ {iri(projected[JOB]['jobUri'])} {p('activeReleaseAsset')} ?asset }}","self-identity")
    if [r["?asset"] for r in self_semantic]!=[ASSET]:
        raise ValueError("Stable self-reference differs from primary")
    rights={}
    for name,pred,want in (("license",DCT+"license",RIGHTS["licenseUrl"]),("copyright",DCT+"rights",RIGHTS["copyright"]),
                     ("rightsHolder",DCT+"rightsHolder",OWNER),("creator",DCT+"creator","Timothy Charles Holborn"),
                     ("clinicalReleaseState",NS+"clinicalReleaseState",HOLD)):
        subject=INDEX if name=="clinicalReleaseState" else ASSET
        got=query(f"SELECT ?value WHERE {{ {iri(subject)} {iri(pred)} ?value }}","rights-"+name)
        if [row["?value"] for row in got]!=[want]:
            raise RuntimeError(f"Native rights/release status readback differs: {label}/{name}")
        rights[name]=want
    state=query(f"SELECT ?state WHERE {{ {iri(INDEX)} {p('engineeringIndexState')} ?state }}","engineering-index-state")
    if [row["?state"] for row in state]!=["accepted-active-identity-verification"]:
        raise ValueError("The sealed native master graph must identify the accepted active engineering status")
    holds=query(f"SELECT ?gate WHERE {{ {iri(INDEX)} {p('openReleaseGate')} ?gate }}","open-gates")
    if [r["?gate"] for r in holds] and {r["?gate"] for r in holds}!=set(SCOPES):
        raise ValueError("Native gate assertions differ")
    if len(holds)!=len(SCOPES):
        raise ValueError("Missing native release gates")
    return dict(vault=pin(vault),distinctCanonicalJobBindings=len(rows),distinctAssetIDs=len({r["?asset"] for r in rows}),
         explicitSelfBinding=ASSET,engineeringIndexState=state[0]["?state"],rights=rights,holds=sorted(r["?gate"] for r in holds))

def ontology(run):
    tests=(
      ("fma-cranial","FMA/fma.q42","http://purl.org/sig/ont/fma/fma9644","cranial"),
      ("fma-thoracic","FMA/fma.q42","http://purl.org/sig/ont/fma/fma7565","thoracic"),
      ("fma-pelvic","FMA/fma.q42","http://purl.org/sig/ont/fma/fma12267","abdominopelvic"),
      ("uberon-cranial","uberon/uberon.q42","http://purl.obolibrary.org/obo/UBERON_0013411","cranial"),
      ("uberon-thoracic","uberon/uberon.q42","http://purl.obolibrary.org/obo/UBERON_0002224","thoracic"),
      ("uberon-pelvic","uberon/uberon.q42","http://purl.obolibrary.org/obo/UBERON_0035819","abdominopelvic"),
    )
    result={}
    for key,path,item,word in tests:
        vault=Path("C:/github/ontology/biomedical")/path
        rows=sparql(run,vault,f"SELECT ?label WHERE {{ {iri(item)} <http://www.w3.org/2000/01/rdf-schema#label> ?label }}",key,8)
        labels=[row["?label"] for row in rows]
        if not any(word in label.lower() for label in labels):
            raise ValueError(f"Pinned ontology labels did not resolve: {key} {labels}")
        result[key]=dict(iri=item,labels=labels,vault=pin(vault))
    return result

def native_rig(primary,run):
    raw=primary.read_bytes()
    table,count=unpack_from("<II",raw,56)
    chunks={}
    for entry in range(table,table+count*24,24):
        start,size=unpack_from("<II",raw,entry+4)
        chunks[raw[entry]]=raw[start:start+size]
    rig=chunks[16]
    major,_,num=unpack_from("<HHH",rig,4)
    expected=rig_entries()
    if rig[:4]!=b"SKL2" or major!=2 or num!=len(expected):
        raise ValueError("Invalid native master rig")
    cbl=[]
    for section in chunks.values():
        for target in re.finditer(b"CBLD",section):
            start=target.start()
            if start+16>len(section):
                continue
            version,_,size=unpack_from("<HHI",section,start+4)
            if version==1 and start+16+size<=len(section):
                value=read_cbor(io.BytesIO(section[start+16:start+16+size]))
                if isinstance(value,dict):
                    cbl.extend(value.get("nquins",[]))
    parent_predicate=q_hash("https://qualiadb.org/ontology/kinematics#parentJoint")
    slots={}
    for slot,row in enumerate(expected):
        name=row["iri"]
        hash_,parent=unpack_from("<QH",rig,32+slot*64)
        if hash_!=q_hash(name) or parent!=row.get("parent",65535) or name.encode() not in chunks[8]:
            raise ValueError(f"Native SLOT differs at {slot}")
        if parent!=65535 and not any(q[:3]==[hash_,parent_predicate,q_hash(expected[parent]["iri"])] for q in cbl):
            raise ValueError(f"Native CBLD lacks master parent fact {slot}")
        slots[name]=slot
    for stem in ("element",SLUG):
        found=sparql(run,run/(stem+".q42"),f"SELECT ?iri ?slot WHERE {{ ?iri {iri(NS+'skl2Slot')} ?slot }}",stem+"-rig-readback")
        if {r["?iri"]:int(r["?slot"]) for r in found}!=slots:
            raise RuntimeError(f"Native SKL2 and Q42 master slot set differ: {stem}")
    return dict(skl2=slots,cbldNQuinCount=len(cbl))

def validate_model(run,primary,graph,projected):
    fields=[("height_or_length_m",1.748,"Derived"),("body_mass_kg","Unknown","Unknown"),
      ("cortical_bmd_g_cm3","Unknown","Unknown"),("kinematic_solver_regime","Static whole-reference registration","ModelAssumption"),
      ("joint_swing_twist_limits",[0.,0.,0.,0.],"ModelAssumption"),
      ("musculotendon_actuation_pathways","Unknown","Unknown"),
      ("multiscale_strata_l0_l6",["L0","L1","L2","L3","L4","L5","L6QuantumPhysics"],"Derived")]
    # Use matching lexical CURIEs for the native SHACL parser. The compiled graph uses the expanded IRI.
    expanded=iri(NS+"activeReleaseAsset")
    graph=graph.replace(expanded,"a:activeReleaseAsset")
    payload=dict(subject_class="HumanAnatomy",asset_10d_path=str(primary),
      fields=[dict(name=key,value=value,claim_basis=basis) for key,value,basis in fields],shapes_ttl=SHAPES.replace(expanded,"a:activeReleaseAsset"))
    master=projected[JOB]["jobUri"]
    link=claim(master,"a:activeReleaseAsset",iri(ASSET))
    wrong=claim(master,"a:activeReleaseAsset",sq(ASSET))
    duplicated=claim(master,"a:activeReleaseAsset",iri(projected["ADULT-MALE"]["assetId"]))
    variants={2:graph,3:graph.replace(link,"",1),4:graph.replace(link,wrong,1),5:graph+duplicated}
    messages=[
      dict(jsonrpc="2.0",id=1,method="initialize",params={"protocolVersion":"2025-03-26","capabilities":{},"clientInfo":{"name":PRODUCER,"version":"1"}}),
      dict(jsonrpc="2.0",method="notifications/initialized")]
    for key,variant in variants.items():
        messages.append(dict(jsonrpc="2.0",id=key,method="tools/call",
            params={"name":"synth_validate_model","arguments":dict(payload,data_ttl=variant)}))
    env=dict(os.environ,SYNTH_INPUT_ROOT=r"C:\github",SYNTH_OUTPUT_ROOT=str(HERE))
    proc=subprocess.run([str(SYNTH),"mcp"],cwd=HERE,env=env,input="".join(json.dumps(m)+"\n" for m in messages),
         capture_output=True,encoding="utf-8",check=True,timeout=180)
    write_doc(run,"native-model.log",proc.stdout+"\n"+proc.stderr)
    reports={}
    for line in proc.stdout.splitlines():
        if line.startswith("{"):
            doc=json.loads(line)
            if doc.get("id") in variants:
                rep=doc["result"]
                reports[doc["id"]]=rep.get("structuredContent") or json.loads(rep["content"][0]["text"])
    if reports[2]["status"]!="pass" or not reports[2]["shacl_extension_validation"]["conforms"]:
        raise RuntimeError("Actual positive graph failed native model validation")
    rejected={}
    for test,key in (("missing",3),("mistyped-literal",4),("duplicate-distinct-asset",5)):
        outcome=reports[key]["shacl_extension_validation"]
        if outcome["conforms"] or not any(master in row["focus_node"] for row in outcome["results"]):
            raise RuntimeError(f"Native SHACL accepted invalid master binding: {test}")
        rejected[test]=outcome
    return dict(model=reports[2],nativeRejections=rejected)

def test_negative_vaults(run,graph,projected):
    target=projected[JOB]["jobUri"]
    missing=claim(target,iri(NS+"activeReleaseAsset"),iri(ASSET))
    original=claim(target,"a:activeReleaseMemberKey",sq(MEMBER))
    mismatched=claim(target,"a:activeReleaseMemberKey",sq("outputs/noncanonical-master-name.10d"))
    tests={"withheld-active-link":graph.replace(missing,"",1),"wrong-member-key":graph.replace(original,mismatched,1)}
    control=HERE/"negative-controls"
    control.mkdir(exist_ok=True)
    reports={}
    for name,data in tests.items():
        src=control/(name+".n3")
        vault=control/(name+".q42")
        if not src.exists():
            src.write_text(data,encoding="utf-8")
        if not vault.exists():
            native(["compile","--source",src,"--out",vault,"--format","n3"],control/(name+"-compile.log"))
        try:
            read_index(control,vault,projected,name)
        except ValueError as reason:
            reports[name]=dict(source=pin(src),vault=pin(vault),rejected=str(reason))
        else:
            raise RuntimeError(f"Compiled native negative unexpectedly admitted: {name}")
    return reports

def verify_predecessor(run,previous):
    rows=sparql(run,Q42_SOURCE,"SELECT ?job ?asset WHERE { ?job a:activeReleaseAsset ?asset }","wave70-native-index",320)
    actual={row["?job"]:row["?asset"] for row in rows}
    expected={row["jobUri"]:row["assetId"] for row in previous.values()}
    if len(rows)!=105 or actual!=expected:
        rows=sparql(run,Q42_SOURCE,f"SELECT ?job ?asset WHERE {{ ?job {iri(NS+'activeReleaseAsset')} ?asset }}",
                    "wave70-native-index-expanded",320)
        actual={row["?job"]:row["?asset"] for row in rows}
    if len(rows)!=105 or actual!=expected:
        raise RuntimeError("Sealed predecessor Q42 and active identities differ")
    return dict(predecessorVault=pin(Q42_SOURCE),predecessorManifest=pin(ACTIVE),allNativeBindings=len(rows))

def final():
    run=HERE/"canonical"
    run.mkdir(exist_ok=True)
    projected,previous,fixed=rows_from_projection()
    cuts()
    cut_sections=inspect_cuts()
    predecessor_cuts=json.loads((GOLD/"native-cut-audit.json").read_bytes())
    for name, data in cut_sections.items():
        old=predecessor_cuts[name]
        for key in ("wallTriangles","lumenTriangles","planesABCD","positiveContours"):
            if json.loads(json.dumps(data[key]))!=old[key]:
                raise ValueError(f"Geometry changed from the admitted master aperture at {name}/{key}")
        data["historicalAdmittedDescriptor"]=old["descriptor"]
    save(HERE/"native-cut-audit.json",cut_sections)
    from qualify import qualify
    measured=HERE/"supervisor/exact-centroid-replay.json"
    qualified=qualify(cut_sections,SECTIONS,measured)
    qualification=HERE/"qualified-native-sections.json"
    save(qualification,{"selectedSections":qualified,"independentNativeReplay":pin(measured),
         "method":"Signed cap triangle centroids inside each unique exact positive physical contour."})
    geometry=source_geometry()
    save(HERE/"source-registration-and-field-connectivity.json",geometry)
    save(run/"ontology-verification.json",ontology(run))
    baseline={"predecessorActiveManifest":pin(ACTIVE),"priorMasterReview":pin(GOLD/"master-release-index-verification.json")}
    graph=master_graph(projected,previous,fixed,geometry,cut_sections)
    write_metadata(run,graph)
    wrapped={}
    for label,stem in (("element","element"),("structure",SLUG)):
        wrapped[label]=read_index(run,run/(stem+".q42"),projected,label)
    negatives=test_negative_vaults(run,graph,projected)
    save(HERE/"master-release-index-verification.json",dict(acceptedIdentityMap=pin(PROJECTION),roster=pin(ROSTER),**baseline,
         refreshedIndexRows=sorted(fixed),scope="Engineering identity index. Accepted active identities and member keys are exact. Final digest cross-binding is external to the master HMC.",
         exactIdentityAndMemberControls=projection_tests(projected),nativeVaults=wrapped,compiledNativeDenials=negatives))
    src=leaf("cranial").parent
    pairs=[(SLUG+ext,ext[1:],src/(SLUG+ext)) for ext in (".10d",".sdfb")]
    for scope in (*CAVITIES,"neutral"):
        ref=leaf(scope)
        pairs.extend(((ref.name,"10d",ref),(scope+".sdfb","sdfb",ref.parent/(scope+".sdfb")),
                      ("authoring/"+scope+".vibe","vibe",ref.parent.parent/"source.vibe")))
    pairs.append(("authoring/native-cuts.vibe","vibe",HERE/"native-cuts/source.vibe"))
    for key in (*SECTIONS,*CONTROLS):
        rel=("diagnostics/exact/" if key in CONTROLS else "sections/")+key+".json"
        pairs.append((rel,"json",HERE/"native-cuts/export"/rel))
    for key in ("element.n3","element.shacl.ttl","element.shex","authorship.n3","element.q42",SLUG+".q42","manifest.q42.yaml","ontology-verification.json","species.md"):
        pairs.append((key,"text" if key.endswith(".md") else key.rsplit(".",1)[-1],run/key))
    for name in ("native-cut-audit.json","source-registration-and-field-connectivity.json","master-release-index-verification.json","former-thoracic-component-audit.json"):
        pairs.append(("verification/"+name,"json",HERE/name))
    pairs.extend((("verification/accepted-active-identities.json","json",PROJECTION),("verification/replace_thoracic.py","text",GOLD/"replace_thoracic.py"),("verification/author.py","text",HERE/"author.py"),("verification/crossings.py","text",HERE/"crossings.py")))
    pairs.extend((("verification/qualified-native-sections.json","json",qualification),
                  ("verification/independent-centroid-replay.json","json",measured),
                  ("authoring/qualify.py","text",HERE/"qualify.py")))
    open_root=HERE/"open-section-views"
    if (open_root/"export").is_dir():
        pairs.append(("authoring/open-section-views.vibe","vibe",open_root/"source.vibe"))
        for key in SECTIONS:
            select=open_root/"export"/(key+".10d")
            pairs.append(("supplementary/open/"+select.name,"10d",select))
            for image in sorted((open_root/key).glob("*-view-assumed.png")):
                pairs.append(("supplementary/open/"+key+"/"+image.name,"png",image))
    names=bind(run,pairs)
    package=run/(SLUG+".hmc")
    save(run/"member-verification.json",verify_hmc_members(package,run/"export",names))
    strict=run/"strict"
    strict.mkdir(exist_ok=True)
    replay=strict/package.name
    if not replay.exists():
        native(["produce","--reopen",package,"--out",replay,"--export-dir",strict/"export"],run/"reopen.log")
    if verify_hmc_members(replay,strict/"export",names)!=verify_hmc_members(package,run/"export",names):
        raise RuntimeError("Export member bytes differ after strict reopen")
    if sha(replay)!=sha(package):
        raise RuntimeError("Canonical strict replay is not byte-identical")
    primary=run/"export"/(SLUG+".10d")
    if not (run/"preview").exists():
        native(["preview","--asset",primary,"--out",run/"preview","--hmc",package,"--asset-key",MEMBER],run/"preview.log")
    verify=native(["verify-outputs",run/"export"],run/"verify.log")
    if json.loads(verify.stdout)["overall_technical_status"]!="pass":
        raise RuntimeError("Native output verification did not pass")
    body=inspect_leaf(primary)
    if not all(body[k] for k in ("hasHolo","hasSdfb","hasCbld","hasSkl2")) or any(body[k] for k in ("boundaryEdges","nonmanifoldEdges","unbalancedEdges","degenerateFaces")) or len(body["shells"])!=4:
        raise RuntimeError("Primary native geometry or field contract failed")
    save(run/"native-model-validation.json",validate_model(run,primary,graph,projected))
    save(run/"native-rig-q42-parity.json",native_rig(primary,run))
    previews={name:pin(run/"preview"/(stem+"-view-assumed.png")) for name,stem in
              (("front","front"),("side","side"),("threeQuarter","three-quarter"))}
    scope="Dedicated X03 whole-reference engineering package with native three-compartment geometry and an embedded, verified 105-job/105-distinct-asset master index."
    open_scope="Clinical release is held. Package geometry is a procedural reference with simplified somatic detail, combined thoracic model and regional cavity envelopes. Qualified F01 identities, F04 approval, longitudinal growth, material calibration, live visitor and device qualification, and empirical Wellfair outcome calibration remain open."
    published={k:pin(p) for k,p in {"leaf":primary,"field":primary.with_suffix(".sdfb"),"bundle":package,
         "elementVault":run/"element.q42","structureVault":run/(SLUG+".q42")}.items()}
    proofs=[pin(p) for p in (
        HERE/"native-cut-audit.json",HERE/"source-registration-and-field-connectivity.json",HERE/"master-release-index-verification.json",
        HERE/"former-thoracic-component-audit.json",qualification,run/"member-verification.json",run/"native-model-validation.json",run/"native-rig-q42-parity.json",run/"ontology-verification.json")]
    selection=HERE/"selection.json"
    save(selection,dict(rows=[dict(job=JOB,assetId=ASSET,producer=PRODUCER,mode="repaired",packageRoot=HERE.as_posix(),
        scope=scope,openScope=open_scope,files=published,threeViews=previews,strictHmc=pin(replay),reviewEvidence=proofs)]))
    artifacts={p for p in run.rglob("*") if p.is_file() and "strict/export" not in p.as_posix() and not p.name.endswith(".lock")}
    artifacts.update((HERE/"author.py",HERE/"replace_thoracic.py",HERE/"crossings.py",selection,*[Path(p["path"]) for p in proofs]))
    artifacts.update(p for p in (HERE/"negative-controls").iterdir() if p.is_file() and not p.name.endswith(".lock"))
    save(HERE/"producer-handoff.json",dict(job=JOB,assetId=ASSET,producer=PRODUCER,scope=scope,openScope=open_scope,
        canonicalSlug=SLUG,memberKey=MEMBER,selectionSha256=sha(selection),reopenMatch=True,
        targetReviews={entry["pickIris"]["2"]:{"mode":"enclosed","member":"outputs/sections/"+name+".json","sourceSha256":entry["source"]["sha256"],"genuineLumenTriangles":qualified[name]["qualifiedPhysicalContourCentroids"],"excludedBoundaryTriangles":qualified[name]["excludedBoundaryTriangles"],"offTargetComponents":0,"boundaryComparison":pin(qualification),"artifacts":[pin(qualification),pin(measured),pin(HERE/"native-cut-audit.json"),pin(HERE/"source-registration-and-field-connectivity.json")]} for name,entry in cut_sections.items() if not entry["exactNeutralControl"]},
        artifacts=[pin(p) for p in sorted(artifacts)]))


