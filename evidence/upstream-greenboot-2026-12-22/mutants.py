import subprocess,sys
p='src/lib/handler.rs'; o=open(p).read()
M=[("name chosen by the running version","match deployment.get(\"image\")","match status[\"booted\"].get(\"image\")"),
("empty status accepted",".filter(|s| s.get(\"booted\").is_some_and(|b| !b.is_null()))",""),
("exit status of bootc ignored","if !output.status.success() {\n        bail!(\n            \"'bootc status --json' failed with status: {}: {}\"","if false {\n        bail!(\n            \"'bootc status --json' failed with status: {}: {}\""),
("no checksum","None => deployment.pointer(\"/ostree/checksum\"),","None => None,"),
("no usable name counts as nothing loaded",".ok_or_else(|| anyhow!(\"'bootc status --json' has no usable ID for the {key} deployment\"))",".map_or(Ok(None), Ok)"),
("bootc's error text dropped","String::from_utf8_lossy(&output.stderr).trim()","\"\""),
("always the staged deployment","status.get(key)","status.get(\"staged\")")]
for n,a,b in M:
    assert o.count(a)==1,(n,o.count(a))
    open(p,'w').write(o.replace(a,b))
    r=subprocess.run("cargo test --lib handler -- --test-threads=1",shell=True,capture_output=True,text=True); t=r.stdout+r.stderr
    f=[l.split()[1].split("::")[-1] for l in t.splitlines() if l.startswith("test ") and l.endswith("FAILED")]
    print(("CAUGHT  " if f else "BUILD?? " if "error" in t and "test result" not in t else "MISSED  ")+n+": "+", ".join(f),flush=True)
open(p,'w').write(o)
