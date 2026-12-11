"""Afnai (आफ्नै, "one's own"): a worker-held record and contract check for Nepal's migrant corridor.

Prototype. Runs locally for one worker; the record is a hash-chained ledger the worker can export.
Run:  PORT=8790 python3 app.py   (binds to 127.0.0.1 only)
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import pathlib
import sqlite3
import threading
from urllib.parse import urlsplit

from flask import Flask, abort, g, jsonify, redirect, render_template, request, url_for
from markupsafe import Markup, escape

import rules

ROOT = pathlib.Path(__file__).parent
DB = pathlib.Path(os.environ.get("AFNAI_DB", ROOT / "data" / "afnai.db"))
UPLOADS = pathlib.Path(os.environ.get("AFNAI_UPLOADS", ROOT / "uploads"))
UPLOADS.mkdir(parents=True, exist_ok=True)
ALLOWED_SUFFIXES = {".jpg", ".jpeg", ".png", ".heic", ".webp", ".pdf"}
LOCAL_HOSTS = {"127.0.0.1", "localhost"}
_append_lock = threading.Lock()

app = Flask(__name__)
app.json.ensure_ascii = False
app.config["MAX_CONTENT_LENGTH"] = 10 * 1024 * 1024  # 10 MB per request
REGISTER = rules.load_register()

FIELDS = [  # key, Nepali label, English label, kind
    ("country", "गन्तव्य देश", "Destination country", "country"),
    ("employer", "रोजगारदाता", "Employer", "text"),
    ("job_title", "कामको पद", "Job title", "text"),
    ("salary", "मासिक आधारभूत तलब", "Monthly basic salary", "number"),
    ("food", "खाना", "Food", "provided"),
    ("housing", "बस्ने ठाउँ", "Housing", "provided"),
    ("hours", "दैनिक काम घण्टा", "Working hours a day", "number"),
    ("years", "सम्झौता अवधि (वर्ष)", "Contract length (years)", "number"),
    ("ticket", "हवाई टिकट कसले तिर्ने", "Who pays the air ticket", "payer"),
    ("agency", "म्यानपावर कम्पनी", "Recruitment agency", "text"),
    ("licence_no", "इजाजतपत्र नम्बर", "Agency licence no.", "text"),
    ("fee", "मागिएको शुल्क (रु)", "Fee asked (NPR)", "number"),
]

# A made-up case for demonstrations. No real person, employer or agency; licence 9999/080/81 does not exist.
# The common pattern it shows: a legal fee written in the contract, a far larger one asked in person.
SAMPLE = {
    "offer": {"country": "QA", "employer": "Example Facilities W.L.L. (fictional)", "job_title": "Electrician",
              "salary": "1400", "food": "employer", "housing": "employer", "hours": "8", "years": "2",
              "ticket": "employer", "agency": "Example Overseas Pvt. Ltd. (fictional)", "licence_no": "9999/080/81", "fee": "150000"},
    "contract": {"country": "QA", "employer": "Example Facilities W.L.L. (fictional)", "job_title": "Construction labourer",
                 "salary": "1100", "food": "self", "housing": "employer", "hours": "10", "years": "3",
                 "ticket": "worker", "agency": "Example Overseas Pvt. Ltd. (fictional)", "licence_no": "9999/080/81", "fee": "10000"},
}


def db():
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    con.execute("""CREATE TABLE IF NOT EXISTS ledger (
        seq INTEGER PRIMARY KEY, created TEXT, kind TEXT, body TEXT, prev_hash TEXT, hash TEXT)""")
    return con


def canon(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def append(kind: str, body: dict) -> dict:
    """Append an entry to the worker's hash-chained record. Editing a past entry in place breaks every later hash.
    (Without signatures or an outside anchor, deleting the newest entries or rehashing everything is not detected.)"""
    with _append_lock:
        con = db()
        con.isolation_level = None
        con.execute("BEGIN IMMEDIATE")
        try:
            last = con.execute("SELECT hash FROM ledger ORDER BY seq DESC LIMIT 1").fetchone()
            prev = last["hash"] if last else "0" * 64
            created = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
            h = hashlib.sha256((prev + canon({"created": created, "kind": kind, "body": body})).encode()).hexdigest()
            cur = con.execute("INSERT INTO ledger(created,kind,body,prev_hash,hash) VALUES (?,?,?,?,?)",
                              (created, kind, canon(body), prev, h))
            con.execute("COMMIT")
        except Exception:
            con.execute("ROLLBACK")
            raise
    return {"seq": cur.lastrowid, "hash": h}


def entries():
    con = db()
    return [dict(r) | {"body": json.loads(r["body"])} for r in con.execute("SELECT * FROM ledger ORDER BY seq")]


def verify_chain(rows) -> bool:
    prev = "0" * 64
    for r in rows:
        h = hashlib.sha256((prev + canon({"created": r["created"], "kind": r["kind"], "body": r["body"]})).encode()).hexdigest()
        if r["prev_hash"] != prev or r["hash"] != h:
            return False
        prev = h
    return True


def save_upload(fs) -> str | None:
    """Store an upload under its own SHA-256; only the fingerprint goes into the record."""
    if not fs or not fs.filename:
        return None
    data = fs.read()
    if not data:
        return None
    h = hashlib.sha256(data).hexdigest()
    suffix = pathlib.Path(fs.filename).suffix.lower()
    suffix = suffix if suffix in ALLOWED_SUFFIXES else ".bin"
    (UPLOADS / f"{h}{suffix}").write_bytes(data)
    return h


@app.before_request
def _local_only():
    """Local single-user app: refuse other Host headers (DNS rebinding) and cross-site form posts."""
    if (request.host or "").rsplit(":", 1)[0] not in LOCAL_HOSTS:
        abort(400)
    if request.method == "POST":
        src = request.headers.get("Origin") or request.headers.get("Referer")
        if not src or urlsplit(src).hostname not in LOCAL_HOSTS:
            abort(403)


@app.before_request
def _lang():
    q = request.args.get("lang")
    g.lang = q if q in ("ne", "en") else request.cookies.get("lang", "ne")
    g.set_lang = q in ("ne", "en")


@app.after_request
def _keep_lang(resp):
    if getattr(g, "set_lang", False):
        resp.set_cookie("lang", g.lang, max_age=3600 * 24 * 365)
    return resp


def t(ne, en, br=False):
    """Both languages always shown; the chosen one leads."""
    a, b = (en, ne) if g.lang == "en" else (ne, en)
    return Markup(f"{escape(a)}{'<br>' if br else ' '}<small>{escape(b)}</small>")


def t1(ne, en):
    return en if g.lang == "en" else ne


@app.context_processor
def _ctx():
    return {"DEST": rules.DEST, "FIELDS": FIELDS, "REG_N": len(REGISTER), "LANG": g.lang, "t": t, "t1": t1}


@app.route("/")
def home():
    rows = entries()
    return render_template("home.html", rows=rows, ok=verify_chain(rows))


@app.route("/check", methods=["GET", "POST"])
def check():
    if request.method == "GET":
        pre = SAMPLE if request.args.get("sample") else {"offer": {}, "contract": {}}
        return render_template("check.html", pre=pre)
    offer = {k: request.form.get(f"offer_{k}", "") for k, *_ in FIELDS}
    contract = {k: request.form.get(f"contract_{k}", "") for k, *_ in FIELDS}
    photos = {"offer_photo": save_upload(request.files.get("offer_photo")),
              "contract_photo": save_upload(request.files.get("contract_photo"))}
    findings = rules.check(offer, contract, REGISTER)
    body = {"offer": offer, "contract": contract, "photos": photos, "findings": findings,
            "rules_version": "2026-12-12"}
    ref = append("contract_check", body)
    return redirect(url_for("result", seq=ref["seq"]))


@app.route("/result/<int:seq>")
def result(seq):
    row = next((r for r in entries() if r["seq"] == seq), None)
    if not row or row["kind"] != "contract_check":
        abort(404)
    b = row["body"]
    ctx = {"country": b["contract"].get("country") or b["offer"].get("country"),
           "agency": b["contract"].get("agency") or b["offer"].get("agency"),
           "licence_no": b["contract"].get("licence_no") or b["offer"].get("licence_no"),
           "photos": any((b.get("photos") or {}).values())}
    return render_template("result.html", row=row, b=b, complaint=rules.complaint_draft(b["findings"], ctx),
                           complaint_en=rules.complaint_draft_en(b["findings"], ctx))


@app.route("/fee", methods=["GET", "POST"])
def fee():
    if request.method == "GET":
        return render_template("fee.html", sample=bool(request.args.get("sample")))
    rec = {k: request.form.get(k, "") for k in ("amount", "paid_to", "method", "date", "country", "purpose")}
    rec["amount_npr"] = rules.num(rec["amount"])
    rec["receipt_hash"] = save_upload(request.files.get("receipt"))
    rec["status"] = "receipt attached" if rec["receipt_hash"] else "self-declared"
    rec["findings"] = rules.check_fee(rec, rec["country"])
    ref = append("fee_paid", rec)
    return redirect(url_for("home", saved=ref["seq"]))


@app.route("/record.json")
def record_json():
    """The worker's portable copy. Shaped after W3C Verifiable Credentials 2.0; signing is a next step."""
    rows = entries()
    return jsonify({
        "@context": ["https://www.w3.org/ns/credentials/v2"],
        "type": ["VerifiablePresentation", "AfnaiWorkerRecord"],
        "holder": "worker (device key: not yet implemented)",
        "chain_consistent": verify_chain(rows),
        "note": "Entries are hash-chained but not yet signed; consistency is checked by the holder's own copy.",
        "verifiableCredential": [{
            "type": ["VerifiableCredential", {"contract_check": "OfferContractCheck", "fee_paid": "FeePaymentRecord"}[r["kind"]]],
            "validFrom": r["created"], "credentialSubject": r["body"],
            "evidence": {"sha256": r["hash"], "previous": r["prev_hash"]},
            "issuer": "self-declared by worker",
        } for r in rows],
    })


@app.route("/register")
def register():
    q = (request.args.get("q") or "").strip()
    key = rules.norm_licence(q)
    found = bool(key) and key in REGISTER
    return render_template("register.html", q=q, found=found, name=REGISTER.get(key, ""))


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", "8790")), debug=False)
