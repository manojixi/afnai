"""Tests for Afnai. Run: python3 tests/test_rules.py"""
import io, json, os, pathlib, sqlite3, sys, tempfile, threading

TMP = tempfile.mkdtemp()
os.environ["AFNAI_DB"] = str(pathlib.Path(TMP) / "test.db")
os.environ["AFNAI_UPLOADS"] = str(pathlib.Path(TMP) / "uploads_not_yet_created")
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import rules  # noqa: E402
import app as afnai  # noqa: E402

REG = rules.load_register()
LOCAL = {"Origin": "http://127.0.0.1:8790"}


def levels(fs):
    return [f["level"] for f in fs]


def en(fs):
    return " | ".join(f["en"] for f in fs)


def fresh_db():
    afnai.DB = pathlib.Path(tempfile.mkdtemp()) / "t.db"


# ---------- rules ----------

def test_register_loaded_and_normalised():
    assert len(REG) >= 100
    assert rules.norm_licence(" १४७० / ०७४/७५ ") == rules.norm_licence("1470/74/75")
    assert rules.norm_licence("1470/074/75") in REG
    assert rules.norm_licence("443/060/61") == rules.norm_licence("443/060/061")


def test_sample_case():
    fs = rules.check(afnai.SAMPLE["offer"], afnai.SAMPLE["contract"], REG)
    t = en(fs)
    for must in ["not in this prototype's sample", "Job title changed", "300 QAR a month below",
                 "Food was promised", "above Qatar's limit of 8", "Contract length changed",
                 "air ticket", "Fee differs", "140,000 above the Government cap"]:
        assert must in t, must
    assert levels(fs) == sorted(levels(fs), key=["red", "amber", "green"].index)
    assert not any(f["level"] == "red" and "licence" in f["en"].lower() for f in fs), "unknown licence must not be RED"


def test_clean_case_is_green():
    o = {"country": "QA", "job_title": "Driver", "salary": "1800", "food": "employer", "housing": "employer",
         "hours": "8", "years": "2", "ticket": "employer", "licence_no": "1470/074/75", "fee": "10000"}
    assert set(levels(rules.check(o, dict(o), REG))) == {"green"}


def test_higher_fee_counts_even_if_contract_shows_legal_fee():
    fs = rules.check({"country": "QA", "fee": "150000"}, {"country": "QA", "fee": "10000"}, REG)
    assert "140,000 above" in en(fs) and "Fee differs" in en(fs)
    assert not any("within the cap" in f["en"] for f in fs)


def test_destination_change_flagged_and_currencies_not_mixed():
    fs = rules.check({"country": "QA", "salary": "1400"}, {"country": "SA", "salary": "1100"}, REG)
    assert "Destination changed" in en(fs)
    assert "below the offer" not in en(fs)


def test_bad_numbers_rejected():
    for v in ("nan", "inf", "-150000", "abc", ""):
        assert rules.num(v) is None, v
    assert rules.num("1,50,000") == 150000 and rules.num("१५००") == 1500
    fs = rules.check({}, {"country": "QA", "fee": "nan", "hours": "inf", "licence_no": "1470/074/75"}, REG)
    assert "nan" not in en(fs) and "inf" not in en(fs)


def test_hours_rules_by_destination():
    def hrs(country, h, job=""):
        return rules.check({}, {"country": country, "hours": h, "job_title": job, "licence_no": "1470/074/75"}, REG)
    assert "red" in levels(hrs("QA", "9"))                     # strict
    assert "red" not in levels(hrs("QA", "9", "Security guard"))  # art. 76 exemption -> amber only
    assert "red" not in levels(hrs("SA", "10"))                # 8 a day OR 48 a week
    assert "red" in levels(hrs("AE", "11"))                    # above 10 with overtime
    assert "red" not in levels(hrs("BH", "9")) and "red" in levels(hrs("BH", "11"))
    assert "red" in levels(hrs("OM", "9"))


def test_below_legal_minimum_even_if_offer_matches():
    o = {"country": "QA", "salary": "900", "licence_no": "1470/074/75"}
    assert "below Qatar's legal minimum" in en(rules.check(o, dict(o), REG))


def test_licence_and_agency_changes():
    fs = rules.check({"licence_no": "1470/074/75", "agency": "A"}, {"licence_no": "684/063/64", "agency": "B"}, REG)
    assert "licence number differs" in en(fs) and "Recruitment agency changed" in en(fs)


def test_ticket_in_offer_flagged():
    fs = rules.check({"country": "QA", "ticket": "worker"}, {"country": "QA"}, REG)
    assert "air ticket" in en(fs)


def test_no_cap_outside_capped_countries():
    fs = rules.check({}, {"country": "", "fee": "200000", "licence_no": "1470/074/75"}, REG)
    assert not any("cap" in f["en"] for f in fs)


def test_fee_record_flags():
    assert levels(rules.check_fee({"amount": "1,50,000", "method": "cash"}, "QA")) == ["red", "amber", "amber"]


def test_complaint_lists_exactly_the_red_findings():
    fs = rules.check(afnai.SAMPLE["offer"], afnai.SAMPLE["contract"], REG)
    reds = [f for f in fs if f["level"] == "red"]
    for draft, key in ((rules.complaint_draft(fs, {"country": "QA"}), "ne"), (rules.complaint_draft_en(fs, {"country": "QA"}), "en")):
        items = [l for l in draft.split("\n") if l[:1].isdigit() and ". " in l[:4]]
        assert len(items) == len(reds)
        for f in fs:
            if f["level"] != "red":
                assert f[key] not in draft
        assert ("attached" in draft or "संलग्न" in draft) is False  # no photos given
    assert "वैदेशिक रोजगार विभाग" in rules.complaint_draft(fs, {"country": "QA"})


# ---------- ledger ----------

def test_hash_chain_detects_in_place_edit():
    fresh_db()
    afnai.append("fee_paid", {"amount": "5000", "findings": []})
    afnai.append("fee_paid", {"amount": "7000", "findings": []})
    assert afnai.verify_chain(afnai.entries())
    con = sqlite3.connect(afnai.DB)
    con.execute("UPDATE ledger SET body=? WHERE seq=1", (json.dumps({"amount": "500", "findings": []}),))
    con.commit()
    assert not afnai.verify_chain(afnai.entries())


def test_chain_survives_concurrent_appends():
    fresh_db()
    afnai.db().close()
    ts = [threading.Thread(target=afnai.append, args=("fee_paid", {"n": i, "findings": []})) for i in range(12)]
    [t.start() for t in ts]; [t.join() for t in ts]
    rows = afnai.entries()
    assert len(rows) == 12 and afnai.verify_chain(rows)


# ---------- routes ----------

def test_routes_smoke():
    fresh_db()
    c = afnai.app.test_client()
    for path in ("/", "/check", "/check?sample=1", "/fee", "/fee?sample=1", "/register?q=443/060/61", "/record.json", "/?lang=en"):
        assert c.get(path).status_code == 200, path
    assert c.post("/check", data={}, headers=LOCAL).status_code == 302
    r = c.post("/fee", data={"amount": "1,50,000", "country": "QA", "method": "cash",
                             "receipt": (io.BytesIO(b"fake image"), "r" + "x" * 300 + ".png")},
               headers=LOCAL, content_type="multipart/form-data")
    assert r.status_code == 302
    fee_seq = afnai.entries()[-1]["seq"]
    assert c.get(f"/result/{fee_seq}").status_code == 404
    assert c.get("/result/9999").status_code == 404
    assert "150,000" in c.get("/").get_data(as_text=True)
    assert afnai.UPLOADS.exists() and any(afnai.UPLOADS.iterdir())


def test_cross_site_and_foreign_host_refused():
    c = afnai.app.test_client()
    assert c.post("/fee", data={"amount": "1"}, headers={"Origin": "https://evil.example"}).status_code == 403
    assert c.post("/fee", data={"amount": "1"}).status_code == 403
    assert c.get("/record.json", headers={"Host": "attacker.example"}).status_code == 400


if __name__ == "__main__":
    n = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn(); n += 1; print("ok", name)
    print(n, "passed")
