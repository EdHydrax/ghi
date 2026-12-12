"""v2.0 theme catalogue. Each theme = style archetype + 5-colour palette [bg, fg, accent1, accent2, accent3].
Store themes are bought with coins; crate themes only drop from lucky blocks. No AI."""

STORE_THEMES = [
    ("site_motorsport", "Motorsport", "motorsport", 2500, ["#0d0e11", "#f0f2f5", "#ff3c00", "#24e058", "#00d4ff"]),
    ("site_pitlane", "Pit Lane", "motorsport", 1800, ["#101214", "#eef0f3", "#ffd400", "#ff3c00", "#3fa9ff"]),
    ("site_crt_amber", "Amber CRT", "terminal", 700, ["#120a00", "#ffd9a0", "#ffb000", "#ff6a00", "#ffe08a"]),
    ("site_phosphor", "Green Phosphor", "terminal", 700, ["#020b05", "#c8ffd8", "#33ff66", "#00cc44", "#99ffbb"]),
    ("site_gameboy", "Pocket Pea", "pixel", 900, ["#0f380f", "#e0f8d0", "#9bbc0f", "#c4f0c2", "#8bac0f"]),
    ("site_arcade", "Coin-Op", "pixel", 1100, ["#0b0b1e", "#fdfdfd", "#ffde00", "#ff2a2a", "#2ad4ff"]),
    ("site_win98", "Silver 98", "win98", 1400, ["#c0c0c0", "#000000", "#000080", "#800080", "#008080"]),
    ("site_swiss", "Swiss Poster", "swiss", 1200, ["#f2efe6", "#111111", "#e30613", "#0047ab", "#111111"]),
    ("site_bauhaus", "Bauhaus", "swiss", 1200, ["#f5f0e1", "#1a1a1a", "#d92b2b", "#1f4fb0", "#c99a00"]),
    ("site_blueprint", "Blueprint", "blueprint", 1000, ["#0b2a5b", "#e6f0ff", "#7fd1ff", "#ffffff", "#ffd166"]),
    ("site_graph", "Graph Paper", "blueprint", 900, ["#f7f9fc", "#1b2b44", "#2563eb", "#e11d48", "#0e7490"]),
    ("site_bubbletea", "Bubble Tea", "pastel", 1000, ["#fff4e8", "#2b1d16", "#e0507a", "#2f9e57", "#2b7fa8"]),
    ("site_mintchoc", "Mint Choc", "pastel", 1000, ["#e6fff4", "#2a1a12", "#0f8f6e", "#6b3e26", "#c46a00"]),
    ("site_chrome", "Liquid Chrome", "chrome", 2000, ["#0e1014", "#eef2f7", "#c7d2e0", "#ff3db5", "#5ad1ff"]),
    ("site_y2kblue", "Y2K Ice Blue", "chrome", 1600, ["#06142b", "#e8f2ff", "#6fb6ff", "#c0f0ff", "#ff6ad5"]),
    ("site_aqua", "Aqua Bubble", "glass", 1500, ["#062a3a", "#e9fbff", "#46e0ff", "#7bffcf", "#b3f0ff"]),
    ("site_lavender", "Lavender Haze", "glass", 1300, ["#1a1530", "#f3eeff", "#c9a7ff", "#ff9ecd", "#9ad7ff"]),
    ("site_synth", "Synth Rider", "neon", 1100, ["#0d0221", "#fbe9ff", "#ff2a6d", "#05d9e8", "#f9c80e"]),
    ("site_toxic", "Toxic Spill", "neon", 800, ["#07100a", "#eaffe0", "#c6ff00", "#ff6b00", "#00ffa3"]),
    ("site_cherry", "Cherry Cola", "neon", 800, ["#1a0508", "#ffecee", "#ff2d55", "#ffb300", "#ff8fa3"]),
]

CRATE_THEMES = {
    "common": [
        ("ltd_th_akiba", "Akihabara Neon", "neon", ["#0a0614", "#fdeeff", "#ff2fd6", "#00f0ff", "#fff200"]),
        ("ltd_th_miami", "Miami Nights", "neon", ["#120624", "#fff0fb", "#ff5fa2", "#2de2e6", "#fcd34d"]),
        ("ltd_th_lime", "Lime Soda", "neon", ["#071006", "#f2ffe8", "#a3ff12", "#12ffb0", "#ffe600"]),
        ("ltd_th_dosblue", "DOS Blue", "terminal", ["#0000aa", "#ffffff", "#ffff55", "#55ffff", "#ff55ff"]),
        ("ltd_th_c64", "Commodore", "pixel", ["#352879", "#e8e6ff", "#a8f07a", "#ff9a9a", "#9fd3e0"]),
        ("ltd_th_nes", "Console Grey", "pixel", ["#1d1d1d", "#f2f2f2", "#ff3344", "#bdbdbd", "#ffd23f"]),
        ("ltd_th_notebook", "School Notebook", "blueprint", ["#fbfaf4", "#1d2a3a", "#2f6fde", "#d6334f", "#1d8a5c"]),
        ("ltd_th_peach", "Peach Ring", "pastel", ["#fff1ea", "#33211a", "#d9542f", "#b7791f", "#2c7a73"]),
        ("ltd_th_sky", "Sky Day", "glass", ["#e8f6ff", "#0d2a3d", "#1475c2", "#00876b", "#5b4bd6"]),
        ("ltd_th_rust", "Rust Belt", "swiss", ["#efe6dc", "#1e1410", "#b5471b", "#2e5e4e", "#9a6b10"]),
        ("ltd_th_ocean", "Deep Ocean", "glass", ["#021526", "#e2f3ff", "#3ec1d3", "#7ae582", "#ffd166"]),
        ("ltd_th_forest", "Pine Forest", "neon", ["#06130c", "#e7f8ec", "#4ade80", "#facc15", "#38bdf8"]),
        ("ltd_th_slate", "Slate Office", "swiss", ["#1c2026", "#eef1f5", "#4f8cff", "#ff6b6b", "#ffd166"]),
        ("ltd_th_news", "Newsprint", "swiss", ["#f4f1ea", "#141414", "#141414", "#c8102e", "#555555"]),
        ("ltd_th_rally", "Rally Stage", "motorsport", ["#14110d", "#f4efe6", "#ffb100", "#e03a1e", "#4fc3f7"]),
    ],
    "rare": [
        ("ltd_th_nurb", "Nurburgring Wet", "motorsport", ["#0b0f12", "#e9eef2", "#00d4ff", "#24e058", "#ffd400"]),
        ("ltd_th_gulf", "Gulf Livery", "motorsport", ["#0e1a24", "#f4f8fb", "#ff7a00", "#8fd3f4", "#ffffff"]),
        ("ltd_th_lemans", "Le Mans Night", "motorsport", ["#07080c", "#f1f1f1", "#ff2a2a", "#ffd000", "#3ad1ff"]),
        ("ltd_th_desk98", "Desktop 98", "win98", ["#c0c0c0", "#000000", "#000080", "#006b6b", "#800000"]),
        ("ltd_th_xp", "Bliss XP", "glass", ["#0a3d91", "#f3f8ff", "#5fdc5f", "#ffcc00", "#9dd3ff"]),
        ("ltd_th_vhs", "VHS Tape", "terminal", ["#0a0a12", "#f0f0ff", "#ff3366", "#33ffcc", "#ffee33"]),
        ("ltd_th_tokyo", "Tokyo Drift", "neon", ["#09070f", "#f7f2ff", "#ff3df2", "#3dffec", "#ffb03d"]),
        ("ltd_th_candy", "Candy Shop", "pastel", ["#fff0f6", "#2d1424", "#d61f7a", "#6a3de8", "#00806e"]),
        ("ltd_th_sakura", "Sakura", "pastel", ["#fff3f6", "#3a1f2b", "#c9306b", "#3f8f44", "#a8406a"]),
        ("ltd_th_cobalt", "Cobalt Draft", "blueprint", ["#0a1f44", "#dde9ff", "#5cc8ff", "#ffe066", "#ff7b9c"]),
        ("ltd_th_titan", "Titanium", "chrome", ["#16181d", "#eef0f3", "#aab4c3", "#4fd1c5", "#f6ad55"]),
        ("ltd_th_glacier", "Glacier Glass", "glass", ["#071a24", "#eafcff", "#8be9fd", "#c3f0ff", "#ff9ad5"]),
        ("ltd_th_mainframe", "Mainframe", "terminal", ["#0c0700", "#ffe8c2", "#ffa31a", "#ffd480", "#ff5e3a"]),
    ],
    "epic": [
        ("ltd_th_cyber", "Cyberpunk Glitch", "neon", ["#0a0a0f", "#f5f5f5", "#fcee0a", "#ff003c", "#00f0ff"]),
        ("ltd_th_mall", "Mall Fountain", "chrome", ["#1b0b2e", "#ffeefe", "#ff9de2", "#7afcff", "#feff9c"]),
        ("ltd_th_circuit", "Circuit Board", "terminal", ["#03140b", "#d6ffe6", "#00ff88", "#ffcc00", "#00c2ff"]),
        ("ltd_th_dream", "Dreamcast Swirl", "glass", ["#f2f5f8", "#1a1f26", "#e25a00", "#1d5fe0", "#00877c"]),
        ("ltd_th_memphis", "Memphis '86", "pastel", ["#fff8e1", "#1a1a1a", "#e0225f", "#0083a3", "#b38600"]),
        ("ltd_th_poster", "Gig Poster", "swiss", ["#ffe600", "#111111", "#d42400", "#0026c4", "#111111"]),
        ("ltd_th_atari", "Woodgrain 2600", "pixel", ["#2b1a0e", "#f5e6c8", "#ff9a1f", "#ff6b4a", "#ffd479"]),
        ("ltd_th_apex", "Apex Predator", "motorsport", ["#0a0b0d", "#f2f4f7", "#c6ff00", "#ff3c00", "#00e0ff"]),
        ("ltd_th_touge", "Midnight Touge", "motorsport", ["#06070b", "#eef0ff", "#ff2fb9", "#00e5ff", "#ffe600"]),
        ("ltd_th_mars", "Mars Base", "blueprint", ["#2a0e06", "#ffe9dc", "#ff7a3d", "#ffd29e", "#7fe3ff"]),
        ("ltd_th_holo", "Hologram", "chrome", ["#0b0d18", "#f2f6ff", "#9ef0ff", "#ffa6f4", "#c3ff9e"]),
    ],
    "legendary": [
        ("ltd_th_fm4", "FM4 Telemetry", "motorsport", ["#0b0c10", "#f0f2f5", "#ff3c00", "#24e058", "#00d4ff"]),
        ("ltd_th_gold24", "24K Chrome", "chrome", ["#120d02", "#fff6db", "#ffcc33", "#ffe9a3", "#ff8a00"]),
        ("ltd_th_station", "Deep Space Station", "blueprint", ["#02030a", "#e8ecff", "#8ab4ff", "#ff8adf", "#7affd4"]),
        ("ltd_th_noir", "Neon Noir", "neon", ["#050505", "#f5f5f5", "#ff0044", "#ffffff", "#00e5ff"]),
        ("ltd_th_kaiju", "Kaiju Arcade", "pixel", ["#0e0018", "#fff0ff", "#ff00e6", "#00ff9c", "#ffe100"]),
        ("ltd_th_aurora", "Aurora Glass", "glass", ["#03141c", "#e9fff8", "#45ff8f", "#7ad7ff", "#c79bff"]),
        ("ltd_th_silver", "Silver Surfer", "win98", ["#d4d0c8", "#000000", "#0a246a", "#5a3d8a", "#800000"]),
    ],
    "mythic": [
        ("ltd_th_champion", "World Champion", "motorsport", ["#090909", "#ffffff", "#ffd700", "#ff2800", "#ffffff"]),
        ("ltd_th_source", "The Source", "terminal", ["#000000", "#d0ffd0", "#00ff41", "#ffffff", "#00c21d"]),
        ("ltd_th_prism", "Prism Break", "chrome", ["#07070c", "#ffffff", "#ff4fd8", "#4ff0ff", "#fff94f"]),
        ("ltd_th_founder", "Founder's Edition", "neon", ["#000000", "#ffffff", "#b6ff00", "#ff2fb9", "#00e5ff"]),
    ],
}

CRATE_SUPPLY = {"common": 300, "rare": 120, "epic": 40, "legendary": 12, "mythic": 4}


def _pattern(style):
    return {"chrome": "chrome", "glass": "chrome", "pixel": "checker", "terminal": "stripes",
            "blueprint": "dots", "motorsport": "stripes"}.get(style, "solid")


def store_theme_items():
    return [
        {"id": tid, "slot": "site", "name": name, "price": price, "value": c[2], "alt": c[0],
         "pattern": _pattern(style), "theme": {"style": style, "c": c}}
        for tid, name, style, price, c in STORE_THEMES
    ]


def crate_theme_items():
    out = []
    for rarity, rows in CRATE_THEMES.items():
        for tid, name, style, c in rows:
            out.append({"id": tid, "slot": "site", "name": name, "rarity": rarity,
                        "supply": CRATE_SUPPLY[rarity], "value": c[2], "alt": c[0],
                        "pattern": _pattern(style), "theme": {"style": style, "c": c}})
    return out


LEGACY_STYLES = {
    "site_default": "neon", "site_mono": "terminal", "site_vapor": "neon", "site_matrix": "terminal",
    "site_sunset": "neon", "site_ice": "glass", "site_bubblegum": "pastel", "site_gold": "chrome",
    "site_papaya": "motorsport", "ltd_site_frutiger": "glass", "ltd_site_wii": "glass", "ltd_site_flat": "swiss",
    "ltd_site_xbox": "chrome", "ltd_site_playstation": "chrome", "ltd_site_edward": "neon",
}


def theme_style(item: dict):
    return (item.get("theme") or {}).get("style") or LEGACY_STYLES.get(item["id"])
