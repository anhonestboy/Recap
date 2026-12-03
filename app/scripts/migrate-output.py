#!/usr/bin/env python3
"""Riorganizza la cartella di output di Recap nella struttura 1.4.2:

    output/<yyyy-MM>/<yyyy-MM-dd HH.mm — titolo>/   (call live)
    output/<yyyy-MM>/<nome registrazione — titolo>/  (registrazioni importate)
        assets/slides · assets/screenshots · assets/marked · assets/clips

Aggiorna anche i percorsi degli asset in note e session.json e il registro
dei file elaborati (registry.json). Recap deve essere chiuso.

Uso:  migrate-output.py [--go] [--trash NOME ...] [--output DIR]
      Senza --go stampa soltanto cosa farebbe.
"""
import argparse, json, os, re, shutil, subprocess, sys
from datetime import datetime
from pathlib import Path

HOME = Path.home()
SUPPORT = HOME / "Library/Application Support/Recap"
REGISTRY = SUPPORT / "registry.json"
SEP = " — "
KIND_DIR = {"slide": "slides", "shot": "screenshots", "mark": "marked", "clip": "clips"}
DANGLING = set("e ed o di del della dei delle degli con per a al il la lo i le gli un una in su da the and of to for with".split())


def output_folder() -> Path:
    try:
        raw = subprocess.run(["defaults", "read", "com.werootbox.recap", "outputFolder"],
                             capture_output=True, text=True).stdout.strip()
    except Exception:
        raw = ""
    if raw:
        return Path(raw)
    watch = subprocess.run(["defaults", "read", "com.werootbox.recap", "watchFolder"],
                           capture_output=True, text=True).stdout.strip()
    return Path(watch or HOME / "CallRecordings") / "output"


def title_from_notes(notes: str, base: str):
    """Stessa logica di CallFolders.title(fromNotes:ignoring:)."""
    line = next((l for l in notes.splitlines() if l.startswith("# ")), None)
    if not line:
        return None
    t = line[2:]
    if t.startswith(("Notes — ", "Note — ")):
        return None
    if base and t.lower().startswith(base.lower()):
        t = t[len(base):].strip(" :-—–")
    t = re.sub(r"\s*\([^()]*\d{4}[^()]*\)\s*$", "", t)
    t = re.sub(r"[*`]", "", t).replace("_", " ")
    t = re.sub(r"[\"“”«»]", "", t)
    t = re.sub(r"\s*:\s+", " - ", t)
    t = re.sub(r"[/\\?<>|\x00-\x1f]", "-", t).replace(":", "∶")
    t = re.sub(r"\s+", " ", t).strip(" \n.-—,;").lstrip(".")
    if not t or t == base:
        return None
    if len(t) > 60:
        cut = t[:60]
        comma = cut.rfind(",")
        space = cut.rfind(" ")
        t = cut[:comma] if comma >= 25 else (cut[:space] if space > 30 else cut)
        words = t.split(" ")
        while len(words) > 3 and words[-1].lower() in DANGLING:
            words.pop()
        t = " ".join(words).strip(" ,;-—")
    return t


def free(path: Path) -> Path:
    cand, n = path, 2
    while cand.exists():
        cand = path.with_name(f"{path.name} ({n})")
        n += 1
    return cand


class Plan:
    def __init__(self, go: bool):
        self.go, self.moves, self.notes = go, [], []

    def mkdir(self, p: Path):
        if self.go:
            p.mkdir(parents=True, exist_ok=True)

    def move(self, src: Path, dst: Path):
        self.moves.append((src, dst))
        print(f"  mv  {src.relative_to(OUT)}\n   →  {dst.relative_to(OUT)}")
        if self.go:
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(src), str(dst))


def month_of(name: str, path: Path) -> str:
    m = re.search(r"(\d{4})-(\d{2})-\d{2}", name)
    if m:
        return f"{m.group(1)}-{m.group(2)}"
    st = path.stat()
    return datetime.fromtimestamp(getattr(st, "st_birthtime", st.st_mtime)).strftime("%Y-%m")


def migrate_live(folder: Path, plan: Plan, remap: dict):
    """Cartella "Call yyyy-MM-dd HH.mm" alla radice di output."""
    base = folder.name                                     # "Call 2026-12-03 10.17"
    stamp = base[len("Call "):] if base.startswith("Call ") else base
    notes_file = folder / f"{base}_notes.md"
    notes = notes_file.read_text(encoding="utf-8") if notes_file.exists() else ""
    title = title_from_notes(notes, base)
    name = stamp + (SEP + title if title else "")
    target = free(OUT / month_of(stamp, folder) / name)

    # 1. Asset nelle sottocartelle per tipo (dentro la cartella attuale).
    assets = folder / "assets"
    renames = {}
    if assets.is_dir():
        for f in sorted(assets.iterdir()):
            m = re.match(r"\d+-(slide|shot|mark|clip)-", f.name)
            if f.is_file() and m:
                rel_old = f"assets/{f.name}"
                rel_new = f"assets/{KIND_DIR[m.group(1)]}/{f.name}"
                renames[rel_old] = rel_new
        print(f"  assets: {len(renames)} file in sottocartelle "
              + ", ".join(f"{d}={sum(1 for v in renames.values() if f'/{d}/' in v)}"
                          for d in KIND_DIR.values() if any(f'/{d}/' in v for v in renames.values())))
        if plan.go:
            for old, new in renames.items():
                (folder / new).parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(folder / old), str(folder / new))

    # 2. Percorsi nelle note e in session.json.
    if renames and plan.go:
        if notes_file.exists():
            text = notes
            for old, new in renames.items():
                for o, n in ((old, new), (old.replace(" ", "%20"), new.replace(" ", "%20"))):
                    text = text.replace(f"({o})", f"({n})")
            notes_file.write_text(text, encoding="utf-8")
        sj = folder / "session.json"
        if sj.exists():
            data = json.loads(sj.read_text(encoding="utf-8"))
            for c in data.get("captures", []):
                if c.get("file") in renames:
                    c["file"] = renames[c["file"]]
            sj.write_text(json.dumps(data, indent=2, sort_keys=True, ensure_ascii=False), encoding="utf-8")

    # 3. Cartella nel mese, con il titolo.
    plan.move(folder, target)
    remap[str(folder)] = str(target)


def migrate_flat(base: str, files: list, plan: Plan, remap_files: dict):
    """File di una registrazione importata sparsi alla radice di output."""
    notes = next((f for f in files if f.name == f"{base}_notes.md"), None)
    title = title_from_notes(notes.read_text(encoding="utf-8"), base) if notes else None
    target_dir = free(OUT / month_of(base, files[0]) / (base + (SEP + title if title else "")))
    for f in files:
        dst = target_dir / f.name
        plan.move(f, dst)
        remap_files[str(f)] = str(dst)


def main():
    global OUT
    ap = argparse.ArgumentParser()
    ap.add_argument("--go", action="store_true", help="esegue davvero (default: solo anteprima)")
    ap.add_argument("--trash", nargs="*", default=[], help="cartelle di output da spostare nel Cestino")
    ap.add_argument("--output", type=Path)
    args = ap.parse_args()
    OUT = args.output or output_folder()
    if subprocess.run(["pgrep", "-x", "Recap"], capture_output=True).returncode == 0 and args.go:
        sys.exit("Recap è aperto: chiudilo prima di migrare.")
    print(("ESEGUO" if args.go else "ANTEPRIMA (nessuna modifica)") + f" su {OUT}\n")
    plan = Plan(args.go)

    trashed = []
    for name in args.trash:
        p = OUT / name
        trashed.append(str(p))          # anche se non esiste più: pulisce il registro
        if p.exists():
            print(f"  🗑  {name}")
            if args.go:
                # /usr/bin/trash (macOS 15+) senza chiedere permessi di automazione
                # al Finder; altrimenti spostamento diretto in ~/.Trash.
                if shutil.which("trash"):
                    subprocess.run(["trash", str(p)], check=True)
                else:
                    shutil.move(str(p), str(free(HOME / ".Trash" / p.name)))

    remap_dirs, remap_files = {}, {}
    for d in sorted(OUT.iterdir()):
        if d.is_dir() and d.name.startswith("Call ") and str(d) not in trashed:
            print(f"\n• {d.name}")
            migrate_live(d, plan, remap_dirs)

    groups = {}
    for f in sorted(OUT.iterdir()):
        if not f.is_file() or f.name == ".DS_Store":
            continue
        m = re.match(r"^\.?(.+?)(_transcript\.txt|_transcript\.srt|_notes\.md|_compressed\.mp4|_audio\.wav|\.segments\.json)$", f.name)
        if m:
            groups.setdefault(m.group(1), []).append(f)
    for base, files in groups.items():
        print(f"\n• {base} (importata, {len(files)} file)")
        migrate_flat(base, files, plan, remap_files)

    # Registro: chiavi (sorgenti dentro le cartelle live) e percorsi delle trascrizioni.
    if REGISTRY.exists():
        reg = json.loads(REGISTRY.read_text())
        new, changed, dropped = {}, 0, 0
        def fix(path):
            if path is None:
                return None
            if path in remap_files:
                return remap_files[path]
            for old, nw in remap_dirs.items():
                if path.startswith(old + "/"):
                    return nw + path[len(old):]
            return path
        for key, entry in reg.items():
            if any(key.startswith(t + "/") for t in trashed) or \
               any((entry.get("transcript") or "").startswith(t + "/") for t in trashed):
                dropped += 1
                continue
            k2, t2 = fix(key), fix(entry.get("transcript"))
            if k2 != key or t2 != entry.get("transcript"):
                changed += 1
            entry = dict(entry)
            if t2 is not None:
                entry["transcript"] = t2
            new[k2] = entry
        print(f"\nRegistro: {changed} voci aggiornate, {dropped} rimosse (cartelle cestinate)")
        if args.go:
            shutil.copy2(REGISTRY, REGISTRY.with_suffix(".json.bak-migrate"))
            REGISTRY.write_text(json.dumps(new, indent=2, sort_keys=True, default=str))

    print("\nFatto." if args.go else "\nAnteprima finita: rilancia con --go per eseguire.")


if __name__ == "__main__":
    main()
