"""Puts the typical fight of the page "How a six is found" into Ian's OxiDex
(Ian, 2026-12-28): the invented trainer as the Test Trainer, and the fight as
a saved line of the Battle tab. Run once from the root of ~/pokeplatinum:

    git show FETCH_HEAD:docs/oxide/handover-typical-line/install.py | PYTHONPATH=. python3 - FETCH_HEAD

The team the Test Trainer has now is kept as the one a copy replaced, so one
press in the OxiDex brings it back. A saved line of the same name is never
overwritten."""
import json
import os
import subprocess
import sys

from tools.oxide.encounters import linetester, model, testtrainer

root, HERE = model.repo_root(), "docs/oxide/handover-typical-line/"


def read(name):
    return json.loads(subprocess.run(["git", "-C", root, "show", f"{sys.argv[1]}:{HERE}{name}"], check=True,
                                     capture_output=True, encoding="utf-8").stdout)


new, line = read("test-trainer.json"), read("picture-typical-line.json")
old = testtrainer.state(root)
if old["data"] != new["data"]:
    testtrainer._keep({"place": new["place"], "data": new["data"], "before": {k: old[k] for k in ("place", "data")}})
print("was:", old["place"], [m["species"] for m in old["data"]["party"]])
print(testtrainer.text(root))
path = linetester.line_path(line["name"])
if os.path.exists(path):
    print("a line of this name is there already, left alone:", path)
else:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "x", encoding="utf-8") as f:
        json.dump(line, f, indent=1)
linetester.install()
loaded, diffs = linetester.load(line["name"])
print("line", path, "positions", len(loaded.nodes), "differences", diffs, "ends", linetester.finished(loaded.nodes[max(loaded.nodes)].b))
