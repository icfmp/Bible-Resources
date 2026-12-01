"""Package the previously checked source and exact compiled native corpus."""
import hashlib,io,json,os,re,shutil,subprocess,zipfile
from pathlib import Path
from lxml import etree
from pilot_subprocess import query
from reviewed_compiled_commentary_rebuild import checked_zcom_payload_files
from sword_native_raw_corpus_inventory import parse_native_raw_corpus
tmp=Path(os.environ["RUNNER_TEMP"])
out=tmp/"classic-candidate"
def read(path):return json.loads(path.read_text())
def sha(data):return hashlib.sha256(data).hexdigest()
source=read(out/"SOURCE_LEDGER.json")
native=read(out/"NATIVE_RECEIPT.json")
assert source["candidate_source_sha256"]==native["source_sha256"]==sha((out/"mhcc.osis.xml").read_bytes())=="6b49161bb0602bc18ce6605062a168951a7a4a5ad86eabb3ed8cded7b1cea270"
assert native["candidate_native_sha256"]=="bd057906b228d95872c7c49edcaee6c9076b872482c9a9b276ebebe0e1467114"
assert len(source["operations"])==59 and len(native["changed_keys"])==398
assert native["all_native_entries_compared"] and native["exact_expected_native_delta"]
assert not source["publication_approved"] and not native["publication"]
payload=out/"payload";shutil.copytree(tmp/"classic-revised",payload)
conf=payload/"mods.d/mhcc.conf"
data=conf.read_text()
data,n=re.subn(r"(?m)^Version=1\.0\.0$", "Version=1.1.0",data);assert n==1
data,n=re.subn(r"(?m)^SwordVersionDate=.*$", "SwordVersionDate=2026-12-01",data);assert n==1
data,n=re.subn(r"(?m)^About=Bible Resources edited module MHCC version 1\.0\.0\.", "About=Bible Resources edited module MHCC version 1.1.0. Includes 59 documented reversible citation, spelling, repetition and outline corrections carried forward from the reviewed derivative editions. Unresolved historical readings are retained.",data);assert n==1
data=data.rstrip()+"\nHistory_1.1.0=59 documented reversible editorial corrections; all native entry ownership and historical aliases preserved.\n"
size=sum(p.stat().st_size for p in (payload/"modules/comments/zcom/mhcc").iterdir() if p.is_file())
data,n=re.subn(r"(?m)^InstallSize=\d+$","InstallSize="+str(size),data);assert n==1
conf.write_text(data)
files=checked_zcom_payload_files(payload,"MHCC","CHAPTER")
hashes={key:sha(p.read_bytes()) for key,p in files.items()}
# Re-read the final installed payload, not the pre-packaging module.
env=dict(os.environ,SWORD_PATH=str(payload))
raw=subprocess.run([str(tmp/"mhcc-raw"),"MHCC"],env=env,capture_output=True,check=True,timeout=120).stdout
entries={}
report,*_=parse_native_raw_corpus(io.BytesIO(raw),on_entry=lambda k,r,b:entries.__setitem__((k,r),b))
assert report["all_native_raw_entries_ordered_sha256"]==native["candidate_native_sha256"]
def norm(x):return " ".join(x.split())
def text_of(raw):
    doc=etree.fromstring(b"<root>"+raw+b"</root>")
    return norm("".join(doc.itertext()))
samples=[
("2Kgs.24.1","Jehoiachin captive in Babylon"),
("1Chr.22.1","The princes commanded to assist"),
("Matt.10.1","a salve for every sore"),
("John.10.39","deliver the godly out of"),
("Acts.19.1","John never designed that"),
("Gen.17.23","Ro 2:28"),
("Rom.13.1","Christians must not use any trick or fraud"),
("Eccl.5.1","Eccl. 5:9-17"),
("Gen.5.25","Lamech hoped for relief by the birth of this son")
]
reader=[]
for key,phrase in samples:
    book,c,v=key.split(".");ref=f"{book} {c}:{v}"
    body=entries["K",key]
    assert phrase in text_of(body),(key,"native phrase")
    rc,plain=query("MHCC",ref,fmt="plain",root=payload)
    ri,internal=query("MHCC",ref,fmt="internal",root=payload)
    assert rc==ri==0 and len(plain)>50 and len(internal)>50,key
    p=norm(plain.decode("utf-8"))
    # Plain reader can suppress headings by default. Explicitly enable the
    # standard heading/cross-reference options and require the phrase in
    # at least one actual reader output, never only in the source.
    if phrase not in p:
        rc2,enabled=query("MHCC",ref,fmt="plain",root=payload,options="hr")
        assert rc2==0
        p=norm(enabled.decode("utf-8"))
    assert phrase in p or phrase in norm(internal.decode("utf-8")),(key,"reader phrase")
    reader.append({"reference":key,"phrase":phrase,"native_sha256":sha(body),"plain_sha256":sha(plain),"internal_sha256":sha(internal),"actual_reader_pass":True})
# Reuse the repository deterministic ZIP contract, then independently read
# every member and match its verified native/configuration fingerprint.
package=out/"MHCC-1.1.0.zip"
with zipfile.ZipFile(package,"w",compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:
    for name,p in sorted(files.items()):
        info=zipfile.ZipInfo(name,(1980,1,1,0,0,0))
        info.compress_type=zipfile.ZIP_DEFLATED
        info.external_attr=0o100644<<16
        z.writestr(info,p.read_bytes())
with zipfile.ZipFile(package) as z:
    assert len(z.namelist())==7 and {n:sha(z.read(n)) for n in z.namelist()}==hashes
receipt={"schema_version":1,"status":"validated_unpublished_release_candidate","module_id":"mhcc-crosswire","sword_id":"MHCC","version":"1.1.0","source_sha256":source["candidate_source_sha256"],"native_corpus_sha256":native["candidate_native_sha256"],"package_sha256":sha(package.read_bytes()),"package_size_bytes":package.stat().st_size,"payload_sha256":hashes,"samples":reader,"reader":"actual diatheke, plain/internal","gui_clicks_verified":False,"packaged_flatpak_verified":False,"publication_approved":False,"run_id":os.environ["GITHUB_RUN_ID"],"commit":os.environ["GITHUB_SHA"]}
(out/"PACKAGE_RECEIPT.json").write_text(json.dumps(receipt,indent=2)+"\n")
print("CLASSIC_PACKAGE",json.dumps(receipt),flush=True)
