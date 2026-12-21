"""Scene recorder for the demo video.

Each scene is a function `scene(rec, T)` that drives one headless Chromium window
(site, static card, or paper pages) for `T` seconds. Real motion is captured with
Page.startScreencast; frames are timed by arrival and encoded with ffmpeg (concat
demuxer, constant 25 fps). Only the website, static cards and the compiled paper
pages are ever shown: no desktop, no terminal.

Usage (single scene, for testing):
  python3 -I scripts/demo/record.py --scene s2_try --seconds 20 --out results/demo/work/test.mp4
"""
from __future__ import annotations

import argparse
import base64
import html
import json
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import cdp  # noqa: E402
import staticserver  # noqa: E402

ROOT = HERE.parent.parent
DIST = ROOT / "frontend" / "dist" / "frontend" / "browser"
WORK = ROOT / "results" / "demo" / "work"
PUBLIC_DATA = ROOT / "frontend" / "public" / "data"  # results.json newer than the one in the older dist build
PORT = 8765
SITE = f"http://127.0.0.1:{PORT}{staticserver.PREFIX}"
FPS = 25

# ---------------------------------------------------------------- page helpers (JS)
HELPERS_JS = r"""
(() => {
  if (window.__demo) return;
  window.__demo = true;
  const cur = document.createElement('div');
  cur.id = '__cur';
  cur.style.cssText = 'position:fixed;left:-50px;top:-50px;width:22px;height:22px;z-index:2147483647;pointer-events:none;' +
    'transition:none;filter:drop-shadow(0 1px 2px rgba(0,0,0,.45))';
  cur.innerHTML = '<svg width="22" height="22" viewBox="0 0 22 22"><path d="M3 2 L3 17 L7.2 13.2 L10 19.5 L12.6 18.4 L9.9 12.2 L15.5 12 Z" fill="#fff" stroke="#111" stroke-width="1.4" stroke-linejoin="round"/></svg>';
  document.documentElement.appendChild(cur);
  window.__curTo = (x, y) => { cur.style.left = x + 'px'; cur.style.top = y + 'px'; };
  window.__scroller = () => {
    let best = null, bestH = 0;
    for (const e of document.querySelectorAll('*')) {
      if (e.scrollHeight > e.clientHeight + 4) {
        const o = getComputedStyle(e).overflowY;
        if ((o === 'auto' || o === 'scroll') && e.scrollHeight - e.clientHeight > bestH) { best = e; bestH = e.scrollHeight - e.clientHeight; }
      }
    }
    return best || document.scrollingElement;
  };
  window.__find = (sel, txt, nth) => {
    const els = [...document.querySelectorAll(sel)].filter(e => !txt || (e.innerText || e.value || e.getAttribute('aria-label') || '').trim().toLowerCase().startsWith(txt.toLowerCase()));
    const e = els[nth || 0];
    if (!e) return null;
    e.scrollIntoView({block: 'center', inline: 'nearest'});
    const r = e.getBoundingClientRect();
    return {x: r.left + r.width / 2, y: r.top + r.height / 2, w: r.width, h: r.height};
  };
})();
"""

DRAFT_JS = r"""
(() => {
  if (document.getElementById('__draft')) return;
  const d = document.createElement('div');
  d.id = '__draft';
  d.textContent = 'DRAFT';
  d.style.cssText = 'position:fixed;top:10px;right:12px;z-index:2147483646;pointer-events:none;font:700 13px/1 sans-serif;' +
    'letter-spacing:.14em;color:#fff;background:rgba(190,40,40,.85);padding:5px 9px;border-radius:4px';
  document.documentElement.appendChild(d);
})();
"""


CHAPTER_JS = r"""
(t => {
  document.getElementById('__chap')?.remove();
  const d = document.createElement('div'); d.id = '__chap'; d.textContent = t;
  d.style.cssText = 'position:fixed;right:22px;bottom:22px;z-index:2147483645;pointer-events:none;font:600 17px/1 system-ui,sans-serif;' +
    'color:#f3f7fa;background:rgba(15,23,32,.82);border:1px solid rgba(255,255,255,.14);padding:10px 16px;border-radius:999px;' +
    'letter-spacing:.02em;opacity:0;animation:__chap 4.2s ease forwards';
  const st = document.createElement('style');
  st.textContent = '@keyframes __chap{0%{opacity:0;transform:translateY(8px)}10%{opacity:1;transform:none}80%{opacity:1}100%{opacity:0}}';
  document.documentElement.append(st, d);
})
"""


class Rec:
    """One Chromium window plus a frame collector."""

    def __init__(self, facts: dict, draft: bool = True):
        self.facts = facts
        self.draft = draft
        WORK.mkdir(parents=True, exist_ok=True)
        self.srv = staticserver.serve(DIST, PORT, extra={"/demo-assets/": WORK / "assets",
                                                         staticserver.PREFIX + "data/": PUBLIC_DATA})
        self.c = cdp.Chrome()
        self.c.connect()
        self.c.setup()
        self.frames: list[tuple[float, bytes]] = []
        self.t0 = 0.0
        self.T = 0.0
        self.mx, self.my = 640.0, 360.0

    # -- lifecycle -------------------------------------------------------
    def close(self) -> None:
        self.c.quit()
        self.srv.shutdown()

    def _on_frame(self, data: bytes, _ts: float) -> None:
        self.frames.append((time.monotonic(), data))

    def begin(self, T: float) -> None:
        if getattr(self, "chapter", None):
            self.c.js(CHAPTER_JS + "(" + json.dumps(self.chapter) + ")")
        self.frames = []
        self.T = T
        self.t0 = time.monotonic()
        shot = self.c.call("Page.captureScreenshot", {"format": "jpeg", "quality": 85})
        self.frames.append((self.t0, base64.b64decode(shot["data"])))
        self.c.start_screencast(self._on_frame)

    def finish(self, out: Path) -> None:
        self.c.pump_until(self.t0 + self.T)
        self.c.stop_screencast()
        d = out.with_suffix("")
        d.mkdir(parents=True, exist_ok=True)
        lst = []
        t_end = self.t0 + self.T
        for i, (t, data) in enumerate(self.frames):
            if t >= t_end:
                break
            nxt = self.frames[i + 1][0] if i + 1 < len(self.frames) else t_end
            dur = max(0.001, min(nxt, t_end) - t)
            p = d / f"f{i:05d}.jpg"
            p.write_bytes(data)
            lst.append(f"file '{p}'\nduration {dur:.4f}")
        lst.append(f"file '{d / f'f{len(lst) - 1:05d}.jpg'}'")  # concat demuxer quirk: repeat last
        (d / "list.txt").write_text("\n".join(lst) + "\n")
        subprocess.run(
            ["nice", "-n", "10", "ffmpeg", "-y", "-loglevel", "error", "-threads", "1", "-f", "concat", "-safe", "0",
             "-i", str(d / "list.txt"), "-vf", f"fps={FPS},scale={cdp.W}:{cdp.H},format=yuv420p",
             "-t", f"{self.T:.3f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-threads", "1",
             str(out)], check=True)
        for f in d.glob("f*.jpg"):
            f.unlink()

    def at(self, frac: float) -> None:
        """Wait (receiving frames) until `frac` of the scene length has passed."""
        self.c.pump_until(self.t0 + self.T * frac)

    # -- page setup ------------------------------------------------------
    def inject(self) -> None:
        self.c.js(HELPERS_JS)
        if self.draft:
            self.c.js(DRAFT_JS)

    def open_site(self, route: str = "", settle: float = 1.8, analyst: bool = False) -> None:
        self.c.navigate(SITE, settle=1.0)
        if analyst:
            self.c.js("try{sessionStorage.setItem('flowwatch.user','analyst')}catch(e){}")
        else:
            self.c.js("try{sessionStorage.removeItem('flowwatch.user')}catch(e){}")
        self.c.js(f"location.hash='#/{route}'")
        self.c.call("Page.reload")
        self.c.pump(settle)
        self.inject()

    def goto(self, route: str, settle: float = 1.2) -> None:
        self.c.js(f"location.hash='#/{route}'")
        self.c.pump(settle)

    def card(self, html_doc: str, settle: float = 0.6) -> None:
        url = "data:text/html;base64," + base64.b64encode(html_doc.encode()).decode()
        self.c.call("Page.navigate", {"url": url})
        self.c.pump(settle)
        if self.draft:
            self.c.js(DRAFT_JS)

    # -- human-like input ------------------------------------------------
    def move(self, x: float, y: float, dur: float = 0.55) -> None:
        n = max(6, int(dur / 0.03))
        x0, y0 = self.mx, self.my
        for i in range(1, n + 1):
            k = i / n
            k = k * k * (3 - 2 * k)  # ease in-out
            px, py = x0 + (x - x0) * k, y0 + (y - y0) * k
            self.c.js(f"window.__curTo&&window.__curTo({px:.1f},{py:.1f})")
            self.c.mouse("mouseMoved", px, py)
            self.c.pump(dur / n)
        self.mx, self.my = x, y

    def click(self, sel: str, text: str = "", nth: int = 0, pause: float = 0.25) -> bool:
        r = self.c.js(f"window.__find({json.dumps(sel)},{json.dumps(text)},{nth})")
        if not r:
            return False
        self.c.pump(0.2)  # let the scroll settle
        r = self.c.js(f"window.__find({json.dumps(sel)},{json.dumps(text)},{nth})")
        self.move(r["x"], r["y"])
        self.c.mouse("mousePressed", r["x"], r["y"], "left", 1)
        self.c.pump(0.08)
        self.c.mouse("mouseReleased", r["x"], r["y"], "left", 1)
        self.c.pump(pause)
        return True

    def hover(self, sel: str, text: str = "", nth: int = 0) -> bool:
        r = self.c.js(f"window.__find({json.dumps(sel)},{json.dumps(text)},{nth})")
        if not r:
            return False
        self.c.pump(0.2)
        r = self.c.js(f"window.__find({json.dumps(sel)},{json.dumps(text)},{nth})")
        self.move(r["x"], r["y"])
        return True

    def scroll(self, to: float | str, dur: float = 2.0) -> None:
        """Smooth scroll of the page's scroll container to `to` px (or 'end')."""
        start = self.c.js("window.__scroller().scrollTop")
        maxv = self.c.js("window.__scroller().scrollHeight - window.__scroller().clientHeight")
        target = maxv if to == "end" else min(float(to), maxv)
        n = max(4, int(dur / 0.04))
        for i in range(1, n + 1):
            k = i / n
            k = k * k * (3 - 2 * k)
            self.c.js(f"window.__scroller().scrollTop={start + (target - start) * k:.1f}")
            self.c.pump(dur / n)

    def slide(self, label: str, value: float, dur: float = 1.2) -> None:
        """Move the range slider next to `label` to `value` in small steps."""
        js = """(label)=>{const els=[...document.querySelectorAll('*')].filter(e=>e.children.length<4&&(e.innerText||'').trim().startsWith(label));
          for(const e of els){let p=e;for(let i=0;i<5&&p;i++,p=p.parentElement){const s=p.querySelector('input[type=range]');if(s){s.scrollIntoView({block:'center'});const r=s.getBoundingClientRect();return {x:r.left+r.width/2,y:r.top+r.height/2,v:+s.value,min:+s.min,max:+s.max,step:+s.step||1}}}}return null}"""
        info = self.c.js(f"({js})({json.dumps(label)})")
        if not info:
            return
        self.c.pump(0.2)
        info = self.c.js(f"({js})({json.dumps(label)})")
        self.move(info["x"], info["y"])
        set_js = """(label,val)=>{const els=[...document.querySelectorAll('*')].filter(e=>e.children.length<4&&(e.innerText||'').trim().startsWith(label));
          for(const e of els){let p=e;for(let i=0;i<5&&p;i++,p=p.parentElement){const s=p.querySelector('input[type=range]');if(s){
            const set=Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set;set.call(s,String(val));
            s.dispatchEvent(new Event('input',{bubbles:true}));s.dispatchEvent(new Event('change',{bubbles:true}));return true}}}return false}"""
        n = max(5, int(dur / 0.05))
        for i in range(1, n + 1):
            v = info["v"] + (value - info["v"]) * i / n
            self.c.js(f"({set_js})({json.dumps(label)},{v})")
            self.c.pump(dur / n)


# ---------------------------------------------------------------- cards
CARD_CSS = """
*{box-sizing:border-box}html,body{margin:0;height:100%}
body{background:#0f1720;color:#e8eef3;font-family:'Inter','Segoe UI',system-ui,sans-serif;display:flex;align-items:center;justify-content:center}
.wrap{width:1080px;animation:in .9s ease both}
@keyframes in{from{opacity:0;transform:translateY(14px)}to{opacity:1;transform:none}}
.kick{color:#5fb7d4;font-weight:600;letter-spacing:.12em;text-transform:uppercase;font-size:15px;margin-bottom:14px}
h1{font-size:50px;line-height:1.12;margin:0 0 26px;font-weight:700}
ul{list-style:none;margin:0;padding:0}
li{font-size:26px;line-height:1.35;padding:14px 0 14px 26px;border-left:4px solid #0b6e8f;margin:0 0 14px;background:rgba(255,255,255,.04);border-radius:0 8px 8px 0;opacity:0;animation:in .8s ease forwards}
li b{color:#9fd8ea;font-weight:600}
li small{display:block;color:#9aa9b6;font-size:18px;margin-top:4px}
.foot{margin-top:22px;color:#7f8e9b;font-size:17px}
"""


def card_html(kicker: str, title: str, items: list[tuple[str, str]], foot: str = "") -> str:
    lis = "".join(
        f"<li style='animation-delay:{0.5 + i * 0.7:.1f}s'><b>{html.escape(a)}</b>"
        + (f"<small>{html.escape(b)}</small>" if b else "") + "</li>"
        for i, (a, b) in enumerate(items)
    )
    return (f"<!doctype html><meta charset=utf-8><style>{CARD_CSS}</style><div class=wrap>"
            f"<div class=kick>{html.escape(kicker)}</div><h1>{html.escape(title)}</h1><ul>{lis}</ul>"
            f"<div class=foot>{html.escape(foot)}</div></div>")


def pct(x: float, nd: int = 1) -> str:
    return f"{x * 100:.{nd}f}%"


# ---------------------------------------------------------------- scenes
def s1_intro(r: Rec, T: float) -> None:
    f = r.facts
    r.card(card_html(
        "Flowwatch · research demo", "Can an intrusion detector be trusted, and acted on?",
        [("The base study", f"reports about {f['base_acc']} accuracy and a false-positive rate of {f['base_fpr']}"),
         ("Our replication", f"the same model flags {pct(f['repl_fpr_A'])} of normal flows on the official test file"),
         ("Two papers", "a calibrated, abstaining detector, then a safe automatic response layer")]))
    r.begin(T)
    r.at(1.0)


def s2_overview(r: Rec, T: float) -> None:
    r.open_site("")
    r.begin(T)
    r.hover("main a", "Open Live traffic")
    r.at(0.30)
    r.scroll(380, dur=max(1.5, T * 0.35))
    r.at(0.80)
    r.scroll("end", dur=max(1.0, T * 0.15))
    r.at(1.0)


def s2_try(r: Rec, T: float) -> None:
    r.open_site("try")
    r.begin(T)
    r.at(0.05)
    r.click("button", "Normal traffic")
    r.at(0.20)
    r.click("button", "DoS")
    r.at(0.38)
    r.scroll(420, dur=min(2.0, T * 0.10))  # the "why" contributions
    r.at(0.55)
    r.scroll(0, dur=1.0)
    r.click("button", "Exploits")
    r.at(0.70)
    r.slide("Source TTL", 31, dur=1.3)
    r.at(0.82)
    r.scroll(420, dur=min(2.0, T * 0.10))
    r.at(1.0)


def s2_live(r: Rec, T: float) -> None:
    r.open_site("live")
    r.begin(T)
    r.at(0.18)  # sample traffic is running
    r.click("button", "Replay dataset")
    r.at(0.45)
    r.scroll(300, dur=1.5)
    r.at(0.60)
    r.scroll(0, dur=1.0)
    r.click("button", "This PC")  # opens the consent dialog; capture is NOT started
    r.at(0.92)
    r.click("button", "Cancel")
    r.at(1.0)


def s2_alerts(r: Rec, T: float) -> None:
    r.open_site("alerts")
    r.begin(T)
    r.at(0.20)
    r.click("button", "Open")
    r.at(0.45)
    r.click("main a", "Attack")  # first alert, opens the detail page with the reasons
    r.at(0.65)
    r.scroll("end", dur=max(1.5, T * 0.25))
    r.at(1.0)


def s2_prevention(r: Rec, T: float) -> None:
    r.open_site("prevention", analyst=True)
    r.begin(T)
    r.at(0.12)
    r.hover("button", "Dry run")
    r.at(0.25)
    r.click("button", "198.51.100.11")
    r.at(0.40)
    r.scroll("end", dur=max(1.5, T * 0.2))
    r.at(0.62)
    r.click("button", "Approve")  # a suggestion, still a dry run
    r.at(0.78)
    r.click("button", "Undo")  # every action can be undone
    r.at(1.0)


def s2_results(r: Rec, T: float) -> None:
    r.open_site("results")
    r.begin(T)
    r.at(0.15)
    r.scroll("end", dur=max(2.0, T * 0.7))
    r.at(1.0)


def s2_method(r: Rec, T: float) -> None:
    r.open_site("method")
    r.begin(T)
    r.at(0.20)
    r.scroll("end", dur=max(2.0, T * 0.65))
    r.at(1.0)


def s3_stack(r: Rec, T: float) -> None:
    r.card(card_html(
        "How it is built and run", "A small DevOps stack around the model",
        [("Docker Compose", "web, PHP gateway and Python scoring service on one private network"),
         ("Continuous integration", "GitHub Actions: separate workflows for the front end, the PHP backend and the ML service, and an end-to-end gate"),
         ("Cloud", "one Ubuntu server on AWS EC2, a Security Group that opens only the needed ports"),
         ("Ansible", "the same playbook run twice: the first run changes, the second changes nothing")]))
    r.begin(T)
    r.at(1.0)


# paper pages: (search pattern in page text, region) ; region = (zoom, focus_y 0..1 of the page)
PAPER_STEPS = {
    "p1": [("Abstract", 1.9, 0.0), ("Fig. 1. Overview", 1.6, 0.0), ("Fig. 2. False-alarm", 1.7, 0.1),
           ("TABLE III", 1.9, 0.05), ("Fig. 5. Deletion", 1.6, 0.0), ("IMITATIONS", 1.9, 0.0)],
    "p2": [("Abstract", 1.9, 0.0), ("Fig. 1. Overview", 1.6, 0.0), ("TABLE III", 1.9, 0.05),
           ("Fig. 2. Trade-off", 1.6, 0.1), ("IMITATIONS", 1.9, 0.0)],
}


def paper_scene(key: str):
    def scene(r: Rec, T: float) -> None:
        pages = r.facts["paper_pages"][key]  # list of (png name, zoom, y)
        n = len(pages)
        imgs = "".join(
            f"<img class=pg id=p{i} src='{SITE.rsplit('/', 2)[0]}/demo-assets/{name}'>" for i, (name, _z, _y) in enumerate(pages)
        )
        doc = f"""<!doctype html><meta charset=utf-8><style>
        html,body{{margin:0;height:100%;background:#1a1f27;overflow:hidden}}
        .stage{{position:absolute;inset:0;display:flex;justify-content:center}}
        .pg{{position:absolute;top:0;height:720px;width:auto;opacity:0;transform-origin:50% 0;box-shadow:0 8px 40px rgba(0,0,0,.55);
             transition:opacity .7s ease, transform 1s ease}}
        .cap{{position:absolute;left:0;right:0;bottom:0;padding:12px 24px;background:rgba(15,23,32,.82);color:#dbe6ee;font:600 20px system-ui,sans-serif}}
        </style><div class=stage>{imgs}</div><div class=cap id=cap></div>"""
        # images are http, so the page itself is served too (a data: page could not load them)
        (WORK / "assets" / f"scene_{key}.html").write_text(doc)
        r.c.navigate(f"http://127.0.0.1:{PORT}/demo-assets/scene_{key}.html", settle=0.8)
        if r.draft:
            r.c.js(DRAFT_JS)
        r.begin(T)
        label = r.facts["paper_label"][key]
        seg = 1.0 / n
        for i, (name, zoom, y) in enumerate(pages):
            r.c.js(f"""(()=>{{document.querySelectorAll('.pg').forEach(e=>{{e.style.opacity=0}});
               const e=document.getElementById('p{i}');e.style.transition='none';e.style.transform='scale(1)';e.offsetWidth;
               e.style.opacity=1;
               document.getElementById('cap').textContent={json.dumps(label + "  ·  page " + name.split("-")[1].split(".")[0].lstrip("0"))};}})()""")
            r.c.pump(0.9)
            ty = -(720 * (zoom - 1)) * y * 1.0
            dur = max(1.0, (seg * T) - 1.2)
            r.c.js(f"""(()=>{{const e=document.getElementById('p{i}');e.style.transition='transform {dur:.2f}s ease-in-out';
               e.style.transform='translateY({ty:.0f}px) scale({zoom})';}})()""")
            r.at((i + 1) * seg)
        r.at(1.0)
    return scene


GH = "https://github.com/SE-Muhammad-Shamoil/unsw-nb15-replication"


def web_scene(steps):
    """Real pages of the project's public GitHub repository, recorded live: steps = [(path, scroll_px | 'end' | text-to-find), ...]."""
    def scene(r: Rec, T: float) -> None:
        r.c.navigate(GH + steps[0][0], settle=2.5)
        r.inject()
        r.begin(T)
        n = len(steps)
        for i, (path, where) in enumerate(steps):
            if i:
                r.c.navigate(GH + path, settle=2.5)
                r.inject()
            seg_end = (i + 1) / n
            r.at(i / n + 0.08 / n)
            dur = max(1.5, T / n * 0.6)
            if isinstance(where, str) and where != "end":
                r.c.js("(()=>{const h=[...document.querySelectorAll('h1,h2,h3')].find(e=>e.innerText.includes(%s));"
                       "if(h){window.scrollTo({top:h.getBoundingClientRect().top+scrollY-90,behavior:'smooth'})}})()" % json.dumps(where))
            else:
                r.scroll(where, dur=dur)
            r.at(seg_end)
    return scene


CI_SHOTS = [("ci_backend-ci.png", "Backend CI: Composer, lint, PHPStan and PHPUnit pass"),
            ("ci_frontend-ci.png", "Frontend CI: Angular lint, tests and build pass"),
            ("ci_ml-ci.png", "ML service CI: Python tests pass"),
            ("ci_integration-e2e.png", "Integration and end-to-end gate: Docker Compose stack passes, site deployed")]


def s3_ci(r: Rec, T: float) -> None:
    import shutil
    (WORK / "assets").mkdir(parents=True, exist_ok=True)
    for name, _c in CI_SHOTS:
        shutil.copy(ROOT / "docs" / "evidence" / name, WORK / "assets" / name)
    base = f"http://127.0.0.1:{PORT}/demo-assets/"
    imgs = "".join(f"<img class=pg id=c{i} src='{base}{n}'>" for i, (n, _c) in enumerate(CI_SHOTS))
    doc = f"""<!doctype html><meta charset=utf-8><style>
    html,body{{margin:0;height:100%;background:#0f1720;overflow:hidden}}
    .pg{{position:absolute;top:0;left:50%;height:680px;transform:translateX(-50%);opacity:0;transition:opacity .7s ease;box-shadow:0 8px 40px rgba(0,0,0,.55)}}
    .cap{{position:absolute;left:0;right:0;bottom:0;padding:12px 24px;background:rgba(15,23,32,.9);color:#dbe6ee;font:600 22px system-ui,sans-serif}}
    </style>{imgs}<div class=cap id=cap></div>"""
    (WORK / "assets" / "scene_ci.html").write_text(doc)
    r.c.navigate(f"http://127.0.0.1:{PORT}/demo-assets/scene_ci.html", settle=0.8)
    if r.draft:
        r.c.js(DRAFT_JS)
    r.begin(T)
    n = len(CI_SHOTS)
    for i, (_n, cap) in enumerate(CI_SHOTS):
        r.c.js(f"""(()=>{{document.querySelectorAll('.pg').forEach(e=>{{e.style.opacity=0}});
           document.getElementById('c{i}').style.opacity=1;document.getElementById('cap').textContent={json.dumps(cap)};}})()""")
        r.at((i + 1) / n)
    r.at(1.0)


def s5_live(r: Rec, T: float) -> None:
    f = r.facts
    r.card(card_html(
        "Live capture, a limited pilot", "What happened on a real PC",
        [("Setup", f"about {f['live_hours']:.1f} hours of ordinary use on the author's own computer; headers only, no packet contents, counts only"),
         ("Result", f"{f['live_flows']:,} flows scored: {pct(f['live_attack'])} labelled attack, {pct(f['live_review'])} sent to review, {pct(f['live_normal'])} normal"),
         ("Reading", f"{pct(f['live_unreliable'])} of flows were marked unreliable by the model itself; the 2015 lab model needs recalibration on local traffic"),
         ("Status", "a negative result, reported as such; no accuracy claim is made for live traffic")]))
    r.begin(T)
    r.at(1.0)


SCENES = {
    "s1_intro": s1_intro, "s2_overview": s2_overview, "s2_try": s2_try, "s2_live": s2_live,
    "s2_alerts": s2_alerts, "s2_prevention": s2_prevention, "s2_results": s2_results,
    "s2_method": s2_method, "s3_stack": s3_stack,
    "s4_paper1": paper_scene("p1"), "s5_paper2": paper_scene("p2"),
}


def s6_future(r: Rec, T: float) -> None:
    r.card(card_html(
        "What is left", "Future work",
        [("Live capture", "a 3.5-hour pilot on one PC, negative; a longer, multi-network benign study is the next step"),
         ("Real networks", "both papers test on benchmark traffic and generated streams, not on production traffic"),
         ("The analyst", "the recommender is judged against our own rubric; people have not tested it")]))
    r.begin(T)
    r.at(1.0)


SCENES["s1_intro"] = web_scene([("/blob/main/README.md", 500)])
SCENES["s3_stack"] = web_scene([("/blob/main/compose.yaml", "end"), ("/blob/main/.github/workflows/integration-e2e.yml", "end"),
                                ("/blob/main/ansible/install_monitoring.yml", "end"), ("/blob/main/docs/evidence/ansible_run2.txt", "end")])
SCENES["s3_ci"] = web_scene([("/actions/runs/50755563730", 200), ("/actions/runs/50755563726", 200), ("/actions/runs/50780036391", 200), ("/actions/runs/50846719606", 200)])
SCENES["s5_live"] = web_scene([("/blob/main/docs/live_pilot.md", "end"), ("/blob/main/results/live/benign5h/aggregate.json", "end")])
SCENES["s6_future"] = web_scene([("/blob/main/README.md", "Research contribution"), ("/blob/main/README.md", "Research manuscripts")])


def render_pdf_pages(pdf: Path, key: str, steps) -> list[tuple[str, float, float]]:
    """Find the page for each pattern, render it with pdftoppm (170 dpi jpeg). Returns (file, zoom, y)."""
    out = WORK / "assets"
    out.mkdir(parents=True, exist_ok=True)
    npages = int([ln.split()[-1] for ln in subprocess.run(["pdfinfo", str(pdf)], capture_output=True, text=True).stdout.splitlines()
                  if ln.startswith("Pages:")][0])
    texts = {}
    for p in range(1, npages + 1):
        texts[p] = subprocess.run(["pdftotext", "-f", str(p), "-l", str(p), "-layout", str(pdf), "-"],
                                  capture_output=True, text=True).stdout
    picks, seen = [], set()
    for pat, zoom, y in steps:
        pg = next((p for p in range(1, npages + 1) if (pat == "Abstract" and p == 1) or (pat != "Abstract" and pat in texts[p])), None)
        if pg is None or pg in seen:
            continue
        seen.add(pg)
        picks.append((pg, zoom, y))
    res = []
    for pg, zoom, y in picks:
        base = out / f"{key}-{pg:02d}"
        subprocess.run(["nice", "-n", "10", "pdftoppm", "-jpeg", "-jpegopt", "quality=85", "-r", "170", "-f", str(pg), "-l", str(pg),
                        "-singlefile", str(pdf), str(base)], check=True)
        res.append((f"{key}-{pg:02d}.jpg", zoom, y))
    return res


def prepare_paper_facts(facts: dict, keys: list[str]) -> None:
    pdfs = {"p1": ROOT / "paper/paper1/main.pdf", "p2": ROOT / "paper/paper2/main.pdf"}
    labels = {"p1": "Paper 1 · calibrated, abstaining, explainable detector", "p2": "Paper 2 · safe automatic prevention"}
    for k in keys:
        facts.setdefault("paper_pages", {})[k] = render_pdf_pages(pdfs[k], k, PAPER_STEPS[k])
        facts.setdefault("paper_label", {})[k] = labels[k]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--scene", required=True, choices=sorted(SCENES))
    ap.add_argument("--seconds", type=float, default=15)
    ap.add_argument("--out", required=True)
    ap.add_argument("--facts", default=str(WORK / "facts.json"))
    a = ap.parse_args()
    facts = json.loads(Path(a.facts).read_text()) if Path(a.facts).exists() else {}
    prepare_paper_facts(facts, [{"s4_paper1": "p1", "s5_paper2": "p2"}[a.scene]] if a.scene in ("s4_paper1", "s5_paper2") else [])
    r = Rec(facts)
    try:
        SCENES[a.scene](r, a.seconds)
        r.finish(Path(a.out))
    finally:
        r.close()


if __name__ == "__main__":
    main()
