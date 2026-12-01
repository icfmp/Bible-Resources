"""Build an unpublished source-bound classic commentary candidate."""
import hashlib,io,json,os,re,subprocess
from pathlib import Path
from xml.parsers import expat
from xml.sax.saxutils import escape
from collections import Counter
from lxml import etree
from sword_native_raw_corpus_inventory import parse_native_raw_corpus
from commentary_native_raw_inventory import private_crosscheck
from source_osis_inventory import _source_tree
from commentary_translation_packets import chapters
root=Path.cwd()
tmp=Path(os.environ["RUNNER_TEMP"])
edition=root/"sources/cleaned/commentaries/en/mhcc-crosswire"
ev=edition/"editorial/evidence/classic-reconciliation"
plan=json.loads((ev/"COHORT_001_PLAN.json").read_text())
second=json.loads((ev/"COHORT_002_PLAN.json").read_text())
assert second["base_sha256"]==plan["base_sha256"] and not second["publication_approved"]
plan["operations"]+=second["operations"]
third=json.loads((ev/"COHORT_003_PLAN.json").read_text())
assert third["base_sha256"]==plan["base_sha256"] and not third["publication_approved"]
plan["operations"]+=third["operations"]
raw=(edition/"mhcc.osis.xml").read_bytes()
sha=lambda x:hashlib.sha256(x).hexdigest()
assert sha(raw)==plan["base_sha256"] and not plan["publication_approved"]
def inventory(data):
    parser=expat.ParserCreate(namespace_separator="|")
    stack=[]; refs=[]; sections={}
    def start(name,attrs):
        tag=name.split("|")[-1]
        parent=stack[-1]["scope"] if stack else None
        scope=attrs.get("annotateRef",parent) if tag=="div" and attrs.get("type")=="section" else parent
        stack.append({"tag":tag,"attrs":attrs,"scope":scope,"start":parser.CurrentByteIndex,"text":[]})
    def chars(text):
        for frame in stack:
            if frame["tag"]=="reference": frame["text"].append(text)
    def end(name):
        frame=stack.pop()
        pos=parser.CurrentByteIndex
        end=data.index(b">",pos)+1 if data[pos:pos+2]==b"</" else pos
        frame["end"]=end
        if frame["tag"]=="reference":
            frame["label"]="".join(frame["text"])
            refs.append(frame)
        if frame["tag"]=="div" and frame["attrs"].get("type")=="section" and frame["attrs"].get("annotateRef"):
            sections[frame["scope"]]=(frame["start"],end)
    parser.StartElementHandler=start;parser.CharacterDataHandler=chars;parser.EndElementHandler=end
    parser.Parse(data,True)
    return refs,sections
refs,sections=inventory(raw)
edits=[]
def link(target,label,template=None):
    if template:
        opening=template[:template.index(b">")+1]
        opening,n=re.subn(rb'osisRef="[^"]+"',('osisRef="'+target+'"').encode(),opening)
        assert n==1
        if b'resp=' not in opening:
            opening=opening[:-1]+b' resp="BibleResourcesEditorialVisibleCitationLink">'
        return opening+escape(label).encode()+b"</reference>"
    return ('<reference osisRef="'+target+'" resp="BibleResourcesEditorialVisibleCitationLink">'+escape(label)+'</reference>').encode()
for op in plan["operations"]:
    k=op["kind"]
    if k in ("outline_spelling","text_erratum"):
        before=escape(op["before"]).encode();after=escape(op["after"]).encode()
        # The heading is an outline contained in the first commentary section.
        if op["section"] not in sections:
            raise ValueError(op["section"])
        s,e=sections[op["section"]]
        assert raw[s:e].count(before)==1,(op["id"],op["section"])
        start=raw.index(before,s,e);end=start+len(before)
    else:
        matches=[n for n in refs if n["scope"]==op["section"] and n["attrs"].get("osisRef")==op["target"] and n["label"].strip()==op["label"]]
        if len(matches)!=1: print("REFERENCE_SCOPE_DIAGNOSTIC",json.dumps([{"target":n["attrs"].get("osisRef"),"label":n["label"]} for n in refs if n["scope"]==op["section"]]),flush=True)
        assert len(matches)==1,(op["id"],len(matches),op["target"],op["label"])
        ref=matches[0];start,end=ref["start"],ref["end"]
        original=raw[start:end]
        assert original.startswith(b"<reference ") and original.endswith(b"</reference>"),(op["id"],original[:100])
        if k=="extend_visible_citation":
            prefix=escape(op["prefix"]).encode();token=op["token"].encode()
            tail=prefix+token
            assert raw[end:end+len(tail)]==tail,(op["id"],raw[end:end+len(tail)+10])
            end+=len(tail)
            before=raw[start:end]
            after=original+prefix+link(op["dest"],op["token"])
        elif k in ("replace_destination","visible_reference_erratum"):
            before=original
            after=link(op["dest"],op.get("new_label",ref["label"]),original)
        elif k=="split_visible_composite":
            tail=escape(op["tail"]).encode()
            assert raw[end:end+len(tail)]==tail,(op["id"],raw[end:end+len(tail)+10])
            end+=len(tail);before=raw[start:end]
            assert "".join(label for _,label in op["parts"])==op["label"]+op["tail"]
            left=ref["label"][:len(ref["label"])-len(ref["label"].lstrip())]
            right=ref["label"][len(ref["label"].rstrip()):]
            assert not (right and tail), "Whitespace before a consumed tail requires an explicit plan"
            after=escape(left).encode()+b"".join(link(target,label,original) if target else escape(label).encode() for target,label in op["parts"])+escape(right).encode()
        else: raise ValueError(k)
    assert raw[start:end]==before and before!=after
    edits.append(dict(op,offset=start,before_xml=before.decode(),after_xml=after.decode()))
    print("CLASSIC_OPERATION",json.dumps(edits[-1],ensure_ascii=False),flush=True)
cursor=0;out=[];delta=0
for op in sorted(edits,key=lambda o:o["offset"]):
    s=op["offset"];before=op["before_xml"].encode();after=op["after_xml"].encode()
    assert s>=cursor
    out.extend((raw[cursor:s],after));cursor=s+len(before)
    op["output_offset"]=s+delta;delta+=len(after)-len(before)
out.append(raw[cursor:]);new=b"".join(out)
reverse=new
for op in sorted(edits,key=lambda o:o["output_offset"],reverse=True):
    s=op["output_offset"];before=op["before_xml"].encode();after=op["after_xml"].encode()
    assert reverse[s:s+len(after)]==after
    reverse=reverse[:s]+before+reverse[s+len(after):]
assert reverse==raw
a,b=(_source_tree(x) for x in (raw,new))
assert list(chapters(a))==list(chapters(b))
visible=lambda x:"".join(x.itertext())
expected=visible(a)
for op in edits:
    if op["kind"] in ("outline_spelling","text_erratum","visible_reference_erratum"):
        before=op.get("before",op.get("label"));after=op.get("after",op.get("new_label"))
        assert before and after
# The exact byte ledger guarantees unchanged out-of-scope text. Compare each
# section's visible stream against its own scoped operations.
def fragment_visible(data):
    doc=etree.fromstring(b'<root xmlns="http://www.bibletechnologies.net/2003/OSIS/namespace">'+data+b'</root>')
    return "".join(doc.itertext())
_,new_sections=inventory(new)
assert sections.keys()==new_sections.keys()
old_text={k:fragment_visible(raw[s:e]) for k,(s,e) in sections.items()}
new_text={k:fragment_visible(new[s:e]) for k,(s,e) in new_sections.items()}
visible_edits={}
for op in edits:
    before=fragment_visible(op["before_xml"].encode())
    after=fragment_visible(op["after_xml"].encode())
    if op["kind"] in ("outline_spelling","text_erratum","visible_reference_erratum"):
        assert before==op.get("before",op.get("label")) and after==op.get("after",op.get("new_label")),(op["id"],before,after)
        scope=op["section"]
        assert old_text[scope].count(before)==1,(op["id"],scope,"visible text anchor")
        visible_edits.setdefault(scope,[]).append((old_text[scope].index(before),before,after))
    else:
        assert before==after,(op["id"],"link edit altered visible wording")
for scope,changes in visible_edits.items():
    text=old_text[scope]
    previous=len(text)
    for pos,before,after in sorted(changes,reverse=True):
        assert pos+len(before)<=previous and text[pos:pos+len(before)]==before
        text=text[:pos]+after+text[pos+len(before):]
        previous=pos
    old_text[scope]=text
assert old_text==new_text
assert len(visible(b))-len(visible(a))==sum(len(op.get("after",op.get("new_label","")))-len(op.get("before",op.get("label",""))) for op in edits if op["kind"] in ("outline_spelling","text_erratum","visible_reference_erratum"))
# Preserve every non-reference element and attribute, including ownership.
signature=lambda x:[(n.tag,sorted(n.attrib.items())) for n in x.iter() if isinstance(n.tag,str) and etree.QName(n).localname!="reference"]
assert signature(a)==signature(b)
outdir=tmp/"classic-candidate";outdir.mkdir()
xml=outdir/"mhcc.osis.xml";xml.write_bytes(new)
receipt={"schema_version":1,"status":"unpublished_candidate","previous_source_sha256":sha(raw),"candidate_source_sha256":sha(new),"source_reversible":True,"nonreference_structure_equal":True,"only_declared_visible_text_delta":True,"operations":edits,"publication_approved":False}
(outdir/"SOURCE_LEDGER.json").write_text(json.dumps(receipt,indent=2,ensure_ascii=False)+"\n")
print("CLASSIC_CANDIDATE",json.dumps({k:v for k,v in receipt.items() if k!="operations"}|{"operations":len(edits)}),flush=True)
# Historical proposals are deliberately separate from the compiled candidate.
# Authenticate their exact source anchors without altering the maintained
# master or silently promoting the secondary textual witness.
history=json.loads((ev/"HISTORICAL_RESTORATION_PROPOSALS.json").read_text())
assert history["source_sha256"]==sha(raw) and not history["editorial_approved"] and not history["publication_approved"]
historical_checks=[]
for op in history["proposals"]:
    before=(op.get("before_xml") or escape(op["before"])).encode()
    after=(op.get("after_xml") or escape(op["after"])).encode()
    s,e=sections[op["section"]]
    count=raw[s:e].count(before)
    historical_checks.append({"id":op["id"],"section":op["section"],"count":count,"matched":count==1,"before_sha256":sha(before),"after_sha256":sha(after)})
    print("HISTORICAL_ANCHOR",json.dumps(historical_checks[-1]),flush=True)
(outdir/"HISTORICAL_ANCHORS.json").write_text(json.dumps({"source_sha256":sha(raw),"matched":sum(x["matched"] for x in historical_checks),"checks":historical_checks,"editorial_approved":False,"applied":False},indent=2)+"\n")
