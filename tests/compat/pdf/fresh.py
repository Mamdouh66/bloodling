"""Take articles that nobody has looked at, by the rule in fresh.md, and score programs on them.

usage: python -I tests/compat/pdf/fresh.py select [--trial]
       python -I tests/compat/pdf/fresh.py convert NAME docling
       python -I tests/compat/pdf/fresh.py convert NAME EXE [FLAG...]
       python -I tests/compat/pdf/fresh.py score NAME... [--pairs A-B...]

`select` writes fresh.tsv next to this file. `convert` can be stopped and goes on where it was. Nothing prints the name or
the text of an article. --told takes only the scans that are not in English and tells the program their language. --trial
takes journals that are not in the sample and writes to .local-pdf.
"""
import argparse
import collections
import csv
import difflib
import hashlib
import json
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from defusedxml import ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parent))
import metrics
import run
import source_score
import sources
import upstream
from source_score import FEATURES, tokens

HERE = Path(__file__).resolve().parent
ROOT = run.LOCAL / "data/fresh"
SEED = "bloodling-beta.5"
OPEN = 'LICENSE:"CC BY" AND OPEN_ACCESS:y AND HAS_PDF:y AND IN_PMC:y'
JOURNALS = {
    "acs": "ACS Omega", "bmj": "BMJ Open", "elife": "eLife", "elsevier": "Data in Brief", "frontiers": "Frontiers in Psychology",
    "mdpi": "Sensors (Basel)", "nature": "Scientific Reports", "oxford": "Nucleic Acids Research", "peerj": "PeerJ",
    "royal": "Royal Society Open Science",
}
LANGUAGES = {"chinese": ("chi", "zh"), "french": ("fre", "fr"), "german": ("ger", "de"), "portuguese": ("por", "pt"),
             "russian": ("rus", "ru"), "spanish": ("spa", "es")}  # Russian is only for the trial.
EACH, SCANS = 4, 2
COLUMNS = ["kind", "id", "license", "pdf_sha256", "xml_sha256", "page", "start", "end"]
LANG = "{http://www.w3.org/XML/1998/namespace}lang"
# Headings after the article, in addition to those of source_score.py.
AFTER = """additional information, associated content, author information, availability of data and materials, competing interests,
conflict of interest, conflicts of interest, data availability, data availability statement, ethics statement, funding,
institutional review board statement, supplementary data, supplementary material, supplementary materials,
agradecimiento, agradecimientos, bibliografía, conflicto de interés, conflicto de intereses, conflictos de interés,
contribuciones de los autores, financiación, financiamiento, referencias, referencias bibliográficas,
agradecimentos, conflito de interesses, conflitos de interesse, contribuição dos autores, contribuições dos autores,
financiamento, fontes de financiamento, referências, referências bibliográficas,
danksagung, förderung, interessenkonflikt, interessenkonflikte, einhaltung ethischer richtlinien, literatur, literaturverzeichnis,
bibliographie, conflit d'intérêts, conflits d'intérêts, contributions des auteurs, financement, remerciements, références,
références bibliographiques, 参考文献, 致谢, 利益冲突, 作者贡献, 作者贡献声明""".replace("\n", " ").split(", ")


def get(url):
    for wait in (2, 10, 30, 0):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "article-sample/1"}), timeout=60) as r:
                return r.read()
        except (urllib.error.URLError, TimeoutError):
            if not wait:
                raise
            time.sleep(wait)


def found(query):
    """The numbers of all articles that match, in an order that nobody chose."""
    ids, mark = set(), "*"
    while True:
        page = json.loads(get("https://www.ebi.ac.uk/europepmc/webservices/rest/search?" + urllib.parse.urlencode(
            dict(query=query, format="json", resultType="idlist", pageSize=1000, cursorMark=mark))))
        ids |= {r["pmcid"] for r in page["resultList"]["result"] if r.get("pmcid")}
        if page.get("nextCursorMark", mark) == mark:
            return sorted(ids, key=lambda i: hashlib.sha256(f"{SEED} {i}".encode()).digest())
        mark = page["nextCursorMark"]


def download(name, ext):
    (ROOT / f"{name}.{ext}").write_bytes(get(f"https://pmc-oa-opendata.s3.amazonaws.com/{name}/{name}.{ext}"))


def version(number):
    """The newest version that has both files, with its XML, or why there is none."""
    listing = ET.fromstring(get(f"https://pmc-oa-opendata.s3.amazonaws.com/?list-type=2&prefix={number}."))
    size = {e.findtext("{*}Key"): int(e.findtext("{*}Size")) for e in listing.iterfind("{*}Contents")}
    names = {k.split("/")[0] for k in size}
    both = [n for n in names if f"{n}/{n}.pdf" in size and f"{n}/{n}.xml" in size]
    if not both:
        return None, "no pair of files"
    name = max(both, key=lambda n: int(n.rsplit(".", 1)[1]))
    if size[f"{name}/{name}.pdf"] > 10_000_000:
        return None, "PDF over 10 MB"
    download(name, "xml")
    return name, None


def versions(numbers):
    """All of them in their order, sixteen at a time, because each one takes two requests."""
    with ThreadPoolExecutor(16) as pool:
        for i in range(0, len(numbers), 16):
            yield from pool.map(version, numbers[i:i + 16])


def pdf_pages(name):
    text = subprocess.run(["pdftotext", ROOT / f"{name}.pdf", "-"], capture_output=True, check=True, timeout=60).stdout.decode()
    return [sources.normalize(p) for p in text.split("\f")[:-1]]


def check(name, lang, journals, most):
    """Raise ValueError if the article is not suitable. Returns its journal."""
    root = ET.parse(ROOT / f"{name}.xml").getroot()
    if root.get(LANG, "en")[:2].lower() != lang or root.find("sub-article") is not None:
        raise ValueError("another language, or several")
    rights = root.find("front/article-meta/permissions")
    if rights is None or not re.search(r"creativecommons\.org/licenses/by/", ET.tostring(rights, encoding="unicode")):
        raise ValueError("not CC BY")
    body = sources.article(ROOT / f"{name}.xml")["text"]
    if len(body) < 3000:
        raise ValueError("under 3000 characters")
    journal = root.findtext("front/journal-meta//journal-title")
    if journals[journal] == most:
        raise ValueError("enough from this journal")
    download(name, "pdf")
    pages = pdf_pages(name)
    if len(pages) > 40:
        raise ValueError("over 40 pages")
    words = tokens(body)
    if metrics.overlap(words, tokens(" ".join(pages))) < .7 * len(words):
        raise ValueError("the PDF has another text")
    return journal


def scan_page(name):
    """The page that is closest to a part of the article, as (page, start, end), or None."""
    body = sources.article(ROOT / f"{name}.xml")["text"]
    spots, at = [], 0
    for t in tokens(body):
        at = body.index(t, at)
        spots.append(at)
        at += len(t)
    words = [t.lower() for t in tokens(body)]
    match = difflib.SequenceMatcher(None, [], words, autojunk=False)
    best = None
    for i, page in enumerate(pdf_pages(name), 1):
        here = [t.lower() for t in tokens(page)]
        match.set_seq1(here)
        hits = [m for m in match.get_matching_blocks() if m.size >= 6]
        if not hits:
            continue
        first, last = hits[0].b, hits[-1].b + hits[-1].size
        start, end = spots[first], spots[last - 1] + len(words[last - 1])
        share = sum(m.size for m in hits) / max(len(here), last - first)
        if end - start > 850 and share >= .89 and (best is None or share > best[0]):
            best = share, i, start, end
    return best and best[1:]


def select(trial):
    groups = {k: (f'JOURNAL:"{j}" AND FIRST_PDATE:[2025-04-01 TO 2025-06-30] AND {OPEN}', "en", EACH) for k, j in JOURNALS.items()}
    groups |= {k: (f"LANG:{long} AND PUB_YEAR:[2022 TO 2025] AND {OPEN}", short, 2) for k, (long, short) in LANGUAGES.items()}
    russian = groups.pop("russian")
    if trial:
        groups = {"plos": (f'JOURNAL:"PLoS One" AND FIRST_PDATE:[2025-04-01 TO 2025-04-02] AND {OPEN}', "en", EACH), "russian": russian}
    ROOT.mkdir(parents=True, exist_ok=True)
    with sources.LIST.open() as f:
        old = {r["id"].split(".")[0] for r in csv.DictReader(f, delimiter="\t")}
    rows = []
    for kind, (query, lang, most) in sorted(groups.items()):
        candidates = [n for n in found(query) if n not in old]
        journals, why, taken, scans = collections.Counter(), collections.Counter(), 0, 0
        for name, problem in versions(candidates):
            if taken == EACH:
                break
            if name is None:
                why[problem] += 1
                continue
            try:
                journal = check(name, lang, journals, most)
            except (ValueError, ET.ParseError, subprocess.SubprocessError) as e:
                why[re.sub(r" in PMC\S+", "", str(e)) if type(e) is ValueError else type(e).__name__] += 1
                (ROOT / f"{name}.pdf").unlink(missing_ok=True)
                continue
            journals[journal] += 1
            taken += 1
            page = scan_page(name) if scans < SCANS else None
            scans += page is not None
            sums = [hashlib.sha256((ROOT / f"{name}.{ext}").read_bytes()).hexdigest() for ext in ("pdf", "xml")]
            rows.append([kind, name, "CC-BY", *sums, *(page or ("", "", ""))])
        print(kind, len(candidates), "found,", taken, "taken,", scans, "with a page to scan,", "not suitable:", dict(why), flush=True)
    for xml in ROOT.glob("*.xml"):
        if not xml.with_suffix(".pdf").exists():
            xml.unlink()
    listing(trial).write_text("".join("\t".join(map(str, r)) + "\n" for r in [COLUMNS, *rows]))


def listing(trial):
    return ROOT / "trial.tsv" if trial else HERE / "fresh.tsv"


def cases(trial, told):
    """Kind, whether it is a scan, number of the article, file, and what should come out."""
    with listing(trial).open() as f:
        rows = list(csv.DictReader(f, delimiter="\t"))
    for n, r in enumerate(rows):
        pdf, xml = (ROOT / f"{r['id']}.{ext}" for ext in ("pdf", "xml"))
        for path in (pdf, xml):
            if hashlib.sha256(path.read_bytes()).hexdigest() != r[path.suffix[1:] + "_sha256"]:
                raise ValueError("a file has changed")
        article = sources.article(xml)
        if not told:
            yield r["kind"], False, n, pdf, article
        if r["page"] and not (told and r["kind"] not in LANGUAGES):
            for dpi in (200, 300):
                image = ROOT / f"{r['id']}-{dpi}.png"
                if not image.exists():
                    subprocess.run(["pdftoppm", "-r", str(dpi), "-f", r["page"], "-l", r["page"], "-gray", "-png", "-singlefile",
                                    pdf, image.with_suffix("")], check=True, timeout=60)
                yield r["kind"], True, n, image, article["text"][int(r["start"]):int(r["end"])]


def convert(name, exe, flags, trial, told):
    states = collections.Counter()
    for kind, scan, _, src, _ in cases(trial, told):
        dest = run.output(f"fresh/{name}", src)
        if not dest.exists():
            dest.parent.mkdir(parents=True, exist_ok=True)
            part = dest.with_suffix(".part")
            if exe == "docling":
                code = upstream.record(src, part, final_only=True, settings=LANGUAGES[kind][1] if told else "default")
                if code or not part.exists():
                    part.write_text(json.dumps({"status": f"exit {code}"}))
            else:
                more = ["--ocr-lang", LANGUAGES[kind][1]] if told else []
                part.write_text(json.dumps(run.ours(src, exe, flags + more, "--fast" not in flags)))
            part.replace(dest)
        states["scan" if scan else "article", run.status(run.read(dest))] += 1
    print(name, dict(states))


def key(text):
    """A heading without its number, its case and the signs around it, which a publisher sets as it likes."""
    text = re.sub(r"^\W*(?:(?:\d+|[IVX]+|[A-Z])(?:\.\d+)*[.):]?\s+)?\W*", "", sources.normalize(text))
    return re.sub(r"\W+$", "", text).casefold()


def tidy(article, doc):
    """Give every heading the form that it has in the source, so that only its words count."""
    names = {key(h): h for h, _ in article["headings"]}
    after = {*AFTER, *source_score.BACK} - names.keys()
    for n in doc["texts"]:
        if (k := key(n["text"])) in names:
            n["text"] = names[k]
        # Such as "Referencias | References".
        elif found := after & {key(part) for part in re.split(r"[|/]", n["text"])}:
            n["text"] = found.pop()
    return doc


def scores(scan, truth, result):
    if run.status(result) != "success":
        return dict.fromkeys(FEATURES[:3] if scan else FEATURES, 0)
    if scan:
        nodes = [n for n in metrics.body(result["document"]) if n["label"] not in ("caption", "footnote")]
        return source_score.compare_text(truth, nodes)[0]
    tidy(truth, result["document"])
    return source_score.compare(truth, result)["scores"]


def score(names, pairs, trial, told):
    """Means, and differences with the middle 95 % of 20,000 samples of the articles. Pages of one article stay together."""
    source_score.BACK |= set(AFTER)
    rows = [(kind, scan, n, {p: scores(scan, truth, run.read(run.output(f"fresh/{p}", src))) for p in names})
            for kind, scan, n, src, truth in cases(trial, told)]
    kinds = sorted({r[0] for r in rows})
    english = [k for k in kinds if k not in LANGUAGES]
    groups = {"English articles": (False, english), "other languages": (False, [k for k in kinds if k not in english]),
              "English scans": (True, english), "scans in other languages": (True, [k for k in kinds if k not in english])}
    groups |= {f"{k}": (False, [k]) for k in kinds} | {f"{k}, scans": (True, [k]) for k in kinds}
    rng = np.random.default_rng(712)
    for title, (scan, some) in groups.items():
        here = [r for r in rows if r[1] == scan and r[0] in some]
        if not here:
            continue
        features = FEATURES[:3] if scan else FEATURES
        of = sorted({r[2] for r in here})
        table = {p: np.array([[np.nan if r[3][p][f] is None else 100 * r[3][p][f] for f in features] for r in here]) for p in names}
        print(f"\n{title}: {len(here)} files of {len(of)} articles\n" + " " * 14, *(f"{f:>10}" for f in features))
        for p in names:
            print(f"{p:14}", *(f"{np.nanmean(c):10.1f}" if (~np.isnan(c)).any() else f"{'-':>10}" for c in table[p].T))
        if len(some) == 1:
            continue
        print("documents     ", *(f"{(~np.isnan(c)).sum():10}" for c in table[names[0]].T))
        draws = rng.multinomial(len(of), [1 / len(of)] * len(of), size=20_000)[:, [of.index(r[2]) for r in here]].astype(float)
        for pair in pairs:
            a, b = pair.split("-")
            cells = []
            for d in (table[a] - table[b]).T:
                there = ~np.isnan(d)
                weight = draws[:, there].sum(1)
                means = (draws[:, there] @ d[there])[weight > 0] / weight[weight > 0]
                low, high = np.percentile(means, [2.5, 97.5]) if len(means) else (np.nan, np.nan)
                cells.append(f"{d[there].mean():+.1f} [{low:+.1f}, {high:+.1f}] {(d > 0).sum()}/{(d < 0).sum()}/{(d == 0).sum()}" if there.any() else "-")
            print(pair, *(f"\n   {f:12} {c}" for f, c in zip(features, cells)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("step", choices=["select", "convert", "score"])
    parser.add_argument("names", nargs="*")
    parser.add_argument("--pairs", nargs="*", default=[])
    parser.add_argument("--told", action="store_true")
    parser.add_argument("--trial", action="store_true")
    args, more = parser.parse_known_args()
    if args.step == "select":
        select(args.trial)
    elif args.step == "convert":
        convert(args.names[0], args.names[1], more, args.trial, args.told)
    else:
        score(args.names, args.pairs, args.trial, args.told)
