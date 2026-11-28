import os, sys, json, shutil, threading, subprocess, hashlib, uuid, urllib.request
from pathlib import Path
import customtkinter as ctk
import minecraft_launcher_lib as mll

BASE = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).parent
CFG = json.loads((BASE / "config.json").read_text(encoding="utf-8"))
NAME = CFG["launcher_name"]
ROOT = Path(os.getenv("APPDATA", str(Path.home()))) / ("." + NAME)
GAME = ROOT / "game"
SETTINGS = ROOT / "settings.json"
CONTENT = BASE / "content"
MCV = CFG["minecraft_version"]
MANIFEST_URL = CFG.get("manifest_url", "").strip()
UA = {"User-Agent": NAME + "-Launcher"}

ctk.set_appearance_mode("dark")
RED, RED_H = "#c0392b", "#e74c3c"


def load_settings():
    try:
        return json.loads(SETTINGS.read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_settings(d):
    ROOT.mkdir(parents=True, exist_ok=True)
    SETTINGS.write_text(json.dumps(d), encoding="utf-8")


def offline_uuid(name):
    h = bytearray(hashlib.md5(("OfflinePlayer:" + name).encode()).digest())
    h[6] = (h[6] & 0x0F) | 0x30
    h[8] = (h[8] & 0x3F) | 0x80
    return str(uuid.UUID(bytes=bytes(h)))


def find_java():
    for exe in ("java.exe", "java"):
        for p in (GAME / "runtime").rglob(exe):
            return str(p)
    return None


MAVEN = "https://maven.neoforged.net/releases/net/neoforged/neoforge"


def install_neoforge(status):
    v = CFG["neoforge_version"]
    if not v:
        api = "https://maven.neoforged.net/api/maven/latest/version/releases/net/neoforged/neoforge?filter=" + MCV + "."
        with urllib.request.urlopen(api, timeout=30) as r:
            v = json.loads(r.read().decode())["version"]
    status("NeoForge %s indiriliyor..." % v)
    jar = ROOT / ("neoforge-%s-installer.jar" % v)
    urllib.request.urlretrieve("%s/%s/neoforge-%s-installer.jar" % (MAVEN, v, v), str(jar))
    prof = GAME / "launcher_profiles.json"
    if not prof.exists():
        prof.write_text('{"profiles":{},"version":3}', encoding="utf-8")
    java = find_java() or "java"
    status("NeoForge kuruluyor (birkaç dakika sürebilir)...")
    flags = 0x08000000 if os.name == "nt" else 0
    r = subprocess.run([java, "-jar", str(jar), "--installClient", str(GAME)],
                       capture_output=True, text=True, creationflags=flags)
    if r.returncode != 0:
        raise RuntimeError("NeoForge installer hatası: " + (r.stdout + r.stderr)[-300:])
    jar.unlink(missing_ok=True)


def find_installed_version():
    vdir = GAME / "versions"
    if vdir.exists():
        for d in sorted(vdir.iterdir(), reverse=True):
            if "neoforge" in d.name.lower() and (d / (d.name + ".json")).exists():
                if not CFG["neoforge_version"] or CFG["neoforge_version"] in d.name:
                    return d.name
    return None


def sync_dir(sub, delete_extra):
    src, dst = CONTENT / sub, GAME / sub
    if not src.exists():
        return
    dst.mkdir(parents=True, exist_ok=True)
    names = set()
    for f in src.rglob("*"):
        if f.is_file():
            rel = f.relative_to(src)
            names.add(rel)
            t = dst / rel
            t.parent.mkdir(parents=True, exist_ok=True)
            if not t.exists() or t.stat().st_size != f.stat().st_size or int(t.stat().st_mtime) < int(f.stat().st_mtime):
                shutil.copy2(f, t)
    if delete_extra:
        for f in list(dst.rglob("*")):
            if f.is_file() and f.relative_to(dst) not in names:
                f.unlink()


def sync_content():
    sync_dir("mods", True)
    sync_dir("resourcepacks", True)
    sync_dir("shaderpacks", False)
    sync_dir("config", False)


def http_json(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read().decode("utf-8"))


def sha256_of(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for ch in iter(lambda: f.read(1 << 20), b""):
            h.update(ch)
    return h.hexdigest()


def download(url, dest, on_chunk=None):
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(dest.name + ".part")
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=60) as r, open(tmp, "wb") as out:
        while True:
            ch = r.read(1 << 16)
            if not ch:
                break
            out.write(ch)
            if on_chunk:
                on_chunk(len(ch))
    os.replace(tmp, dest)


def sync_manifest(m, status, progress):
    files = m.get("files", [])
    if not files:
        raise RuntimeError("Manifest boş, güncelleme iptal edildi.")
    managed = m.get("managed_dirs", ["mods", "resourcepacks"])
    root = GAME.resolve()
    wanted = {}
    for e in files:
        t = (GAME / e["path"]).resolve()
        if root not in t.parents:
            raise RuntimeError("Manifestte geçersiz yol: " + e["path"])
        wanted[t] = e
    status("Dosyalar kontrol ediliyor...")
    todo = []
    for t, e in wanted.items():
        if t.exists() and t.stat().st_size == e["size"] and sha256_of(t) == e["sha256"]:
            continue
        todo.append((t, e))
    total = sum(e["size"] for _, e in todo) or 1
    done = [0]

    def tick(n):
        done[0] += n
        progress(done[0] / total)

    for i, (t, e) in enumerate(todo, 1):
        status("İndiriliyor (%d/%d): %s" % (i, len(todo), t.name))
        download(e["url"], t, tick)
        if sha256_of(t) != e["sha256"]:
            t.unlink(missing_ok=True)
            raise RuntimeError("Dosya bozuk indi (hash uyuşmuyor): " + t.name)
    for d in managed:
        base = GAME / d
        if base.exists():
            for f in list(base.rglob("*")):
                if f.is_file() and f.resolve() not in wanted:
                    f.unlink()
    progress(1)


def update_content(st, status, progress):
    if MANIFEST_URL:
        try:
            m = http_json(MANIFEST_URL)
        except Exception:
            m = None
        if m:
            sync_manifest(m, status, progress)
            st["manifest_synced"] = True
            return
        if st.get("manifest_synced"):
            status("Güncelleme listesine ulaşılamadı, mevcut dosyalarla açılıyor...")
            return
        status("Liste alınamadı, paket içindeki dosyalar kullanılıyor...")
    sync_content()


def ensure_options(st):
    opt = GAME / "options.txt"
    lang = CFG.get("language", "tr_tr")
    if not opt.exists():
        packs = ['"vanilla"'] + ['"file/%s"' % p.name for p in sorted((GAME / "resourcepacks").glob("*"))]
        opt.write_text('lang:%s\nresourcePacks:[%s]\n' % (lang, ",".join(packs)), encoding="utf-8")
        st["lang_done"] = True
        return
    if st.get("lang_done"):
        return
    lines = opt.read_text(encoding="utf-8", errors="ignore").splitlines()
    out, found = [], False
    for l in lines:
        if l.startswith("lang:"):
            out.append("lang:" + lang)
            found = True
        else:
            out.append(l)
    if not found:
        out.append("lang:" + lang)
    opt.write_text("\n".join(out) + "\n", encoding="utf-8")
    st["lang_done"] = True


class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title(NAME + " Launcher")
        self.geometry("820x480")
        self.resizable(False, False)
        self.st = load_settings()
        bg = BASE / "assets" / "background.png"
        if bg.exists():
            from PIL import Image
            img = ctk.CTkImage(Image.open(bg), size=(820, 480))
            ctk.CTkLabel(self, image=img, text="").place(x=0, y=0, relwidth=1, relheight=1)
        panel = ctk.CTkFrame(self, width=330, height=480, corner_radius=0, fg_color="#14141a")
        panel.place(x=0, y=0)
        ctk.CTkLabel(panel, text=NAME, font=("Segoe UI", 38, "bold"), text_color=RED_H).place(x=30, y=30)
        ctk.CTkLabel(panel, text="Minecraft %s  •  NeoForge" % MCV, text_color="#999").place(x=32, y=85)
        ctk.CTkLabel(panel, text="Oyuncu adı").place(x=32, y=140)
        self.name = ctk.CTkEntry(panel, width=266, height=36)
        self.name.insert(0, self.st.get("name", ""))
        self.name.place(x=32, y=165)
        self.ram_v = ctk.IntVar(value=self.st.get("ram", CFG["default_ram_gb"]))
        self.ram_l = ctk.CTkLabel(panel, text="")
        self.ram_l.place(x=32, y=215)
        ctk.CTkSlider(panel, from_=2, to=16, number_of_steps=14, variable=self.ram_v, width=266,
                      command=lambda v: self.ram_l.configure(text="RAM: %d GB" % v)).place(x=32, y=245)
        self.ram_l.configure(text="RAM: %d GB" % self.ram_v.get())
        self.bar = ctk.CTkProgressBar(panel, width=266, progress_color=RED)
        self.bar.set(0)
        self.bar.place(x=32, y=345)
        self.status = ctk.CTkLabel(panel, text="", text_color="#aaa", wraplength=270, justify="left")
        self.status.place(x=32, y=360)
        self.btn = ctk.CTkButton(panel, text="", width=266, height=52, font=("Segoe UI", 18, "bold"),
                                 fg_color=RED, hover_color=RED_H, command=self.on_click)
        self.btn.place(x=32, y=405)
        self.refresh_btn()

    def installed(self):
        return bool(self.st.get("installed")) and find_installed_version() is not None

    def refresh_btn(self):
        self.btn.configure(text="OYNA" if self.installed() else "OYUNCU KUR", state="normal")

    def set_status(self, t):
        self.after(0, lambda: self.status.configure(text=t))

    def set_progress(self, p):
        self.after(0, lambda: self.bar.set(max(0, min(p, 1))))

    def cb(self):
        mx = {"v": 1}
        return {
            "setStatus": lambda t: self.set_status(t),
            "setMax": lambda m: mx.update(v=max(m, 1)),
            "setProgress": lambda p: self.after(0, lambda: self.bar.set(min(p / mx["v"], 1))),
        }

    def on_click(self):
        n = self.name.get().strip()
        if not (3 <= len(n) <= 16) or not all(c.isalnum() or c == "_" for c in n):
            self.status.configure(text="Oyuncu adı 3-16 karakter, harf/rakam/_ olmalı.")
            return
        self.st.update(name=n, ram=self.ram_v.get())
        save_settings(self.st)
        self.btn.configure(state="disabled")
        threading.Thread(target=self.work, args=(n,), daemon=True).start()

    def work(self, n):
        try:
            GAME.mkdir(parents=True, exist_ok=True)
            if not self.installed():
                self.set_status("Minecraft kuruluyor...")
                mll.install.install_minecraft_version(MCV, str(GAME), callback=self.cb())
                self.set_status("NeoForge kuruluyor...")
                install_neoforge(self.set_status)
                self.st["installed"] = True
                save_settings(self.st)
            self.set_status("Modlar ve texturepackler güncelleniyor...")
            update_content(self.st, self.set_status, self.set_progress)
            ensure_options(self.st)
            save_settings(self.st)
            ver = find_installed_version()
            opts = {"username": n, "uuid": offline_uuid(n), "token": "",
                    "jvmArguments": ["-Xmx%dG" % self.st["ram"], "-Xms1G"],
                    "gameDirectory": str(GAME)}
            if CFG.get("server_ip"):
                opts["quickPlayMultiplayer"] = CFG["server_ip"]
            j = find_java()
            if j:
                opts["executablePath"] = j.replace("java.exe", "javaw.exe") if os.name == "nt" else j
            cmd = mll.command.get_minecraft_command(ver, str(GAME), opts)
            flags = 0x08000000 if os.name == "nt" else 0
            subprocess.Popen(cmd, cwd=str(GAME), creationflags=flags)
            self.set_status("Oyun açılıyor, iyi eğlenceler!")
            self.after(0, lambda: self.bar.set(1))
        except Exception as e:
            self.set_status("Hata: %s" % e)
        finally:
            self.after(0, self.refresh_btn)


if __name__ == "__main__":
    App().mainloop()
