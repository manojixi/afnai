"""Afnai rule engine: compares what a migrant worker was offered with the contract they are asked to sign.

Fixed rules make every judgement. Nothing here ranks, screens or recruits workers; it only informs.
Every rule cites its source so a worker, lawyer or regulator can check it. Not legal advice; rules checked 11 Dec 2026.
"""
from __future__ import annotations

import json
import math
import pathlib
import re

DATA = pathlib.Path(__file__).parent / "data"

# Destination rules. Only figures with a clear legal source are filled; None means "no figure used".
# Destination rules, checked at source on 11 Dec 2026 (see README, "Sources"). None means "no figure used".
# hours: limit = normal hours a day; mode "strict" = a daily cap that always applies; "or_weekly" = 8 a day OR 48 a week,
# so a longer day can be lawful under a weekly standard; "agreed" = 8 a day unless otherwise agreed.
# hard_max = the most a day may total, overtime included. exempt_kw = job titles the law exempts from the hours rules.
DEST = {
    "QA": {"ne": "कतार", "en": "Qatar", "cur": "QAR", "min_basic": 1000, "min_food": 300, "min_housing": 500, "fee_cap": True,
           "hours": {"limit": 8, "mode": "strict", "hard_max": 10, "exempt_kw": ("guard", "cleaner", "security")},
           "src_wage": "Qatar Ministerial Decision No. 25 of 2020 (under Law No. 17 of 2020), art. 2: QAR 1,000 basic; QAR 300 food and QAR 500 housing if not provided",
           "src_hours": "Qatar Labour Law No. 14 of 2004, art. 73 (8 h a day, 48 a week), art. 74 (10 h a day with overtime); art. 76 exempts some jobs, e.g. guards and cleaners"},
    "SA": {"ne": "साउदी अरब", "en": "Saudi Arabia", "cur": "SAR", "min_basic": None, "fee_cap": True,
           "hours": {"limit": 8, "mode": "or_weekly", "hard_max": None},
           "src_hours": "Saudi Labour Law, art. 98: 8 actual hours a day, or 48 a week under a weekly standard"},
    "AE": {"ne": "संयुक्त अरब इमिरेट्स", "en": "UAE", "cur": "AED", "min_basic": None, "fee_cap": True,
           "hours": {"limit": 8, "mode": "or_weekly", "hard_max": 10},
           "src_hours": "UAE Federal Decree-Law No. 33 of 2021, art. 17(1): 8 h a day or 48 a week; art. 19: overtime at most 2 h a day"},
    "KW": {"ne": "कुवेत", "en": "Kuwait", "cur": "KWD", "min_basic": None, "fee_cap": True,
           "hours": {"limit": 8, "mode": "or_weekly", "hard_max": 10},
           "src_hours": "Kuwait Law No. 6 of 2010 (private sector), art. 64: 48 h a week or 8 h a day; art. 66: overtime at most 2 h a day"},
    "BH": {"ne": "बहराइन", "en": "Bahrain", "cur": "BHD", "min_basic": None, "fee_cap": True,
           "hours": {"limit": 8, "mode": "agreed", "hard_max": 10},
           "src_hours": "Bahrain Law No. 36 of 2012, art. 51(a): 48 h a week; art. 53(a): 8 h a day unless otherwise agreed, never above 10"},
    "OM": {"ne": "ओमान", "en": "Oman", "cur": "OMR", "min_basic": None, "fee_cap": True,
           "hours": {"limit": 8, "mode": "strict", "hard_max": 12},
           "src_hours": "Oman Labour Law (Royal Decree 53/2023), art. 70: 8 actual h a day, 40 a week; art. 71: 12 h a day with overtime"},
    "MY": {"ne": "मलेसिया", "en": "Malaysia", "cur": "MYR", "min_basic": 1700, "fee_cap": True,
           "hours": {"limit": 8, "mode": "strict", "hard_max": None},
           "src_wage": "Malaysia Minimum Wages Order 2024 [P.U.(A) 376/2024], paras. 3 and 5: RM 1,700 a month (all employers from 1 Aug 2025; domestic workers excluded)",
           "src_hours": "Malaysia Employment Act 1955, s. 60A(1), as amended by Act A1651 (from 1 Jan 2023): 8 h a day, 45 a week"},
}

FEE_CAP_NPR = 10_000
FEE_CAP_SRC = ("Nepal, Ministry of Labour decision of 9 Jun 2015 (2072 Jestha 26), 'free visa, free ticket': for Malaysia and the "
               "six Gulf states the employer pays visa and ticket; the worker pays at most NPR 10,000 service charge. "
               "A bill to repeal it was announced in Dec 2026 and is not enacted")
REGISTER_SRC = ("Department of Foreign Employment, published list of licensed agencies' branch offices (PDF, Dec 2024), "
                "read by OCR: a sample, not the full register")

RED, AMBER, GREEN = "red", "amber", "green"


def load_register() -> dict[str, str]:
    doc = json.loads((DATA / "dofe_register_branch_list_2024-12.json").read_text(encoding="utf-8"))
    return {norm_licence(r["licence_no"]): r["name"] for r in doc["agencies"]}


def ne_digits(n) -> str:
    return str(n).translate(str.maketrans("0123456789", "०१२३४५६७८९"))


def norm_licence(s: str) -> str:
    """Match key for a licence number: Devanagari digits and spaces removed, years cut to two digits,
    so '443/060/061', '443/060/61' and '४४३ / ०६० / ६१' all match."""
    s = re.sub(r"\s+", "", (s or "").translate(str.maketrans("०१२३४५६७८९", "0123456789")))
    parts = s.split("/")
    if len(parts) == 3 and all(p.isdigit() for p in parts):
        return f"{int(parts[0])}/{parts[1][-2:]}/{parts[2][-2:]}"
    return s


def num(v):
    """A finite, non-negative number, or None. Accepts '1,50,000' and Devanagari digits."""
    s = str(v if v is not None else "").translate(str.maketrans("०१२३४५६७८९", "0123456789"))
    s = s.replace(",", "").replace("_", "").strip()
    try:
        x = float(s)
    except ValueError:
        return None
    return x if math.isfinite(x) and x >= 0 else None


def _f(level, ne, en, src=None, cx=None, cx_en=None):
    f = {"level": level, "ne": ne, "en": en, "src": src}
    if cx:
        f["cx"], f["cx_en"] = cx, cx_en
    return f


def _same(a, b):
    return (a or "").strip().lower() == (b or "").strip().lower()


def check(offer: dict, contract: dict, register: dict[str, str] | None = None) -> list[dict]:
    """Return findings, most serious first. offer/contract use the same keys (see app.FIELDS)."""
    register = register if register is not None else load_register()
    out: list[dict] = []

    # Destination
    co, cc = offer.get("country") or "", contract.get("country") or ""
    same_country = not (co and cc and co != cc)
    if not same_country:
        a, b = DEST.get(co, {}), DEST.get(cc, {})
        out.append(_f(RED, f"गन्तव्य देश फरक छ: भनिएको {a.get('ne', co)}, सम्झौतामा {b.get('ne', cc)}।",
                      f"Destination changed: promised {a.get('en', co)}, contract says {b.get('en', cc)}."))
    d = DEST.get(cc or co, {})
    cur = d.get("cur", "")

    # Agency licence
    lo, lc = (offer.get("licence_no") or "").strip(), (contract.get("licence_no") or "").strip()
    if lo and lc and norm_licence(lo) != norm_licence(lc):
        out.append(_f(RED, f"इजाजतपत्र नम्बर फरक छ: भनिएको {lo}, सम्झौतामा {lc}।",
                      f"Agency licence number differs: offer says {lo}, contract says {lc}."))
    lic = lc or lo
    if not lic:
        out.append(_f(AMBER, "म्यानपावर कम्पनीको इजाजतपत्र नम्बर छैन। पैसा तिर्नुअघि नम्बर माग्नुहोस्।",
                      "No agency licence number given. Ask for it before paying anything."))
    elif norm_licence(lic) in register:
        name = register[norm_licence(lic)]
        shown = f" (OCR: {name})" if name else ""
        out.append(_f(GREEN, f"इजाजतपत्र नम्बर {lic} विभागको प्रकाशित सूचीमा भेटियो{shown}।",
                      f"Licence {lic} found in the Department's published list{shown}.", REGISTER_SRC))
    else:
        out.append(_f(AMBER, f"इजाजतपत्र नम्बर {lic} यो नमुनाको {ne_digits(len(register))} इजाजतपत्रको सूचीमा भेटिएन। पैसा तिर्नुअघि विभागबाट पुष्टि गर्नुहोस्।",
                      f"Licence {lic} is not in this prototype's sample of {len(register)} licences. Confirm it with the Department before paying.",
                      REGISTER_SRC))

    # Agency, employer and job title
    for key, ne, en, level in (("agency", "म्यानपावर कम्पनी", "Recruitment agency", AMBER),
                               ("employer", "रोजगारदाता", "Employer", AMBER),
                               ("job_title", "कामको पद", "Job title", RED)):
        a, b = (offer.get(key) or "").strip(), (contract.get(key) or "").strip()
        if a and b and not _same(a, b):
            out.append(_f(level, f"{ne} फरक छ: भनिएको «{a}», सम्झौतामा «{b}»।",
                          f"{en} changed: promised '{a}', contract says '{b}'."))

    # Salary (compared only within one currency)
    so, sc = num(offer.get("salary")), num(contract.get("salary"))
    if same_country and so and sc is not None:
        if sc < so:
            gap = so - sc
            out.append(_f(RED, f"सम्झौतामा तलब भनिएभन्दा {gap:,.0f} {cur} कम छ ({so:,.0f} → {sc:,.0f}); वर्षमा {gap*12:,.0f} {cur}।",
                          f"Contract salary is {gap:,.0f} {cur} a month below the offer ({so:,.0f} → {sc:,.0f}): {gap*12:,.0f} {cur} a year."))
        else:
            out.append(_f(GREEN, "तलब भनिएजति वा बढी छ।", "Salary matches or beats the offer."))
    if sc is not None and d.get("min_basic") and sc < d["min_basic"]:
        out.append(_f(RED, f"आधारभूत तलब {sc:,.0f} {cur} {d['ne']}को कानुनी न्यूनतम {d['min_basic']:,} {cur} भन्दा कम छ।",
                      f"Basic salary {sc:,.0f} {cur} is below {d['en']}'s legal minimum of {d['min_basic']:,} {cur}.",
                      d.get("src_wage")))

    # Food and housing
    for key, ne, en, minkey in (("food", "खाना", "Food", "min_food"), ("housing", "बस्ने ठाउँ", "Housing", "min_housing")):
        a, b = offer.get(key), contract.get(key)
        allowance_ne = f" {d['ne']}मा यस्तो अवस्थामा कम्तीमा {d[minkey]} {cur} भत्ता पाउनुपर्छ।" if d.get(minkey) else ""
        allowance_en = f" In {d['en']} that requires an allowance of at least {d[minkey]} {cur}." if d.get(minkey) else ""
        if a == "employer" and b == "self":
            out.append(_f(RED, f"{ne} रोजगारदाताले दिने भनिएको थियो, सम्झौतामा आफैं व्यवस्था गर्नुपर्ने छ।" + allowance_ne,
                          f"{en} was promised by the employer; the contract makes the worker pay for it." + allowance_en,
                          d.get("src_wage")))
        elif b == "self" and d.get(minkey):
            out.append(_f(AMBER, f"{ne} आफैं व्यवस्था गर्नुपर्ने छ।" + allowance_ne + " सम्झौतामा भत्ता छ कि हेर्नुहोस्।",
                          f"{en} is the worker's to arrange." + allowance_en + " Check the contract includes it.",
                          d.get("src_wage")))

    # Hours
    ho, hc = num(offer.get("hours")), num(contract.get("hours"))
    if ho and hc and hc > ho:
        out.append(_f(AMBER, f"दैनिक काम घण्टा बढेको छ: {ho:g} → {hc:g}।", f"Daily hours increased: {ho:g} → {hc:g}."))
    hr = d.get("hours")
    if hc and hr and hc > hr["limit"]:
        job = (contract.get("job_title") or "").lower()
        exempt = any(k in job for k in hr.get("exempt_kw", ()))
        src = d.get("src_hours")
        if hr.get("hard_max") and hc > hr["hard_max"] and not exempt:
            out.append(_f(RED, f"दिनको {hc:g} घण्टा {d['ne']}मा ओभरटाइमसमेत गरी अधिकतम {hr['hard_max']} घण्टाभन्दा बढी हो।",
                          f"{hc:g} hours a day is above {d['en']}'s maximum of {hr['hard_max']} a day, overtime included.", src))
        elif exempt:
            out.append(_f(AMBER, f"दिनको {hc:g} घण्टा {d['ne']}को सामान्य सीमा {hr['limit']} भन्दा बढी छ, तर यो कामलाई कानुनले छुट दिन सक्छ। सम्झौतामा ओभरटाइम र बिदा हेर्नुहोस्।",
                          f"{hc:g} hours a day is above {d['en']}'s normal limit of {hr['limit']}, but the law may exempt this job. Check overtime pay and rest days.", src))
        elif hr["mode"] == "strict":
            out.append(_f(RED, f"सामान्य काम दिनको {hc:g} घण्टा {d['ne']}को सीमा {hr['limit']} घण्टाभन्दा बढी हो; {hr['limit']} घण्टापछिको काम ओभरटाइम हो र छुट्टै पारिश्रमिक पाउनुपर्छ।",
                          f"{hc:g} normal hours a day is above {d['en']}'s limit of {hr['limit']}; hours beyond {hr['limit']} are overtime and must be paid as overtime.", src))
        elif hr["mode"] == "or_weekly":
            out.append(_f(AMBER, f"दिनको {hc:g} घण्टा {hr['limit']} घण्टाभन्दा बढी छ। हप्तामा ४८ घण्टाभित्र भए मात्र कानुनसम्मत हुन्छ; हप्ताको जम्मा घण्टा सोध्नुहोस्।",
                          f"{hc:g} hours a day is above {hr['limit']}. It is lawful in {d['en']} only if the week stays within 48 hours; ask for the weekly total.", src))
        else:  # agreed
            out.append(_f(AMBER, f"दिनको {hc:g} घण्टा {hr['limit']} घण्टाभन्दा बढी छ; {d['ne']}मा यो सम्झौता गरेमा मात्र मिल्छ।",
                          f"{hc:g} hours a day is above {hr['limit']}; in {d['en']} that is allowed only if agreed.", src))

    # Duration
    yo, yc = num(offer.get("years")), num(contract.get("years"))
    if yo and yc and yo != yc:
        out.append(_f(AMBER, f"सम्झौता अवधि फरक छ: {yo:g} वर्ष → {yc:g} वर्ष।", f"Contract length changed: {yo:g} → {yc:g} years."))

    # Ticket and fee: the higher of the two figures counts, because the usual fraud is a legal fee on paper
    capped = d.get("fee_cap")
    if capped and "worker" in (offer.get("ticket"), contract.get("ticket")):
        out.append(_f(RED, "हवाई टिकट कामदारले तिर्नुपर्ने भनिएको छ; यो देशका लागि टिकट रोजगारदाताले तिर्नुपर्छ।",
                      "The worker is told to pay the air ticket; for this country the employer must pay it.", FEE_CAP_SRC))
    fo, fc = num(offer.get("fee")), num(contract.get("fee"))
    if fo is not None and fc is not None and fo != fc:
        out.append(_f(RED, f"शुल्क फरक छ: मागिएको रु {fo:,.0f}, सम्झौतामा रु {fc:,.0f}।",
                      f"Fee differs: NPR {fo:,.0f} asked, NPR {fc:,.0f} in the contract."))
    fees = [x for x in (fo, fc) if x is not None]
    if fees and capped:
        fee = max(fees)
        if fee > FEE_CAP_NPR:
            out.append(_f(RED, f"शुल्क रु {fee:,.0f} सरकारले तोकेको सीमा रु {FEE_CAP_NPR:,} भन्दा रु {fee-FEE_CAP_NPR:,.0f} बढी छ।",
                          f"Fee NPR {fee:,.0f} is NPR {fee-FEE_CAP_NPR:,.0f} above the Government cap of NPR {FEE_CAP_NPR:,}.", FEE_CAP_SRC))
        else:
            out.append(_f(GREEN, f"शुल्क रु {fee:,.0f} सीमाभित्र छ। बैंकबाट तिर्नुहोस् र रसिद लिनुहोस्।",
                          f"Fee NPR {fee:,.0f} is within the cap. Pay by bank and keep the receipt.", FEE_CAP_SRC))

    order = {RED: 0, AMBER: 1, GREEN: 2}
    return sorted(out, key=lambda f: order[f["level"]])


def check_fee(rec: dict, country: str) -> list[dict]:
    out = []
    amt = num(rec.get("amount"))
    d = DEST.get(country, {})
    if amt and d.get("fee_cap") and amt > FEE_CAP_NPR:
        out.append(_f(RED, f"तिरेको रु {amt:,.0f} सरकारले तोकेको सीमाभन्दा रु {amt-FEE_CAP_NPR:,.0f} बढी छ। यो अभिलेख उजुरीमा प्रमाण बन्न सक्छ।",
                      f"NPR {amt:,.0f} paid is NPR {amt-FEE_CAP_NPR:,.0f} over the Government cap. This record can support a complaint.", FEE_CAP_SRC))
    if rec.get("method") == "cash":
        out.append(_f(AMBER, "नगद भुक्तानीको प्रमाण कमजोर हुन्छ। रसिदको फोटो राख्नुहोस्; अर्को पटक बैंकबाट तिर्नुहोस्।",
                      "Cash leaves weak proof. Photograph any receipt; pay by bank next time."))
    if not rec.get("receipt_hash"):
        out.append(_f(AMBER, "रसिद छैन: यो अभिलेख ‘आफैंले घोषणा गरेको’ मानिन्छ।", "No receipt attached: this entry counts as self-declared."))
    return out


def _reds(findings):
    return [f for f in findings if f["level"] == RED]


def complaint_draft(findings: list[dict], ctx: dict) -> str:
    """Nepali draft the worker can take to the Department's complaint desk or online complaint system.
    Lists only RED findings."""
    lines = [
        "श्रीमान् महानिर्देशकज्यू,",
        "वैदेशिक रोजगार विभाग, ताहाचल, काठमाडौं।",
        "",
        "विषय: वैदेशिक रोजगार सम्झौतामा भएका असमानताबारे उजुरी।",
        "",
        f"म {ctx.get('worker_name') or '[नाम]'} (राहदानी नं. {ctx.get('passport') or '[नम्बर]'}) "
        f"{DEST.get(ctx.get('country', ''), {}).get('ne', '[देश]')} जान {ctx.get('agency') or '[म्यानपावर कम्पनी]'} "
        f"(इजाजतपत्र नं. {ctx.get('licence_no') or '[नम्बर]'}) मार्फत प्रक्रियामा छु। मलाई भनिएको प्रस्ताव र "
        "सही गर्न दिइएको सम्झौताबीच निम्न असमानता छन्:",
        "",
    ]
    lines += [f"{i}. {f.get('cx') or f['ne']}" for i, f in enumerate(_reds(findings), 1)]
    lines.append("")
    if ctx.get("photos"):
        lines.append("प्रस्ताव र सम्झौताका फोटो तथा तिनको डिजिटल छाप (hash) यसैसाथ संलग्न छन्।")
    lines += ["उक्त विषयमा छानबिन गरी उचित कारबाही गरिदिनुहुन अनुरोध गर्दछु।", "", "निवेदक,",
              ctx.get("worker_name") or "[नाम]", "सम्पर्क: [फोन]"]
    return "\n".join(lines)


def complaint_draft_en(findings: list[dict], ctx: dict) -> str:
    """English translation of complaint_draft. The worker files the Nepali original."""
    d = DEST.get(ctx.get("country", ""), {})
    lines = [
        "To the Director General,",
        "Department of Foreign Employment, Tahachal, Kathmandu.",
        "",
        "Subject: Complaint about discrepancies in a foreign employment contract.",
        "",
        f"I, {ctx.get('worker_name') or '[name]'} (passport no. {ctx.get('passport') or '[number]'}), am in the process of going to "
        f"{d.get('en', '[country]')} through {ctx.get('agency') or '[recruitment agency]'} (licence no. {ctx.get('licence_no') or '[number]'}). "
        "The offer made to me and the contract I was given to sign differ as follows:",
        "",
    ]
    lines += [f"{i}. {f.get('cx_en') or f['en']}" for i, f in enumerate(_reds(findings), 1)]
    lines.append("")
    if ctx.get("photos"):
        lines.append("Photos of the offer and the contract, with their digital fingerprints (hashes), are attached.")
    lines += ["I request that the matter be investigated and appropriate action taken.", "", "Applicant,",
              ctx.get("worker_name") or "[name]", "Contact: [phone]"]
    return "\n".join(lines)
