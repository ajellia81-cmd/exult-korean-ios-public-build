"""Apply selected upstream runtime updates without changing audio or input."""
import json,subprocess
from pathlib import Path
root=Path("upstream")
plan=json.loads(Path("tools/upstream_updates.json").read_text())
allowed=("actors.cc","effects.cc","effects.h","exult.cc","gamedat.cc","gamewin.cc","gamewin.h",
 "scene_layer.h","schedule.cc","shapeid.cc","files/msgfile.cc","gamemap.cc",
 "gumps/","imagewin/","shapes/","usecode/")
blocked=("data/","audio/","mapedit/","tools/","docs/",".github/","imagewin/tests/","imagewin/Makefile.am")
for entry in plan["commits"]:
 sha=entry["sha"]
 files=subprocess.check_output(["git","diff-tree","--no-commit-id","--name-only","-r",sha],cwd=root,text=True).splitlines()
 paths=[p for p in files if p.startswith(allowed) and not p.startswith(blocked)]
 if not paths:continue
 patch=subprocess.check_output(["git","diff",sha+"^",sha,"--",*paths],cwd=root)
 subprocess.run(["git","apply","--check","-"],cwd=root,input=patch,check=True)
 subprocess.run(["git","apply","-"],cwd=root,input=patch,check=True)
 print(sha[:12],entry["title"],", ".join(paths))
for path in ("audio/Audio.cc","data/bg/defaultkeys.txt","data/si/defaultkeys.txt","cheat.cc"):
 subprocess.run(["git","diff","--exit-code","--",path],cwd=root,check=True)
