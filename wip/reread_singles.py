"""Re-read the pairs' doubles trainers as singles and patch the fit's cache,
for a fit run that began before fightfit switched doubles play off."""
import json
import sys
sys.path.insert(0, ".")
from tools.oxide.balance import fightfit, fightsim  # noqa: E402

fightsim.PLAY_DOUBLES = False
path = fightfit.cache_path()
with open(path, encoding="utf-8") as f:
    reads = json.load(f)
for tr in (294, 65, 290, 236):
    f = ("tr", tr)
    before = reads[fightfit.fight_id(f)]
    reads[fightfit.fight_id(f)] = fightfit.read(f)
    print(tr, "doubles", {k: before[k] for k in fightfit.FEATURES})
    print(tr, "singles", {k: reads[fightfit.fight_id(f)][k] for k in fightfit.FEATURES}, flush=True)
with open(path, "w", encoding="utf-8") as fh:
    json.dump(reads, fh, indent=1)
    fh.write("\n")
