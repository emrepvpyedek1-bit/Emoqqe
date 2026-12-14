"""Kanlı Ay rehberi penceresi (HordeSMP launcher).

Veri: assets/kanayi.json (datapack ayarlarından çıkarıldı). Sayılar bu dosyadaki
ayarlardan hesaplanır, yani datapack değişince sadece JSON yenilenir.
"""
import customtkinter as ctk

BG, CARD, CARD2, HOVER = "#14141a", "#1c1c24", "#262631", "#34343f"
TXT, MUTED = "#e8e8ee", "#9a9aa6"
RED, RED_H, GOLD = "#c0392b", "#e74c3c", "#f1c40f"
TIER_COLORS = {0: "#2ecc71", 1: "#f39c12", 2: "#e67e22", 3: "#e74c3c"}
WRAP = 780

_win = None


# ---------------------------------------------------------------- hesaplar
def waves_schedule(cfg):
    """Baskın döngüsünü birebir taklit eder: [(tick, dalga_no, aşama), ...]"""
    sayac, bsay, asama, dn = cfg["aralik"], 0, 0, 0
    out = []
    while True:
        bsay += 1
        if bsay % cfg["asama_sure"] == 0 and bsay < cfg["sure"]:
            asama += 1
            sayac = cfg["aralik"]
        sayac += 1
        if sayac >= cfg["aralik"]:
            sayac = 0
            dn += 1
            out.append((bsay, dn, asama))
        if bsay >= cfg["sure"]:
            break
    return out


def levels(cfg, hno, stage):
    lv = max(0, hno - cfg["hbas"] + 1)
    lvs = min(lv, cfg["lmaks"])
    pcan = 100 + lvs * cfg["hp_l"] + stage * cfg["as_hp"]
    pdmg = 100 + lvs * cfg["dm_l"] + stage * cfg["as_dm"]
    phiz = 100 + lvs * cfg["sp_l"] + stage * cfg["as_sp"]
    return lv, lvs, pcan, pdmg, phiz


def per_wave(cfg, dn, lv, stage):
    a = (dn - 1) * cfg["artis"] + cfg["taban"] + lv * cfg["hartis"] + stage * cfg["as_adet"]
    a = a * cfg["adet_yuzde"] // 100
    return min(a, cfg["amaks"])


def is_open(m, hno, stage):
    return stage >= m["min_stage"] and hno >= m["min_raid"]


def shares(mobs, hno, stage):
    total = sum(m["slots"] for m in mobs)
    open_ = [m for m in mobs if is_open(m, hno, stage)]
    locked = total - sum(m["slots"] for m in open_)
    base = sum(m["slots"] for m in mobs if m["base_pool"]) or 1
    res = {}
    for m in open_:
        s = m["slots"] + (locked * m["slots"] / base if m["base_pool"] else 0)
        res[m["id"]] = s * 100.0 / total
    return res


def tier(m):
    if m["min_raid"] > 1:
        return 3
    return min(m["min_stage"], 2)


def unlock_text(m, cfg):
    parts = []
    if m["min_stage"] > 0:
        parts.append("%d. dalgadan itibaren" % (m["min_stage"] + 1))
    if m["min_raid"] > 1:
        parts.append("Gün %d baskınından itibaren" % (m["min_raid"] * cfg["arasi"]))
    return " · ".join(parts) if parts else "Baştan açık"


# ---------------------------------------------------------------- arayüz yardımcıları
def lbl(parent, text, size=13, bold=False, color=TXT, **kw):
    return ctk.CTkLabel(parent, text=text, text_color=color,
                        font=("Segoe UI", size, "bold" if bold else "normal"), **kw)


def section_card(parent, title, lines):
    f = ctk.CTkFrame(parent, fg_color=CARD2, corner_radius=10)
    f.pack(fill="x", padx=6, pady=6)
    lbl(f, title, 16, True, RED_H).pack(anchor="w", padx=14, pady=(10, 4))
    for ln in lines:
        lbl(f, "•  " + ln, 13, wraplength=WRAP, justify="left").pack(anchor="w", padx=14, pady=2)
    ctk.CTkFrame(f, height=6, fg_color="transparent").pack()
    return f


def chip(parent, text, color):
    c = ctk.CTkFrame(parent, fg_color=color, corner_radius=8)
    ctk.CTkLabel(c, text=text, text_color="#101014", font=("Segoe UI", 11, "bold")).pack(padx=8, pady=1)
    return c


def stat_box(parent, title, value, color=GOLD):
    b = ctk.CTkFrame(parent, fg_color=CARD2, corner_radius=10)
    lbl(b, title, 12, color=MUTED).pack(padx=14, pady=(8, 0))
    lbl(b, value, 20, True, color).pack(padx=14, pady=(0, 8))
    return b


def table(parent, headers, rows, widths, highlight=None, muted_rows=()):
    t = ctk.CTkFrame(parent, fg_color=CARD2, corner_radius=10)
    t.pack(fill="x", padx=6, pady=6)
    for r, row in enumerate([headers] + rows):
        head = r == 0
        bg = "#2d2d3a" if head else (RED if highlight is not None and r - 1 == highlight else "transparent")
        rf = ctk.CTkFrame(t, fg_color=bg, corner_radius=6)
        rf.pack(fill="x", padx=6, pady=(6 if head else 1, 1))
        for c, val in enumerate(row):
            color = MUTED if head or (r - 1) in muted_rows else TXT
            ctk.CTkLabel(rf, text=str(val), width=widths[c], anchor="w", text_color=color,
                         font=("Segoe UI", 12, "bold" if head else "normal")).grid(row=0, column=c, padx=6, pady=3)
    return t


# ---------------------------------------------------------------- pencere
class Guide(ctk.CTkToplevel):
    def __init__(self, parent, data):
        super().__init__(parent)
        self.title("Kanlı Ay Rehberi")
        self.geometry("940x680")
        self.minsize(860, 560)
        self.configure(fg_color=BG)
        self.cfg, self.mobs = data["config"], data["mobs"]
        self.sections = data.get("sections", {})
        self.sched = waves_schedule(self.cfg)

        head = ctk.CTkFrame(self, fg_color="transparent")
        head.pack(fill="x", padx=18, pady=(14, 4))
        lbl(head, "KANLI AY", 30, True, RED_H).pack(side="left")
        lbl(head, "   Baskın rehberi  •  datapack %s" % data.get("version", ""), 13, color=MUTED).pack(side="left", pady=(10, 0))

        tabs = ctk.CTkTabview(self, fg_color=CARD, segmented_button_fg_color=BG,
                              segmented_button_selected_color=RED, segmented_button_selected_hover_color=RED_H,
                              segmented_button_unselected_color=CARD2, segmented_button_unselected_hover_color=HOVER,
                              text_color=TXT)
        tabs.pack(fill="both", expand=True, padx=14, pady=(4, 14))
        for name in ("Sistem", "Zombiler", "Baskın Hesabı", "Ödüller"):
            tabs.add(name)

        self.fill_sections(tabs.tab("Sistem"), self.sections.get("sistem", []))
        self.fill_mobs(tabs.tab("Zombiler"))
        self.build_calc(tabs.tab("Baskın Hesabı"))
        self.fill_sections(tabs.tab("Ödüller"), self.sections.get("odul", []))
        self.after(150, self._front)

    def _front(self):
        try:
            self.lift()
            self.focus_force()
        except Exception:
            pass

    # ---- sistem / ödül sekmeleri
    def fill_sections(self, tab, sections):
        sc = ctk.CTkScrollableFrame(tab, fg_color="transparent")
        sc.pack(fill="both", expand=True)
        for s in sections:
            section_card(sc, s["title"], s["lines"])

    # ---- zombi listesi
    def fill_mobs(self, tab):
        sc = ctk.CTkScrollableFrame(tab, fg_color="transparent")
        sc.pack(fill="both", expand=True)
        lbl(sc, "Renk, türün ne zaman açıldığını gösterir: yeşil baştan, sarı 2. dalga, turuncu 3. dalga, kırmızı sonraki baskınlar.",
            12, color=MUTED, wraplength=WRAP, justify="left").pack(anchor="w", padx=8, pady=(2, 4))
        for m in sorted(self.mobs, key=lambda x: (tier(x), x["min_stage"], x["min_raid"], -x["slots"])):
            col = TIER_COLORS[tier(m)]
            f = ctk.CTkFrame(sc, fg_color=CARD2, corner_radius=10)
            f.pack(fill="x", padx=6, pady=5)
            ctk.CTkFrame(f, width=7, height=10, fg_color=col, corner_radius=4).pack(side="left", fill="y", padx=(8, 0), pady=8)
            body = ctk.CTkFrame(f, fg_color="transparent")
            body.pack(side="left", fill="both", expand=True, padx=10, pady=6)
            top = ctk.CTkFrame(body, fg_color="transparent")
            top.pack(fill="x")
            lbl(top, m["name"], 17, True).pack(side="left")
            for t in m["tags"]:
                chip(top, t, "#9aa0b5").pack(side="left", padx=(8, 0))
            dmg = "%s" % m["dmg"] if m["dmg"] is not None else ("okla" if "Menzilli" in m["tags"] else "standart")
            lbl(body, "Can %s   •   Hasar %s   •   Hız: %s   •   %s" % (m["hp"], dmg, m["speed"], unlock_text(m, self.cfg)),
                12, color=col).pack(anchor="w", pady=(2, 3))
            for ln in m["lines"]:
                lbl(body, "•  " + ln, 12, wraplength=WRAP - 40, justify="left").pack(anchor="w", pady=1)

    # ---- baskın hesabı
    def build_calc(self, tab):
        ctrl = ctk.CTkFrame(tab, fg_color="transparent")
        ctrl.pack(fill="x", pady=(0, 6))
        lbl(ctrl, "Baskın günü:", 13, color=MUTED).pack(side="left", padx=(6, 6))
        self.raids = ["Gün %d  (%d. baskın)" % (r * self.cfg["arasi"], r) for r in range(1, 21)]
        self.raid_var = ctk.StringVar(value=self.raids[0])
        ctk.CTkOptionMenu(ctrl, values=self.raids, variable=self.raid_var, width=170, command=lambda _v: self.update_calc(),
                          fg_color=CARD2, button_color=RED, button_hover_color=RED_H).pack(side="left")
        lbl(ctrl, "   Dalga:", 13, color=MUTED).pack(side="left", padx=(12, 6))
        self.stage_names = ["1. dalga", "2. dalga", "3. dalga", "4. dalga", "5. dalga"]
        self.seg = ctk.CTkSegmentedButton(ctrl, values=self.stage_names, command=lambda _v: self.update_calc(),
                                          selected_color=RED, selected_hover_color=RED_H,
                                          unselected_color=CARD2, unselected_hover_color=HOVER)
        self.seg.set(self.stage_names[0])
        self.seg.pack(side="left")
        self.out = ctk.CTkScrollableFrame(tab, fg_color="transparent")
        self.out.pack(fill="both", expand=True)
        self.update_calc()

    def update_calc(self):
        cfg = self.cfg
        for w in self.out.winfo_children():
            w.destroy()
        hno = self.raids.index(self.raid_var.get()) + 1
        stage = self.stage_names.index(self.seg.get())
        lv, lvs, pcan, pdmg, phiz = levels(cfg, hno, stage)

        waves = [w for w in self.sched if w[2] == stage]
        first, last = waves[0], waves[-1]
        a1 = per_wave(cfg, first[1], lv, stage)
        a2 = per_wave(cfg, last[1], lv, stage)
        t0 = stage * cfg["asama_sure"] // 20 // 60
        t1 = (stage + 1) * cfg["asama_sure"] // 20 // 60

        boxes = ctk.CTkFrame(self.out, fg_color="transparent")
        boxes.pack(fill="x", padx=2, pady=(2, 2))
        for i, (t, v) in enumerate((("Can", "%%%d" % pcan), ("Hasar", "%%%d" % pdmg), ("Hız", "%%%d" % phiz),
                                    ("Zombi / dalga (kişi başı)", "%d - %d" % (a1, a2) if a1 != a2 else "%d" % a1))):
            boxes.grid_columnconfigure(i, weight=1)
            stat_box(boxes, t, v).grid(row=0, column=i, padx=4, sticky="ew")

        total = sum(per_wave(cfg, w[1], lv, w[2]) for w in self.sched)
        lbl(self.out, "Bu bölüm: %d. - %d. dakika  •  dalga #%d - #%d (her 15 sn)  •  seviye %d%s"
            % (t0, t1, first[1], last[1], lv, " (çarpanlar %d'te durur)" % lvs if lv > lvs else ""),
            12, color=MUTED, wraplength=WRAP, justify="left").pack(anchor="w", padx=8, pady=(4, 0))
        lbl(self.out, "Tüm baskın boyunca kişi başı en fazla %d zombi doğar (aynı anda en fazla %d, ölenler sayılmaz)."
            % (total, cfg["maks"]), 12, color=MUTED, wraplength=WRAP, justify="left").pack(anchor="w", padx=8, pady=(0, 4))

        rows = []
        for s in range(5):
            ws = [w for w in self.sched if w[2] == s]
            _, _, c, d, h = levels(cfg, hno, s)
            x1 = per_wave(cfg, ws[0][1], lv, s)
            x2 = per_wave(cfg, ws[-1][1], lv, s)
            rows.append(["%d. dalga" % (s + 1), "%d-%d dk" % (s * 2, s * 2 + 2), len(ws),
                         "%d-%d" % (x1, x2), "%%%d" % c, "%%%d" % d, "%%%d" % h,
                         sum(per_wave(cfg, w[1], lv, s) for w in ws)])
        table(self.out, ["Bölüm", "Süre", "Dalga", "Zombi/dalga", "Can", "Hasar", "Hız", "Toplam"], rows,
              [80, 80, 60, 100, 70, 70, 70, 70], highlight=stage)

        sh = shares(self.mobs, hno, stage)
        mrows, closed = [], []
        for m in sorted(self.mobs, key=lambda x: -sh.get(x["id"], -1)):
            if m["id"] in sh:
                hp = m["hp"] * pcan // 100
                dm = ("%.1f" % (m["dmg"] * pdmg / 100.0)) if m["dmg"] is not None else ("okla" if "Menzilli" in m["tags"] else "x%.2f" % (pdmg / 100.0))
                mrows.append((m, sh[m["id"]], hp, dm))
            else:
                closed.append(m)

        lbl(self.out, "Bu bölümde gelebilecek zombiler", 15, True, RED_H).pack(anchor="w", padx=8, pady=(8, 0))
        box = ctk.CTkFrame(self.out, fg_color=CARD2, corner_radius=10)
        box.pack(fill="x", padx=6, pady=6)
        mx = max(s for _, s, _, _ in mrows)
        for m, s, hp, dm in mrows:
            r = ctk.CTkFrame(box, fg_color="transparent")
            r.pack(fill="x", padx=10, pady=2)
            ctk.CTkFrame(r, width=8, height=18, fg_color=TIER_COLORS[tier(m)], corner_radius=4).pack(side="left", padx=(0, 8))
            ctk.CTkLabel(r, text=m["name"], width=130, anchor="w", text_color=TXT, font=("Segoe UI", 13, "bold")).pack(side="left")
            bar = ctk.CTkProgressBar(r, width=170, height=10, progress_color=TIER_COLORS[tier(m)], fg_color="#34343f")
            bar.set(s / mx)
            bar.pack(side="left", padx=(4, 8))
            ctk.CTkLabel(r, text="%.1f%%" % s, width=52, anchor="w", text_color=GOLD, font=("Segoe UI", 12, "bold")).pack(side="left")
            ctk.CTkLabel(r, text="Can %d" % hp, width=70, anchor="w", text_color=TXT, font=("Segoe UI", 12)).pack(side="left")
            ctk.CTkLabel(r, text="Hasar %s" % dm, width=90, anchor="w", text_color=TXT, font=("Segoe UI", 12)).pack(side="left")
        ctk.CTkFrame(box, height=6, fg_color="transparent").pack()

        if closed:
            lbl(self.out, "Bu bölümde henüz kapalı", 14, True, MUTED).pack(anchor="w", padx=8, pady=(6, 0))
            cl = ctk.CTkFrame(self.out, fg_color=CARD2, corner_radius=10)
            cl.pack(fill="x", padx=6, pady=6)
            for m in sorted(closed, key=lambda x: (x["min_raid"], x["min_stage"])):
                lbl(cl, "•  %s  -  %s" % (m["name"], unlock_text(m, cfg)), 12, color=MUTED).pack(anchor="w", padx=12, pady=1)
            ctk.CTkFrame(cl, height=6, fg_color="transparent").pack()

        lbl(self.out, "Yüzdeler kapalı türlerin payı temel zombilere dağıtılarak hesaplanır. Hasar, ekipman bonuslarını, zırhı ve oyun zorluğunu içermez "
            "(1 puan = yarım kalp). \"okla\" yazanlar ok atar, hasarı oktan gelir.",
            11, color=MUTED, wraplength=WRAP, justify="left").pack(anchor="w", padx=8, pady=(4, 10))


def open_guide(parent, data):
    """Rehber penceresini açar (zaten açıksa öne getirir)."""
    global _win
    if _win is not None:
        try:
            if _win.winfo_exists():
                _win.lift()
                _win.focus_force()
                return
        except Exception:
            pass
    _win = Guide(parent, data)
