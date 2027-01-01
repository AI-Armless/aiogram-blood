"""Turn .butcher/types/*/aliases.yml of the aiogram repository into shortcuts.json."""
import glob, json, sys, yaml
out = {}
for f in sorted(glob.glob(sys.argv[1] + "/.butcher/types/*/aliases.yml")):
    out[f.split("/")[-2]] = {k: {"method": v["method"], "fill": v.get("fill") or {}, "ignore": v.get("ignore") or [], "code": v.get("code") or ""} for k, v in yaml.safe_load(open(f)).items()}
json.dump(out, open(sys.argv[2], "w"), indent=1, ensure_ascii=False)
