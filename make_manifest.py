"""HordeSMP manifest üretici.

content/ klasöründeki mods, resourcepacks, shaderpacks, config dosyalarını tarar,
her dosya için boyut + sha256 hesaplar ve manifest.json üretir.

İsteğe bağlı modlar (oyuncu launcher'da kutuyu işaretlerse inen modlar):
    content/optional/<grup>/dosya.jar   ->  oyuncuda mods/dosya.jar
Grup klasörünün adı, config.json'daki optional_mods içindeki "id" ile aynı olmalı.

Kullanım (GitHub repo, dosyalar repoda content/ altında):
    python make_manifest.py --base https://raw.githubusercontent.com/KULLANICI/REPO/main/content

Kullanım (GitHub Releases, tüm dosyalar tek düz listede):
    python make_manifest.py --base https://github.com/KULLANICI/REPO/releases/download/v1 --flat
"""
import argparse, hashlib, json, sys
from pathlib import Path
from urllib.parse import quote

DIRS = ["mods", "resourcepacks", "shaderpacks", "config"]
MANAGED = ["mods", "resourcepacks"]
SKIP = ("BURAYA_AT", ".gitkeep", ".part")

# Bu dosyalar repodan değil GitHub Releases'tan indirilir (etiket: dosyalar).
# Listeye eklediğin dosyayı önce o release'e yükle.
RELEASE_BASE = "https://github.com/emrepvpyedek1-bit/Emoqqe/releases/download/dosyalar"
RELEASE_FILES = {"webcam-neoforge-4.4.1-26.3.jar", "theabyss-neoforge-1.1.0.jar"}


def sha256_of(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for ch in iter(lambda: f.read(1 << 20), b""):
            h.update(ch)
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True, help="Dosyaların indirileceği temel adres (sonda / olmasın)")
    ap.add_argument("--content", default="content", help="İçerik klasörü (varsayılan: content)")
    ap.add_argument("--out", default="manifest.json", help="Çıktı dosyası (varsayılan: manifest.json)")
    ap.add_argument("--flat", action="store_true", help="URL'de alt klasör kullanma, sadece dosya adı (GitHub Releases için)")
    a = ap.parse_args()

    root = Path(a.content)
    if not root.is_dir():
        sys.exit("HATA: '%s' klasörü bulunamadı. Bu scripti HordeLauncher klasöründe çalıştır." % a.content)
    base = a.base.rstrip("/")

    files, seen_names, seen_paths = [], {}, {}

    def add(f, path, group=None):
        src_rel = f.relative_to(root).as_posix()
        if path in seen_paths:
            sys.exit("HATA: Aynı yola iki dosya düşüyor: %s (%s ve %s)" % (path, seen_paths[path], src_rel))
        seen_paths[path] = src_rel
        if a.flat:
            if f.name in seen_names:
                sys.exit("HATA: --flat modunda aynı isimli iki dosya var: %s ve %s" % (seen_names[f.name], src_rel))
            seen_names[f.name] = src_rel
            if " " in f.name:
                print("UYARI: '%s' adında boşluk var, GitHub Releases boşlukları noktaya çevirir. Dosya adını değiştir." % f.name)
            url = base + "/" + quote(f.name)
        else:
            url = base + "/" + quote(src_rel)
        if f.name in RELEASE_FILES:
            url = RELEASE_BASE + "/" + quote(f.name)
        size = f.stat().st_size
        if "raw.githubusercontent.com" in base and size > 95 * 1024 * 1024:
            print("UYARI: %s %d MB, GitHub repo dosya sınırı 100 MB. Releases + --flat kullan." % (src_rel, size // 1048576))
        e = {"path": path, "url": url, "size": size, "sha256": sha256_of(f)}
        if group:
            e["optional"] = group
        files.append(e)

    for d in DIRS:
        if not (root / d).exists():
            continue
        for f in sorted((root / d).rglob("*")):
            if f.is_file() and not any(s in f.name for s in SKIP):
                add(f, f.relative_to(root).as_posix())

    opt_root = root / "optional"
    if opt_root.exists():
        for g in sorted(p for p in opt_root.iterdir() if p.is_dir()):
            for f in sorted(g.rglob("*")):
                if f.is_file() and not any(s in f.name for s in SKIP):
                    add(f, "mods/" + f.relative_to(g).as_posix(), group=g.name)

    if not files:
        sys.exit("HATA: content klasöründe hiç dosya bulunamadı.")

    manifest = {"managed_dirs": MANAGED, "files": files}
    Path(a.out).write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    total = sum(f["size"] for f in files) / 1048576
    print("Bitti: %s (%d dosya, %.1f MB)" % (a.out, len(files), total))
    for f in files:
        print("  ", f["path"], ("  [isteğe bağlı: %s]" % f["optional"]) if f.get("optional") else "")


if __name__ == "__main__":
    main()
