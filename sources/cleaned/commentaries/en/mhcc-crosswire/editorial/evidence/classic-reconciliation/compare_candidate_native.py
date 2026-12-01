"""Verify every native entry of a source-bound classic commentary candidate."""
import hashlib,io,json,os,subprocess
from collections import Counter
from pathlib import Path
from lxml import etree
from sword_native_raw_corpus_inventory import parse_native_raw_corpus
from commentary_native_raw_inventory import private_crosscheck
tmp=Path(os.environ["RUNNER_TEMP"]);out=tmp/"classic-candidate"
edition=Path("sources/cleaned/commentaries/en/mhcc-crosswire")
published=Path("modules/mhcc-crosswire/payload").resolve()
plan=json.loads(Path("config/commentary-rebuilds/mhcc-crosswire.json").read_text())
ledger=json.loads((out/"SOURCE_LEDGER.json").read_text())
sha=lambda data:hashlib.sha256(data).hexdigest()
def scan(path):
    env=dict(os.environ,SWORD_PATH=str(path))
    data=subprocess.run([str(tmp/"mhcc-raw"),"MHCC"],env=env,capture_output=True,check=True,timeout=120).stdout
    entries={}
    report,*_=parse_native_raw_corpus(io.BytesIO(data),on_entry=lambda k,r,b:entries.__setitem__((k,r),b))
    idx=subprocess.run([str(tmp/"mhcc-index"),"MHCC"],env=env,capture_output=True,check=True,timeout=90).stdout
    private_crosscheck(idx,"MHCC",list(entries),report)
    topology=subprocess.run([str(tmp/"mhcc-index"),"MHCC","--adjacent-links"],env=env,capture_output=True,check=True,timeout=90).stdout
    return entries,report["all_native_raw_entries_ordered_sha256"],topology
def compile_source(label,source):
    dest=tmp/label
    payload=dest/"modules/comments/zcom/mhcc";payload.mkdir(parents=True)
    (dest/"mods.d").mkdir()
    (dest/"mods.d/mhcc.conf").write_bytes((published/"mods.d/mhcc.conf").read_bytes())
    p=subprocess.run(["osis2mod",str(payload),str(source.resolve()),"-z","z","-b","3","-v","KJV"],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=240)
    if p.returncode:raise RuntimeError("SWORD compiler failed")
    return dest
def semantics(raw):
    doc=etree.fromstring(b"<root>"+raw+b"</root>",etree.XMLParser(resolve_entities=False,no_network=True,load_dtd=False))
    text=" ".join("".join(doc.itertext()).split())
    markup=tuple((n.tag,tuple(sorted(n.attrib.items()))) for n in doc.iterdescendants() if isinstance(n.tag,str) and n.tag!="div")
    return text,markup
def compare(x,y):
    if x==y:return True
    return semantics(x)==semantics(y)
old,oh,ot=scan(published)
assert oh==plan["candidate_native_corpus_sha256"]
baseline=compile_source("classic-baseline",edition/"mhcc.osis.xml")
candidate=compile_source("classic-revised",out/"mhcc.osis.xml")
a,ah,at=scan(baseline);b,bh,bt=scan(candidate)
assert old.keys()==a.keys()==b.keys()
assert ot==at==bt
assert dict(Counter("TOP" if k=="U" else k for k,r in b))==plan["candidate_native_counts"]
cache={}
for key in a:
    if key[0]=="U":assert old[key]==a[key]==b[key];continue
    pair=(sha(old[key]),sha(a[key]))
    if pair not in cache:cache[pair]=compare(old[key],a[key])
    assert cache[pair],("baseline drift",key)
hosts={op["id"]:[] for op in ledger["operations"]};changed=[]
def key_tuple(ref):
    book,c,v=ref.split(".")
    return book,int(c),int(v)
def in_scope(key,section):
    if key[0]!="K":return False
    start,_,end=section.partition("-");end=end or start
    k=key_tuple(key[1]);lo=key_tuple(start);hi=key_tuple(end)
    return k[0]==lo[0]==hi[0] and lo[1:]<=k[1:]<=hi[1:]
def scope_hosts(op):
    direct={k for k in a if in_scope(k,op["section"])}
    for link in plan["added_links"]:
        master=("K",link["master_key"]);alias=("K",link["new_key"])
        if master in direct:direct.add(alias)
    return direct
scopes={op["id"]:scope_hosts(op) for op in ledger["operations"]}
for key in a:
    body=a[key];expected=body;patches=[]
    for op in ledger["operations"]:
        before=op["before_xml"].encode();after=op["after_xml"].encode()
        # Exact byte anchors are required in native output. The same section
        # can intentionally be shared by multiple native keys.
        if key in scopes[op["id"]] and before in body:
            assert body.count(before)==1,(key,op["id"])
            patches.append((body.index(before),before,after))
            hosts[op["id"]].append(list(key))
    previous=len(body)
    for pos,before,after in sorted(patches,reverse=True):
        assert pos+len(before)<=previous and expected[pos:pos+len(before)]==before
        expected=expected[:pos]+after+expected[pos+len(before):]
        previous=pos
    if expected!=body:
        changed.append(list(key))
    if expected!=b[key]:
        if key[0]=="U" or not compare(expected,b[key]):
            print("CLASSIC_NATIVE_MISMATCH",json.dumps({"key":key,"expected_changed":expected!=body,"actual_changed":body!=b[key]}),flush=True)
            raise ValueError("Unexpected native delta: "+str(key))
assert all(hosts.values()),[k for k,v in hosts.items() if not v]
for row in plan["added_links"]:
    def linked(p):
        return subprocess.run([str(tmp/"mhcc-index"),"MHCC","--is-linked",row["master_key"],row["new_key"]],env=dict(os.environ,SWORD_PATH=str(p)),capture_output=True,check=True,timeout=10).stdout
    assert linked(published)==linked(candidate)
receipt={"schema_version":1,"status":"validated_unpublished_candidate","source_sha256":ledger["candidate_source_sha256"],"previous_native_sha256":oh,"recompiled_previous_native_sha256":ah,"candidate_native_sha256":bh,"native_counts":plan["candidate_native_counts"],"all_native_entries_compared":True,"unchanged_native_link_topology":True,"all_historical_aliases_preserved":True,"opaque_top_bytes_equal":True,"exact_expected_native_delta":True,"changed_keys":changed,"operation_hosts":hosts,"publication":False}
(out/"NATIVE_RECEIPT.json").write_text(json.dumps(receipt,indent=2)+"\n")
print("CLASSIC_NATIVE",json.dumps({k:v for k,v in receipt.items() if k not in ("changed_keys","operation_hosts")}|{"changed_keys":len(changed),"operation_hosts":{k:len(v) for k,v in hosts.items()}}),flush=True)
