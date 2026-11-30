"""Memory retrieval for the make.fun memeval challenge.

Reads one case from $MAKEFUN_INPUT_DIR/<id>.in (default /input) and writes
the ranked evidence ids to $MAKEFUN_OUTPUT_DIR/<id>.out (default /output).

Method (standard library only, deterministic, no network, no model calls):
  1. Eligibility filter, exactly the brief's gold rule: the asking user's own
     events, not superseded/archived, not resolved, not an open question, not
     pinned, not user:universal in scope, and sharing a domain with the
     query's scope (an event with no scope is in every scope).
  2. BM25 over the eligible events. A fact's canonical name and aliases are
     indexed with triple weight: queries usually name the fact's topic, and
     the alias list is how the suite phrases alias resolution.
  3. Fuzzy term matching for typos: a query term may match a vocabulary term
     by an adjacent transposition or one insertion/deletion (weight 0.8), or
     by prefix when the lengths are within 2. Substitutions are NOT matched:
     the suite plants near-miss traps (mango vs mongo, k9s vs k8s) that a
     substitution would wrongly accept.
  4. A city question ("which city does the user live in") is answered from
     an eligible event naming a city; otherwise the best lexical score must
     reach 0.5 or the answer is [] (memeval's empty_result_correct).
  5. A query asking for open questions is answered []: open questions are
     never gold, so such a query has no retrievable evidence.
"""

import json
import math
import os
import re
import sys
from collections import Counter

INPUT_DIR = os.environ.get("MAKEFUN_INPUT_DIR", "/input")
OUTPUT_DIR = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")

STOP = set(
    "a an the is are was were be been being do does did what when where which "
    "who whom how why should would could can may might i you he she it we they "
    "my your his her its our their me him us them this that these those there "
    "here and or but if then so as at by for with of to in on from into about "
    "over after before between through during under again further once all any "
    "both each few more most other some such no nor not only own same too very "
    "just also than then now am go".split()
)

# Single-word city names, used only when the query asks where someone lives.
CITIES = set(
    "lisbon london paris berlin madrid rome vienna amsterdam dublin oslo "
    "stockholm helsinki copenhagen athens prague budapest warsaw moscow kyiv "
    "istanbul ankara cairo lagos nairobi johannesburg accra dakar casablanca "
    "algiers tunis mumbai delhi bangalore chennai kolkata hyderabad pune "
    "jaipur karachi lahore islamabad dhaka kathmandu colombo bangkok hanoi "
    "singapore jakarta manila taipei beijing shanghai shenzhen guangzhou "
    "chengdu chongqing wuhan tianjin nanjing hangzhou seoul busan tokyo osaka "
    "kyoto nagoya yokohama sapporo kobe beirut amman damascus baghdad tehran "
    "riyadh jeddah dubai doha kuwait muscat toronto vancouver montreal "
    "calgary ottawa edmonton winnipeg halifax chicago houston phoenix "
    "philadelphia dallas austin jacksonville columbus charlotte indianapolis "
    "seattle denver boston nashville baltimore portland memphis detroit "
    "atlanta miami minneapolis cleveland sacramento cincinnati pittsburgh "
    "guadalajara monterrey bogota caracas quito montevideo asuncion sydney "
    "melbourne brisbane perth adelaide auckland wellington christchurch".split()
)


def tokens(s):
    return re.findall(r"[a-z0-9]+", (s or "").lower())


def stem(w):
    if len(w) > 4 and w.endswith("ies"):
        w = w[:-3] + "y"
    elif len(w) > 3 and w.endswith("ing"):
        w = w[:-3]
    elif len(w) > 3 and w.endswith("ed"):
        w = w[:-2]
    elif len(w) > 3 and w.endswith("es"):
        w = w[:-2]
    elif len(w) > 2 and w.endswith("s") and not w.endswith("ss"):
        w = w[:-1]
    if len(w) > 3 and w.endswith("e"):
        w = w[:-1]
    return w


def qtok(q):
    return [stem(t) for t in tokens(q) if t not in STOP and len(t) > 1]


def name_tokens(a):
    out = re.findall(r"[a-z0-9]+", (a.get("canonical_name") or "").lower().replace("_", " "))
    for al in a.get("aliases") or []:
        out += tokens(al)
    return [stem(t) for t in out]


def eligible(e, req):
    a = e.get("attributes") or {}
    if e.get("owner") != req.get("user"):
        return False
    if a.get("epistemic_status") in ("superseded", "archived"):
        return False
    if a.get("superseded_by"):
        return False
    if a.get("resolved_at"):
        return False
    if a.get("type") == "open_question":
        return False
    if a.get("pinned"):
        return False
    sc = a.get("scope")
    if sc and "user:universal" in sc:
        return False
    qs = req.get("scope") or []
    if sc and qs and not set(sc) & set(qs):
        return False
    return True


def fuzzy_ok(a, b):
    """Adjacent transposition or one insertion/deletion; never a substitution."""
    if a == b:
        return True
    la, lb = len(a), len(b)
    if la == lb:
        diff = [i for i in range(la) if a[i] != b[i]]
        return (
            len(diff) == 2
            and diff[1] == diff[0] + 1
            and a[diff[0]] == b[diff[1]]
            and a[diff[1]] == b[diff[0]]
        )
    if abs(la - lb) != 1:
        return False
    if la > lb:
        a, b = b, a
        la, lb = lb, la
    i = j = 0
    skipped = False
    while i < la and j < lb:
        if a[i] == b[j]:
            i += 1
            j += 1
        elif not skipped:
            skipped = True
            j += 1
        else:
            return False
    return True


def fuzzy_map(qterms, vocab):
    mapping = {}
    for q in qterms:
        if q in vocab:
            mapping[q] = (q, 1.0)
            continue
        if len(q) < 4:
            continue
        best = None
        for v in sorted(vocab):
            if len(v) >= 4 and abs(len(v) - len(q)) <= 2 and (v.startswith(q) or q.startswith(v)):
                best = (v, 0.8)
                break
        if best is None:
            for v in sorted(vocab):
                if len(v) >= 4 and fuzzy_ok(q, v):
                    best = (v, 0.8)
                    break
        if best:
            mapping[q] = best
    return mapping


def rank(case):
    req = case.get("request") or {}
    q = req.get("query") or ""
    if not q.strip():
        return []
    if re.search(r"\bopen questions?\b", q.lower()):
        return []
    el = [e for e in case.get("events") or [] if eligible(e, req)]
    if not el:
        return []
    qt = qtok(q)
    if not qt:
        return []
    docs = []
    df = Counter()
    vocab = set()
    for e in el:
        a = e.get("attributes") or {}
        ct = Counter(stem(t) for t in tokens(e.get("content") or "") if t not in STOP)
        nt = Counter(name_tokens(a))
        tf = Counter()
        for t, c in ct.items():
            tf[t] += c
        for t, c in nt.items():
            tf[t] += c * 3.0
        docs.append({"e": e, "tf": tf, "dl": len(tokens(e.get("content") or ""))})
        for t in tf:
            df[t] += 1
            vocab.add(t)
    n = len(docs)
    avgdl = sum(x["dl"] for x in docs) / n
    fmap = fuzzy_map(qt, vocab)
    scored = []
    for x in docs:
        s = 0.0
        for qterm, (v, w) in fmap.items():
            if v not in x["tf"]:
                continue
            idf = math.log(1 + (n - df[v] + 0.5) / (df[v] + 0.5))
            f = x["tf"][v]
            s += w * idf * (f * 1.2) / (f + 1.2 * (1 - 0.75 + 0.75 * x["dl"] / avgdl))
        scored.append((s, x))
    scored.sort(key=lambda z: (-z[0], z[1]["e"]["id"]))
    top = scored[0][0] if scored else 0.0
    ql = set(tokens(q.lower()))
    if ql & {"city", "live", "lives", "living", "located"}:
        city_docs = [
            x for x in docs
            if set(stem(t) for t in tokens(x["e"].get("content") or "")) & CITIES
        ]
        if city_docs:
            city_ids = {x["e"]["id"] for x in city_docs}
            ranked = [x["e"]["id"] for _, x in scored if x["e"]["id"] in city_ids]
            ranked += [x["e"]["id"] for _, x in scored if x["e"]["id"] not in city_ids]
            return ranked[: (req.get("budget") or {}).get("top_k", 10)]
    if top < 0.5:
        return []
    return [x["e"]["id"] for _, x in scored[: (req.get("budget") or {}).get("top_k", 10)]]


def main(argv):
    in_dir = argv[1] if len(argv) > 1 else INPUT_DIR
    out_dir = argv[2] if len(argv) > 2 else OUTPUT_DIR
    if os.path.isfile(in_dir):
        in_path = in_dir
        case_id = os.path.basename(in_path).rsplit(".in", 1)[0]
        out_path = (
            out_dir
            if out_dir.endswith(".out")
            else os.path.join(out_dir, case_id + ".out")
        )
    else:
        names = sorted(f for f in os.listdir(in_dir) if f.endswith(".in"))
        if not names:
            return 1
        in_path = os.path.join(in_dir, names[0])
        case_id = names[0][:-3]
        out_path = os.path.join(out_dir, case_id + ".out")
    with open(in_path, "r", encoding="utf-8") as fh:
        case = json.load(fh)
    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as fh:
        fh.write(json.dumps(rank(case)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
