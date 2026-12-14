#!/usr/bin/env python3
"""Build index.html for Recognized Research in Philosophy (RRIP) from the files in data/, settings.json and template.html.

Usage:  python3 build.py

Writes index.html to the folder above this one (the root of the website) and
review/affiliations.csv in this folder, and prints warnings
about anything in the data that looks wrong. Uses only the Python standard library.
"""
import html
import csv, json, html, os, re, sys
from collections import OrderedDict, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
WARNINGS = []

def warn(msg):
    WARNINGS.append(msg)

def read(name):
    path = os.path.join(DATA, name)
    with open(path, encoding="utf-8-sig", newline="") as f:
        rows = [{k.strip(): (v or "").strip() for k, v in r.items() if k} for r in csv.DictReader(f)]
    return [r for r in rows if any(r.values())]

def year(v, where):
    if v == "forthcoming":
        return v
    try:
        return int(v)
    except ValueError:
        warn(f"{where}: “{v}” is not a year")
        return 0

settings = json.load(open(os.path.join(HERE, "settings.json"), encoding="utf-8"))
FIRST = int(settings["first_year"])

# ------------------------------------------------------------------ departments
departments = OrderedDict()
for r in read("departments.csv"):
    if r["department"] in departments:
        warn(f"departments.csv: “{r['department']}” is listed twice")
    if r["phd"] not in ("yes", "no", "ma"):
        warn(f"departments.csv: phd for “{r['department']}” should be yes, no, or ma (highest degree an MA)")
    departments[r["department"]] = r

def has_phd(dept):
    return dept in departments and departments[dept]["phd"] == "yes"

# ------------------------------------------------------------------ people
people = {}
lookup = {}
for r in read("people.csv"):
    name = r["name"]
    names = [name] + [a.strip() for a in r["also_known_as"].split(";") if a.strip()]
    for n in names:
        if n in lookup:
            warn(f"people.csv: the name “{n}” appears more than once")
        lookup[n] = name
    if r["department"] and r["department"] not in departments:
        warn(f"people.csv: {name}’s department “{r['department']}” isn’t in departments.csv (check the spelling)")
    people[name] = r

used = defaultdict(set)  # person -> sources where they appear

def person(printed, source):
    key = lookup.get(printed)
    if key is None:
        warn(f"{source}: “{printed}” isn’t in people.csv, so they get no credit")
        return None
    used[key].add(source)
    return people[key]

def credit(printed, source):
    """Return (department or None, note) for a credited source entry."""
    p = person(printed, source)
    if p is None:
        return None, ""
    d = p["department"]
    if d and has_phd(d):
        return d, ""
    if d:
        return None, p["note"] or f"{d} (no PhD program)"
    return None, p["note"]

def dumps(v):
    return json.dumps(v, ensure_ascii=False)

out = {}

# ------------------------------------------------------------------ Philosopher's Annual
sel = read("philosophers_annual.csv")
SELECTIONS = [{"v": r["volume"], "y": year(r["year"], "philosophers_annual.csv"), "a": r["authors"]} for r in sel]
indiv = OrderedDict()
for s in SELECTIONS:
    for n in s["a"].split(", "):
        p = person(n.strip(), "philosophers_annual.csv")
        if p is None:
            continue
        e = indiv.setdefault(p["name"], {"p": p["name"], "vols": []})
        e["vols"].append(s["v"])
AUTHORS = []
for name, e in indiv.items():
    d = people[name]["department"]
    if not d:
        continue
    AUTHORS.append({"p": name, "s": len(e["vols"]), "d": d, "c": has_phd(d), "st": "Active",
                    "v": ", ".join(e["vols"]), "n": "", "u": ""})
AUTHORS.sort(key=lambda a: (-a["s"], a["d"], a["p"]))
pa_tot = defaultdict(lambda: [0, 0])
for a in AUTHORS:
    if a["c"]:
        pa_tot[a["d"]][0] += a["s"]
        pa_tot[a["d"]][1] += 1
rk = sorted(pa_tot.items(), key=lambda kv: (-kv[1][0], -kv[1][1], kv[0]))
RANKING, prev, rank = [], None, 0
for i, (d, (cr, n)) in enumerate(rk):
    if cr != prev:
        rank, prev = i + 1, cr
    RANKING.append({"Rank": rank, "Department": d, "Selection credits": cr, "Philosophers counted": n})
RANKING = [r for r in RANKING if r["Selection credits"] >= 2]
out["RANKING_DATA"], out["AUTHORS_DATA"], out["SELECTIONS_DATA"] = RANKING, AUTHORS, SELECTIONS

vols = list(OrderedDict.fromkeys(s["v"] for s in SELECTIONS))
years = [s["y"] for s in SELECTIONS]
top = [r for r in RANKING if r["Selection credits"] >= 2]
top_rank = max(r["Rank"] for r in top)
tie = sum(1 for r in top if r["Rank"] == top_rank)
WORDS = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty twenty-one twenty-two twenty-three twenty-four twenty-five".split()
values = {
    "pa_first_vol": vols[0], "pa_last_vol": vols[-1], "pa_years": f"{min(years)}–{max(years)}",
    "pa_nsel": len(SELECTIONS), "pa_nvol": len(vols), "pa_nvol_word": WORDS[len(vols)] if len(vols) < len(WORDS) else len(vols),
    "pa_top_rank": top_rank,
    "pa_top_meta": f"{len(top)} departments with two or more credits",
}

# ------------------------------------------------------------------ Sanders
SP_POINTS = {"Winner", "Runner-up", "Honorable mention"}
CREDITS, RECIP = [], OrderedDict()
_sp_early = 0
for r in read("sanders_prizes.csv"):
    if year(r["year"], "sanders_prizes.csv") < FIRST:
        _sp_early += 1
        continue
    if r["result"] not in SP_POINTS:
        warn(f"sanders_prizes.csv: result “{r['result']}” for {r['recipient']} should be Winner, Runner-up, or Honorable mention")
    CREDITS.append({"p": r["recipient"], "z": r["prize"], "y": year(r["year"], "sanders_prizes.csv"), "r": r["result"]})
    if r["recipient"] not in RECIP:
        d, n = credit(r["recipient"], "sanders_prizes.csv")
        RECIP[r["recipient"]] = {"p": r["recipient"], "d": d, "n": n}
out["SP_RECIPIENTS"], out["SP_CREDITS"] = list(RECIP.values()), CREDITS
values["sp_first"] = min(c["y"] for c in CREDITS)
values["sp_last"] = max(c["y"] for c in CREDITS)

# ------------------------------------------------------------------ Book prizes
info = read("book_prize_info.csv")
out["BOOK_PRIZE_INFO"] = [[r["prize"], r["short_name"], r["description"]] for r in info]
known = {r["prize"] for r in info}
BOOKS = []
for r in read("book_prizes.csv"):
    if r["prize"] not in known:
        warn(f"book_prizes.csv: prize “{r['prize']}” isn’t in book_prize_info.csv")
    kind = {"Winner": "W", "Honorable mention": "HM"}.get(r["result"])
    if kind is None:
        warn(f"book_prizes.csv: result “{r['result']}” for {r['recipient']} should be Winner or Honorable mention")
        kind = "HM"
    d, n = credit(r["recipient"], "book_prizes.csv")
    BOOKS.append([r["prize"], year(r["year"], "book_prizes.csv"), r["recipient"], kind, r["book"], d, n])
out["BOOK_PRIZES"] = BOOKS
values["bk_last"] = max(b[1] for b in BOOKS)

# ------------------------------------------------------------------ Citations
CITES = []
for r in read("citations.csv"):
    y = year(r["year"], "citations.csv")
    auth = []
    for n in [a.strip() for a in r["authors"].split(";") if a.strip()]:
        if y < FIRST:
            person(n, "citations.csv")
            auth.append([n, None, f"Published before {FIRST}"])
        else:
            d, why = credit(n, "citations.csv")
            auth.append([n, d, why])
    lists = [int(x) for x in r["on_lists"].split(";") if x.strip()]
    CITES.append({"t": r["title"], "y": y, "a": auth, "l": lists})
out["CITE_ARTICLES"] = CITES
values["ct_last"] = max(max(c["l"]) for c in CITES)

# ------------------------------------------------------------------ Stanford Encyclopedia of Philosophy
SEP = []
_sep_cut = f"{FIRST}-01-01"
_sep_out = 0
for r in read("sep_entries.csv"):
    _latest = max(r.get("first_published", ""), r.get("revised", ""))
    if not _latest:
        warn(f"sep_entries.csv: no publication date for {r['entry']}")
    elif _latest < _sep_cut:
        _sep_out += 1
        continue
    auth = []
    for n in [a.strip() for a in r["authors"].split(";") if a.strip()]:
        d, why = credit(n, "sep_entries.csv")
        auth.append([n, d, why])
    SEP.append({"s": r["entry"], "t": r["title"] or r["entry"].replace("-", " "), "a": auth})
out["SEP_ENTRIES"] = SEP
values["sep_entries"] = len(SEP)
values["sep_excluded"] = _sep_out
values["sep_cutoff_text"] = str(FIRST)
if _sep_out == 0:
    values["sep_window_note"] = "Every current entry meets that test, since the Encyclopedia keeps its entries under revision."
else:
    values["sep_window_note"] = f"This leaves out {_sep_out:,} of the Encyclopedia’s {len(SEP) + _sep_out:,} current {'entry' if len(SEP) + _sep_out == 1 else 'entries'}."
values["sep_as_of"] = settings.get("sep_as_of", settings["as_of"])

# ------------------------------------------------------------------ The Cycle
JOURNALS = ["Phil Review", "Noûs", "Mind", "PPR", "J. Phil"]
cyclers = read("cyclers.csv")
papers = defaultdict(lambda: OrderedDict())
for r in read("cycle_papers.csv"):
    if r["journal"] not in JOURNALS:
        warn(f"cycle_papers.csv: journal “{r['journal']}” should be one of {', '.join(JOURNALS)}")
    cyc = papers[r["cycler"]].setdefault(int(r["cycle"]), OrderedDict())
    if r["journal"] in cyc:
        warn(f"cycle_papers.csv: {r['cycler']}’s cycle {r['cycle']} has two {r['journal']} papers")
    cyc[r["journal"]] = {"j": r["journal"], "t": r["title"], "y": year(r["year"], "cycle_papers.csv"),
                         "r": r["citation"], "u": r["link"]}
CY, totals = [], defaultdict(int)
listed = {c["cycler"] for c in cyclers}
for name in papers:
    if name not in listed:
        warn(f"cycle_papers.csv: {name} has papers but no row in cyclers.csv")
for c in cyclers:
    name = c["cycler"]
    p = person(name, "cyclers.csv")
    d = p["department"] if p else ""
    cycles = [papers[name][k] for k in sorted(papers[name])]
    for k, cy in zip(sorted(papers[name]), cycles):
        if len(cy) != 5:
            warn(f"cycle_papers.csv: {name}’s cycle {k} has {len(cy)} papers, not 5")
    if not cycles:
        warn(f"cyclers.csv: {name} has no papers in cycle_papers.csv")
    old = [all(isinstance(x["y"], int) for x in cy.values()) and max(x["y"] for x in cy.values()) < FIRST for cy in cycles]
    if d and has_phd(d) and old.count(False):
        totals[d] += old.count(False)
    CY.append({"p": name, "u": c["website"], "d": d, "cycles": cycles, "old": old})
out["CY_CYCLERS"] = CY
out["CYCLE_TOTALS"] = dict(sorted(totals.items(), key=lambda kv: (-kv[1], kv[0])))
out["CY_WOMEN"] = [c["cycler"] for c in cyclers if c["woman"].lower() == "yes"]
out["CY_REGION"] = {d: r["region"] for d, r in departments.items() if r["region"]}
out["CY_URLS"] = {d: r["website"] for d, r in departments.items() if r["website"]}
for c in CY:
    if c["d"] and not departments.get(c["d"], {}).get("region"):
        warn(f"departments.csv: {c['d']} needs a region for the Cycle page’s demographics")
out["AGG_NON_PHD"] = [d for d, r in departments.items() if r["phd"] != "yes"]

esc = lambda x: html.escape(str(x), quote=True)
def link(url, text):
    return f'<a style="text-decoration:none;" class="journal-link" href="{esc(url)}">{text}</a>' if url else text
cards = []
for c in CY:
    blocks = []
    for k, cy in enumerate(c["cycles"]):
        arts = "".join(f"""
        <div class="article">
            <span class="journal">{esc(a['j'])}</span>
            <span class="title">{link(a['u'], esc(a['t'] + ' ' + a['r']))}</span>
        </div>""" for a in cy.values())
        note = f'<span class="cycle-old"> · completed before {FIRST}, not counted</span>' if c["old"][k] else ""
        blocks.append(f"""
    <div class="cycle-block">
        <div class="cycle-label">Cycle {k + 1:02d}{note}</div>{arts}
    </div>""")
    cards.append(f"""<div class="philosopher-card">
    <span class="p-name">{link(c['u'], esc(c['p']))}</span>
    <span class="p-dept">{esc(c['d'])}</span>{''.join(blocks)}
</div>
""")
values["cycle_cards"] = "\n".join(cards)

# Topic breakdown: one area per distinct paper, so co-authored papers count once
_topic, _seen = defaultdict(int), set()
for r in read("cycle_papers.csv"):
    key = (r["title"].strip().lower(), r["journal"])
    if key in _seen:
        continue
    _seen.add(key)
    if not r.get("area", "").strip():
        warn(f"cycle_papers.csv: “{r['title']}” needs an area")
        continue
    _topic[r["area"].strip()] += 1
_tn = sum(_topic.values())
_tmax = max(_topic.values()) if _topic else 1
values["cycle_topic_n"] = _tn
_months = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
def _longdate(d):
    y, m, dd = d.split("-")
    return f"{_months[int(m) - 1]} {int(dd)}, {y}"
values["changelog"] = "\n".join(
    f'            <li><span class="vh-date">{_longdate(r["date"])}</span> {r["change"]}</li>'
    for r in sorted(read("changelog.csv"), key=lambda r: r["date"], reverse=True))

values["cycle_topics"] = "\n".join(
    f'''            <div class="topic-bar-row">
                <span class="topic-bar-label">{html.escape(a)}</span>
                <div class="topic-bar-track"><div class="topic-bar-fill" style="width: {round(100 * n / _tmax)}%;"></div></div>
                <span class="topic-bar-value">{round(100 * n / _tn)}%</span>
            </div>'''
    for a, n in sorted(_topic.items(), key=lambda kv: (-kv[1], kv[0])))

# ------------------------------------------------------------------ PGR and APDA
pgr = []
for r in read("pgr.csv"):
    if r["department"] not in departments:
        warn(f"pgr.csv: “{r['department']}” isn’t in departments.csv")
    pgr.append([int(r["rank"]), r["department"], float(r["mean"])])
out["PGR_2024"] = pgr
apda = []
for r in read("apda.csv"):
    if r["department"] and r["department"] not in departments:
        warn(f"apda.csv: “{r['department']}” isn’t in departments.csv")
    apda.append([r["program"], r["department"] or None, r["rate"] or None])
out["APDA_2025"] = apda
values["apda_listed"] = len(apda)

ORD = {4: "fourth", 5: "fifth", 6: "sixth", 7: "seventh", 8: "eighth", 9: "ninth", 10: "tenth", 11: "eleventh", 12: "twelfth",
       13: "thirteenth", 14: "fourteenth", 15: "fifteenth", 16: "sixteenth", 17: "seventeenth", 18: "eighteenth",
       19: "nineteenth", 20: "twentieth"}
n_prog = int(settings["apda_programs"])
values["field_size"] = int(round(n_prog, -1))
values["top20_share"] = ORD.get(round(n_prog / 20), f"{round(n_prog / 20)}th")
values["top25_share"] = ORD.get(round(n_prog / 25), f"{round(n_prog / 25)}th")
values["top10_share"] = ORD.get(round(n_prog / 10), f"{round(n_prog / 10)}th")

# ------------------------------------------------------------------ MA programs
# Departments whose highest philosophy degree is the MA (phd = "ma"), credited from the same six sources.
MA_SET = {d for d, r in departments.items() if r["phd"] == "ma"}
_ma = OrderedDict()
def _ma_add(printed, src, label, pts=1):
    key = lookup.get(printed.strip())
    if key is None:
        return
    d = people[key]["department"]
    if d not in MA_SET:
        return
    e = _ma.setdefault(d, {"d": d, "r": departments[d]["region"], "s": defaultdict(float), "p": OrderedDict()})
    e["s"][src] += pts
    e["p"].setdefault(key, []).append([src, label, pts])
for c in CY:
    for k, cy in enumerate(c["cycles"]):
        if not c["old"][k]:
            yrs = [x["y"] for x in cy.values() if isinstance(x["y"], int)]
            _ma_add(c["p"], "cycle", f"Cycle completed {max(yrs) if yrs else 'forthcoming'}")
for x in SELECTIONS:
    for n in x["a"].split(", "):
        _ma_add(n, "pa", f"Philosopher’s Annual, volume {x['v']} ({x['y']})")
for c in CREDITS:
    _ma_add(c["p"], "sanders", f"{c['z']} prize, {c['r'].lower()} ({c['y']})", 1 if c["r"] == "Winner" else 0.5)
for b in BOOKS:
    if b[1] >= FIRST:
        _ma_add(b[2], "books", f"<em>{html.escape(b[4])}</em>, {b[0]}{' honorable mention' if b[3] == 'HM' else ''} ({b[1]})", 1 if b[3] == "W" else 0.5)
for a in CITES:
    if a["y"] >= FIRST:
        for n, _, _ in a["a"]:
            _ma_add(n, "cites", f"“{html.escape(a['t'])}” ({a['y']})")
for e in SEP:
    for n, _, _ in e["a"]:
        _ma_add(n, "sep", f'<a class="journal-link" href="https://plato.stanford.edu/entries/{e["s"]}/">{html.escape(e["t"])}</a>')
_keys = ["cycle", "pa", "sanders", "books", "cites", "sep"]
_mx = {k: max([e["s"][k] for e in _ma.values()] + [0]) for k in _keys}
MA_DEPTS = []
for e in _ma.values():
    score = sum((e["s"][k] / _mx[k] * 100) if _mx[k] else 0 for k in _keys) / len(_keys)
    MA_DEPTS.append({"d": e["d"], "r": e["r"], "u": departments[e["d"]]["website"], "s": {k: e["s"][k] for k in _keys if e["s"][k]},
                     "c": round(score, 1), "p": [[n, items] for n, items in e["p"].items()]})
MA_DEPTS.sort(key=lambda e: (-e["c"], e["d"]))
for d in sorted(MA_SET - set(_ma)):
    warn(f"departments.csv: MA department “{d}” has no credited items")
out["MA_DEPTS"] = MA_DEPTS
values["ma_depts"] = len(MA_DEPTS)
values["ma_people"] = sum(len(e["p"]) for e in MA_DEPTS)

# ------------------------------------------------------------------ fill the template
for k, v in settings.items():
    values.setdefault(k, v)
t = open(os.path.join(HERE, "template.html"), encoding="utf-8").read()
def fill(m):
    key = m.group(1)
    if key.startswith("json:"):
        return dumps(out[key[5:]])
    if key not in values:
        sys.exit(f"template.html uses {{{{{key}}}}}, but nothing supplies it")
    return str(values[key])
page = re.sub(r"\{\{([A-Za-z0-9_:]+)\}\}", fill, t)
OUT = os.path.join(os.path.dirname(HERE), "index.html")
open(OUT, "w", encoding="utf-8").write(page)

# ------------------------------------------------------------------ affiliation review list
os.makedirs(os.path.join(HERE, "review"), exist_ok=True)
with open(os.path.join(HERE, "review", "affiliations.csv"), "w", encoding="utf-8", newline="") as f:
    w = csv.writer(f)
    w.writerow(["name", "department", "note", "appears_in"])
    for name, r in sorted(people.items(), key=lambda kv: (kv[1]["department"] == "", kv[1]["department"], kv[0])):
        if used[name] and (r["department"] or r["note"]):
            w.writerow([name, r["department"], r["note"], "; ".join(sorted(s.replace(".csv", "") for s in used[name]))])

print(f"Wrote {OUT} ({len(page):,} characters).")
if WARNINGS:
    print(f"\n{len(WARNINGS)} warning(s):")
    for m in WARNINGS:
        print("  -", m)
else:
    print("No warnings.")
