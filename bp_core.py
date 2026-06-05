"""ILLSpace blueprint share -- core engine (GUI-agnostic). Standard GVAS Blueprints.sav."""
import struct, shutil, os, time

def _make_backup(target_path):
    """Copy target into a 'backups' subfolder beside it, using a timestamped name.
    Keeps the main save folder uncluttered. Creates the folder if needed.
    Returns the full backup path."""
    folder = os.path.join(os.path.dirname(os.path.abspath(target_path)), "backups")
    os.makedirs(folder, exist_ok=True)
    base = os.path.basename(target_path)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    dest = os.path.join(folder, f"{base}.{stamp}.bak")
    n = 1
    while os.path.exists(dest):           # avoid clobbering a same-second backup
        dest = os.path.join(folder, f"{base}.{stamp}-{n}.bak"); n += 1
    shutil.copyfile(target_path, dest)
    return dest

class GReader:
    def __init__(self, data): self.b=data; self.o=0; self.N=len(data)
    def i32(self): v=struct.unpack_from("<i",self.b,self.o)[0]; self.o+=4; return v
    def u32(self): v=struct.unpack_from("<I",self.b,self.o)[0]; self.o+=4; return v
    def i64(self): v=struct.unpack_from("<q",self.b,self.o)[0]; self.o+=8; return v
    def u16(self): v=struct.unpack_from("<H",self.b,self.o)[0]; self.o+=2; return v
    def byte(self): v=self.b[self.o]; self.o+=1; return v
    def raw(self,n): v=self.b[self.o:self.o+n]; self.o+=n; return v
    def fstr(self):
        n=struct.unpack_from("<i",self.b,self.o)[0]; self.o+=4
        if n==0: return ""
        if n>0: v=self.b[self.o:self.o+n-1].decode("latin-1","replace"); self.o+=n; return v
        n=-n; v=self.b[self.o:self.o+n*2-2].decode("utf-16-le","replace"); self.o+=n*2; return v

def parse_header(r):
    h={}
    h['magic']=r.raw(4)
    if h['magic']!=b'GVAS':
        raise ValueError("Not a GVAS save file (wrong magic). Is this really a Blueprints.sav?")
    h['saveVer']=r.i32(); h['pkgVer']=r.i32()
    h['engMajor']=r.u16(); h['engMinor']=r.u16(); h['engPatch']=r.u16(); h['engCL']=r.u32()
    h['branch']=r.fstr(); h['cfFormat']=r.i32()
    cnt=r.i32()
    for _ in range(cnt): r.raw(16); r.i32()
    h['saveClass']=r.fstr(); h['headerEnd']=r.o
    return h

def read_property(r):
    p_start=r.o
    name=r.fstr()
    if name=="None": return {"name":"None","start":p_start,"end":r.o}
    ptype=r.fstr(); size=r.i64()
    node={"name":name,"type":ptype,"size":size,"start":p_start}
    if ptype=="StructProperty":
        r.fstr(); r.raw(16); r.byte(); val_start=r.o; r.o=val_start+size; node["end"]=r.o
    elif ptype=="ArrayProperty":
        r.fstr(); r.byte(); val_start=r.o; r.o=val_start+size; node["end"]=r.o
    elif ptype=="MapProperty":
        r.fstr(); r.fstr(); r.byte(); val_start=r.o; r.o=val_start+size; node["end"]=r.o
    elif ptype in ("StrProperty","NameProperty"):
        r.byte(); node["value"]=r.fstr(); node["end"]=r.o
    elif ptype=="IntProperty":
        r.byte(); node["value"]=r.i32(); node["end"]=r.o
    elif ptype=="FloatProperty":
        r.byte(); node["value"]=struct.unpack_from("<f",r.b,r.o)[0]; r.o+=4; node["end"]=r.o
    elif ptype=="BoolProperty":
        node["value"]=bool(r.byte()); r.byte(); node["end"]=r.o
    elif ptype=="EnumProperty":
        r.fstr(); r.byte(); node["value"]=r.fstr(); node["end"]=r.o
    elif ptype=="ByteProperty":
        r.fstr(); r.byte(); r.o+=size; node["end"]=r.o
    else:
        r.byte(); r.o+=size; node["end"]=r.o
    return node

def parse_array(b):
    """Parse a Blueprints.sav. Returns dict with framing offsets, struct spans, names, tail."""
    r=GReader(b); h=parse_header(r)
    name=r.fstr(); ptype=r.fstr()
    if ptype!="ArrayProperty":
        raise ValueError(f"Unexpected top property {name!r} {ptype!r}; not a blueprints file.")
    size_pos=r.o; size=r.i64()
    inner=r.fstr(); r.byte()
    count_pos=r.o; count=r.i32()
    r.fstr(); r.fstr(); ssize_pos=r.o; ssize=r.i64(); sstruct=r.fstr(); r.raw(16); r.byte()
    structs_start=r.o
    spans=[]; names=[]
    for i in range(count):
        s0=r.o; nm="(unnamed)"
        while True:
            f=read_property(r)
            if f["name"]=="None": break
            if f["name"]=="StationName": nm=f.get("value","(unnamed)") or "(unnamed)"
        spans.append((s0,r.o)); names.append(nm)
    structs_end=r.o
    return {"header":h,"structs_start":structs_start,"structs_end":structs_end,
            "size_pos":size_pos,"size":size,"count_pos":count_pos,"count":count,
            "ssize_pos":ssize_pos,"ssize":ssize,"spans":spans,"names":names,"tail":b[structs_end:]}

def list_blueprints(path):
    b=open(path,"rb").read(); info=parse_array(b)
    return [(i+1, info["names"][i], info["spans"][i][1]-info["spans"][i][0]) for i in range(info["count"])]

def export_one(path, index0, out_path):
    """index0 = 0-based index. Writes a standalone single-blueprint file. Returns (name,bytes)."""
    b=open(path,"rb").read(); info=parse_array(b)
    if not (0<=index0<info["count"]): raise IndexError("blueprint index out of range")
    s0,s1=info["spans"][index0]; blob=b[s0:s1]; nm=info["names"][index0]
    head=bytearray(b[:info["structs_start"]])
    L=len(blob)
    new_arraysize=(info["structs_start"]-(info["size_pos"]+8))+L
    new_innersize=(info["structs_start"]-(info["ssize_pos"]+8))+L
    struct.pack_into("<q",head,info["size_pos"],new_arraysize)
    struct.pack_into("<i",head,info["count_pos"],1)
    struct.pack_into("<q",head,info["ssize_pos"],new_innersize)
    out=bytes(head)+blob+info["tail"]
    chk=parse_array(out)
    if not (chk["count"]==1 and chk["names"]==[nm]):
        raise RuntimeError("export self-verify failed")
    open(out_path,"wb").write(out)
    return nm, len(out)

def merge_one(target_path, incoming_path, make_backup=True):
    """Append the (first) blueprint from incoming into target. Returns (name,new_count,backup_path)."""
    b=open(target_path,"rb").read(); info=parse_array(b)
    ib=open(incoming_path,"rb").read(); iinfo=parse_array(ib)
    if iinfo["count"]<1: raise ValueError("incoming file contains no blueprint")
    i0,i1=iinfo["spans"][0]; blob=ib[i0:i1]; nm=iinfo["names"][0]; L=len(blob)
    backup_path = _make_backup(target_path) if make_backup else None
    head=bytearray(b)
    struct.pack_into("<q",head,info["size_pos"],info["size"]+L)
    struct.pack_into("<i",head,info["count_pos"],info["count"]+1)
    struct.pack_into("<q",head,info["ssize_pos"],info["ssize"]+L)
    out=bytes(head[:info["structs_end"]])+blob+bytes(head[info["structs_end"]:])
    chk=parse_array(out)
    if chk["count"]!=info["count"]+1:
        raise RuntimeError("merge self-verify failed; target not modified")
    open(target_path,"wb").write(out)
    return nm, chk["count"], backup_path

def dup_name(target_path, name):
    """True if a blueprint with this name already exists in target."""
    try:
        return name in [n for _,n,_ in list_blueprints(target_path)]
    except Exception:
        return False

# ---------- additions: rename, delete, unique-naming ----------

def _find_strprop_in_blob(blob, field):
    """Within a single StationBuild struct blob (bytes), find a top-level StrProperty 'field'.
    Returns (size_pos, val_start, val_end, old_value) or None. Offsets are relative to blob."""
    r=GReader(blob)
    end=len(blob)
    while r.o < end:
        name=r.fstr()
        if name=="None": return None
        ptype=r.fstr(); size_pos=r.o; size=r.i64()
        if ptype=="StrProperty":
            r.byte(); vstart=r.o; val=r.fstr(); vend=r.o
            if name==field:
                return (size_pos, vstart, vend, val)
        elif ptype=="StructProperty":
            r.fstr(); r.raw(16); r.byte(); r.o+=size
        elif ptype=="ArrayProperty":
            r.fstr(); r.byte(); r.o+=size
        elif ptype=="MapProperty":
            r.fstr(); r.fstr(); r.byte(); r.o+=size
        elif ptype=="IntProperty": r.byte(); r.i32()
        elif ptype=="FloatProperty": r.byte(); r.o+=4
        elif ptype=="BoolProperty": r.byte(); r.byte()
        elif ptype=="EnumProperty": r.fstr(); r.byte(); r.fstr()
        elif ptype=="ByteProperty": r.fstr(); r.byte(); r.o+=size
        elif ptype=="NameProperty": r.byte(); r.fstr()
        else: r.byte(); r.o+=size
    return None

def _encode_fstr(s):
    """UE FString. Latin-1 names -> int32 len(incl null) + bytes + null.
    Names with characters outside Latin-1 -> negative len + UTF-16-LE + null (UE convention)."""
    try:
        raw=s.encode("latin-1")+b"\x00"
        return struct.pack("<i", len(raw)) + raw
    except UnicodeEncodeError:
        raw=s.encode("utf-16-le")+b"\x00\x00"
        return struct.pack("<i", -(len(raw)//2)) + raw

def rename_blob(blob, new_name):
    """Return a new struct blob with StationName set to new_name, sizes fixed. Pure bytes->bytes."""
    found=_find_strprop_in_blob(blob, "StationName")
    if not found:
        return blob  # no name field; leave as-is
    size_pos, vstart, vend, old = found
    new_val=_encode_fstr(new_name)
    old_val_len=vend-vstart
    delta=len(new_val)-old_val_len
    out=bytearray(blob)
    # replace value bytes
    out[vstart:vend]=new_val
    # fix this StrProperty's int64 size (it equals the value byte count)
    old_size=struct.unpack_from("<q", out, size_pos)[0]
    struct.pack_into("<q", out, size_pos, old_size+delta)
    return bytes(out)

def unique_name(existing, base):
    """Given a list of existing names, return base, or 'base (2)', 'base (3)', ... if taken."""
    if base not in existing: return base
    n=2
    while f"{base} ({n})" in existing: n+=1
    return f"{base} ({n})"

def merge_one_v2(target_path, incoming_path, make_backup=True, auto_suffix=True):
    """Append incoming blueprint; if name clashes and auto_suffix, rename to 'name (2)' etc.
    Returns (final_name, new_count, backup_path, renamed_from_or_None)."""
    b=open(target_path,"rb").read(); info=parse_array(b)
    ib=open(incoming_path,"rb").read(); iinfo=parse_array(ib)
    if iinfo["count"]<1: raise ValueError("incoming file contains no blueprint")
    i0,i1=iinfo["spans"][0]; blob=ib[i0:i1]; orig_name=iinfo["names"][0]
    renamed_from=None; final_name=orig_name
    if auto_suffix:
        final_name=unique_name(info["names"], orig_name)
        if final_name!=orig_name:
            blob=rename_blob(blob, final_name); renamed_from=orig_name
    L=len(blob)
    backup_path = _make_backup(target_path) if make_backup else None
    head=bytearray(b)
    struct.pack_into("<q",head,info["size_pos"],info["size"]+L)
    struct.pack_into("<i",head,info["count_pos"],info["count"]+1)
    struct.pack_into("<q",head,info["ssize_pos"],info["ssize"]+L)
    out=bytes(head[:info["structs_end"]])+blob+bytes(head[info["structs_end"]:])
    chk=parse_array(out)
    if chk["count"]!=info["count"]+1 or chk["names"][-1]!=final_name:
        raise RuntimeError("merge self-verify failed; target not modified")
    open(target_path,"wb").write(out)
    return final_name, chk["count"], backup_path, renamed_from

def delete_one(target_path, index0, make_backup=True):
    """Remove blueprint at 0-based index. Returns (deleted_name, new_count, backup_path)."""
    b=open(target_path,"rb").read(); info=parse_array(b)
    if not (0<=index0<info["count"]): raise IndexError("blueprint index out of range")
    s0,s1=info["spans"][index0]; L=s1-s0; nm=info["names"][index0]
    if info["count"]==1:
        # deleting the last one -> empty array (count 0). Remove the struct-array element header too?
        # Safer: keep framing, set count 0, remove the single struct blob, fix sizes.
        pass
    backup_path = _make_backup(target_path) if make_backup else None
    head=bytearray(b)
    struct.pack_into("<q",head,info["size_pos"],info["size"]-L)
    struct.pack_into("<i",head,info["count_pos"],info["count"]-1)
    struct.pack_into("<q",head,info["ssize_pos"],info["ssize"]-L)
    out=bytes(head[:s0])+bytes(head[s1:])
    chk=parse_array(out)
    if chk["count"]!=info["count"]-1:
        raise RuntimeError("delete self-verify failed; target not modified")
    open(target_path,"wb").write(out)
    return nm, chk["count"], backup_path

# ======================================================================
# ADDITIONS: rename-in-place and reorder
# ======================================================================

def reorder(target_path, new_order, make_backup=True):
    """Rewrite Blueprints.sav with structs in a new order.
    new_order: list of 0-based CURRENT indices, a full permutation (len == count).
               e.g. [2,0,1] means new slot0=old#2, slot1=old#0, slot2=old#1.
    Total bytes are unchanged, so framing sizes (array size / inner size / count)
    do not change -- we only rearrange the struct blobs.
    Returns (new_names_list, backup_path)."""
    b = open(target_path, "rb").read(); info = parse_array(b)
    n = info["count"]
    if sorted(new_order) != list(range(n)):
        raise ValueError("new_order must be a permutation of 0..count-1")
    blobs = [b[s0:s1] for (s0, s1) in info["spans"]]
    new_region = b"".join(blobs[i] for i in new_order)
    out = b[:info["structs_start"]] + new_region + info["tail"]
    chk = parse_array(out)
    expected = [info["names"][i] for i in new_order]
    if chk["count"] != n or chk["names"] != expected or len(out) != len(b):
        raise RuntimeError("reorder self-verify failed; target not modified")
    backup_path = _make_backup(target_path) if make_backup else None
    open(target_path, "wb").write(out)
    return chk["names"], backup_path

def move_blueprint(target_path, index0, direction, make_backup=True):
    """Convenience wrapper: move the blueprint at index0 up (-1) or down (+1) by one slot.
    Returns (new_names_list, backup_path). No-op (returns current names, None) at an edge."""
    info_names = [n for _, n, _ in list_blueprints(target_path)]
    n = len(info_names)
    j = index0 + direction
    if not (0 <= index0 < n) or not (0 <= j < n):
        return info_names, None
    order = list(range(n)); order[index0], order[j] = order[j], order[index0]
    return reorder(target_path, order, make_backup=make_backup)

def rename_one(target_path, index0, new_name, make_backup=True):
    """Rename the blueprint at 0-based index0 to new_name, in place.
    Adjusts the StationName StrProperty size plus the array/inner framing sizes
    by the byte delta. Returns (new_name, count, backup_path)."""
    if new_name is None or not str(new_name).strip():
        raise ValueError("new name is empty")
    b = open(target_path, "rb").read(); info = parse_array(b)
    if not (0 <= index0 < info["count"]):
        raise IndexError("blueprint index out of range")
    s0, s1 = info["spans"][index0]
    old_blob = b[s0:s1]
    new_blob = rename_blob(old_blob, new_name)
    delta = len(new_blob) - len(old_blob)
    head = bytearray(b)
    struct.pack_into("<q", head, info["size_pos"],  info["size"]  + delta)
    struct.pack_into("<q", head, info["ssize_pos"], info["ssize"] + delta)
    out = bytes(head[:s0]) + new_blob + bytes(head[s1:])
    chk = parse_array(out)
    if chk["count"] != info["count"] or chk["names"][index0] != new_name:
        raise RuntimeError("rename self-verify failed; target not modified")
    backup_path = _make_backup(target_path) if make_backup else None
    open(target_path, "wb").write(out)
    return new_name, chk["count"], backup_path

# ---------- additions: fix temp/placeholder StationId (hidden-in-game blueprints) ----------

import uuid

def _get_strprop(blob, field):
    f=_find_strprop_in_blob(blob, field)
    return f[3] if f else None

def _set_strprop_in_blob(blob, field, new_value):
    """Set a top-level StrProperty's value in a struct blob; fix that property's size.
    Returns (new_blob, byte_delta). If the field is absent, returns (blob, 0)."""
    found=_find_strprop_in_blob(blob, field)
    if not found:
        return blob, 0
    size_pos, vstart, vend, _old = found
    new_val=_encode_fstr(new_value)
    delta=len(new_val)-(vend-vstart)
    out=bytearray(blob)
    out[vstart:vend]=new_val
    old_size=struct.unpack_from("<q", out, size_pos)[0]
    struct.pack_into("<q", out, size_pos, old_size+delta)
    return bytes(out), delta

def find_temp_id_blueprints(target_path, temp_marker="TempForSaveWidget"):
    """Return [(index0, name)] for blueprints whose StationId is the temp placeholder
    (these are the ones the game hides)."""
    b=open(target_path,"rb").read(); info=parse_array(b)
    out=[]
    for i in range(info["count"]):
        s0,s1=info["spans"][i]
        if _get_strprop(b[s0:s1],"StationId")==temp_marker:
            out.append((i, info["names"][i]))
    return out

def fix_temp_station_ids(target_path, make_backup=True, temp_marker="TempForSaveWidget"):
    """Give every blueprint whose StationId is the temp placeholder a fresh, properly
    formatted unique ID (<ActiveMissionMapId>_<32 hex>) and matching CleanStationId.
    Returns (changes, backup_path) where changes = [(index0, name, old_sid, new_sid)].
    If nothing needs fixing, returns ([], None)."""
    b=open(target_path,"rb").read(); info=parse_array(b)
    blobs=[b[s0:s1] for (s0,s1) in info["spans"]]
    changes=[]; total_delta=0
    for i in range(info["count"]):
        if _get_strprop(blobs[i],"StationId")!=temp_marker:
            continue
        mapid=_get_strprop(blobs[i],"ActiveMissionMapId") or "Milky_Way_Sol_Earth_Site4"
        hexid=uuid.uuid4().hex.upper()                 # 32 hex chars, like the game's IDs
        new_sid=f"{mapid}_{hexid}"; new_clean=f"_{hexid}"
        nb,d1=_set_strprop_in_blob(blobs[i],"StationId",new_sid)
        nb,d2=_set_strprop_in_blob(nb,"CleanStationId",new_clean)
        blobs[i]=nb; total_delta+=d1+d2
        changes.append((i, info["names"][i], temp_marker, new_sid))
    if not changes:
        return [], None
    head=bytearray(b)
    struct.pack_into("<q",head,info["size_pos"],  info["size"] +total_delta)
    struct.pack_into("<q",head,info["ssize_pos"], info["ssize"]+total_delta)
    out=bytes(head[:info["structs_start"]]) + b"".join(blobs) + bytes(head[info["structs_end"]:])
    chk=parse_array(out)
    if chk["count"]!=info["count"]:
        raise RuntimeError("fix self-verify failed; target not modified")
    # confirm no temp markers remain
    for i in range(chk["count"]):
        s0,s1=chk["spans"][i]
        if _get_strprop(out[s0:s1],"StationId")==temp_marker:
            raise RuntimeError("fix self-verify failed; temp id still present")
    backup_path=_make_backup(target_path) if make_backup else None
    open(target_path,"wb").write(out)
    return changes, backup_path