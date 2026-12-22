"""List and download the three open data sets of the factory bearing study.

    python -I fetch.py list  --data <docs/lokal/datasets>      sizes, no signal download
    python -I fetch.py get   --data <docs/lokal/datasets>      download, check, record

Only the official pages are used. The licence of every record is read from
the page and must be CC BY 4.0; the total must stay below LIMIT. The signals
stay outside Git. results/downloads.json records URL, date, size and SHA-256.
"""
import argparse
import datetime
import hashlib
import json
from pathlib import Path
import sys
import urllib.request

HERE = Path(__file__).resolve().parent
LIMIT = 10_000_000_000
AGENT = {"User-Agent": "Mozilla/5.0 (compatible; research-client)"}
MENDELEY = "https://data.mendeley.com/public-api/datasets"
SETS = dict(sca=("mendeley", "tdn96mkkpt", 1), hust=("mendeley", "cbv7jyx4p9", 3),
            upm=("zenodo", "8241764", None))


def read(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=AGENT), timeout=60) as r:
        return json.load(r)


def mendeley(name, version):
    meta = read(f"{MENDELEY}/{name}/snapshot/{version}")
    folders = {f["id"]: f for f in read(f"{MENDELEY}/{name}/folders/{version}")}

    def path(i):
        f = folders[i]
        return (path(f["parent_id"]) + "/" if f.get("parent_id") in folders else "") + f["name"]

    files = []
    for fid, prefix in [("root", "")] + [(i, path(i) + "/") for i in folders]:
        for f in read(f"{MENDELEY}/{name}/files?folder_id={fid}&version={version}"):
            c = f["content_details"]
            files.append(dict(name=prefix+f["filename"], size=f["size"], url=c["download_url"],
                              sha256_page=c["sha256_hash"]))
    return dict(page=f"https://data.mendeley.com/datasets/{name}/{version}", doi=meta["doi"],
                licence=meta["licence"]["short_name"], files=files)


def zenodo(name, _):
    meta = read(f"https://zenodo.org/api/records/{name}")
    return dict(page=f"https://zenodo.org/records/{name}", doi=meta["doi"],
                licence=meta["metadata"]["license"]["id"],
                files=[dict(name=f["key"], size=f["size"], url=f["links"]["self"],
                            md5_page=f["checksum"].split(":")[1]) for f in meta["files"]])


def listing():
    out = {}
    for key, (kind, name, version) in SETS.items():
        out[key] = (mendeley if kind == "mendeley" else zenodo)(name, version)
        out[key]["bytes"] = sum(f["size"] for f in out[key]["files"])
        ok = out[key]["licence"].upper().replace("-", " ") in ("CC BY 4.0",)
        print(f"{key}: {len(out[key]['files'])} files, {out[key]['bytes']/1e9:.3f} GB, "
              f"{out[key]['licence']}{'' if ok else '  LICENCE DIFFERS'}")
        if not ok:
            raise SystemExit("Stop: unexpected licence")
    total = sum(s["bytes"] for s in out.values())
    print(f"total {total/1e9:.3f} GB")
    return out, total


def digest(path):
    h, m = hashlib.sha256(), hashlib.md5()
    with open(path, "rb") as f:
        while block := f.read(1 << 20):
            h.update(block)
            m.update(block)
    return h.hexdigest(), m.hexdigest()


def safe(name):
    if ".." in name or ":" in name or "\\" in name or name.startswith("/"):
        raise SystemExit(f"Stop: unsafe file name {name!r}")
    return name


def get(sets, data, only):
    record = HERE/"results"/"downloads.json"
    known = json.loads(record.read_text()) if record.exists() else {}
    for key, s in sets.items():
        if only and key not in only:
            continue
        for f in s["files"]:
            target = data/key/safe(f["name"])
            target.parent.mkdir(parents=True, exist_ok=True)
            if not (target.exists() and target.stat().st_size == f["size"]):
                part = target.with_name(target.name + ".part")
                request = urllib.request.Request(f["url"], headers=AGENT)
                with urllib.request.urlopen(request, timeout=120) as r, open(part, "wb") as w:
                    n = 0
                    while block := r.read(1 << 20):
                        n += len(block)
                        if n > f["size"]:
                            raise SystemExit(f"Stop: {f['name']} larger than listed")
                        w.write(block)
                part.replace(target)
            sha, md5 = digest(target)
            if f.get("sha256_page", sha) != sha or f.get("md5_page", md5) != md5:
                raise SystemExit(f"Stop: checksum of {f['name']} differs from the page")
            f["sha256"] = sha
            print(key, f["name"], f["size"], sha[:12], flush=True)
        known[key] = dict(s, date=datetime.date.today().isoformat())
        record.write_text(json.dumps(known, indent=1) + "\n", newline="\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("action", choices=("list", "get"))
    p.add_argument("--data", required=True)
    p.add_argument("--only", nargs="*")
    a = p.parse_args()
    found, size = listing()
    if a.action == "list":
        for k, s in found.items():
            for f in s["files"]:
                print(k, f["size"], f["name"])
    elif size > LIMIT:
        sys.exit("Stop: above the limit")
    else:
        get(found, Path(a.data), a.only)
