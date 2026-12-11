# Afnai (आफ्नै) — the worker's own copy

Every system in Nepal's labour-migration corridor holds a record about the worker: the Department of Foreign Employment's permit system, the destination's visa and contract systems, the recruitment agency's files. The worker is the only party without one.

Afnai is a working prototype of that missing record ([2½-minute demo, English and Nepali](https://youtu.be/4v7ICcsgZuc)). A worker going abroad can:

- **check the contract against the offer.** Enter what you were promised and what the contract you are asked to sign says. Fixed rules compare the two and check both against the destination's labour law and Nepal's recruitment-fee rules. Every finding is in Nepali and English and cites its source.
- **record fees paid.** Recruitment costs are mostly paid in cash without a receipt. A dated entry with an optional photo of any receipt (stored under its SHA-256 fingerprint) is a first record of what was paid, to whom and how.
- **keep the record.** Entries are kept in an append-only, hash-chained ledger and can be exported in an open format shaped on [W3C Verifiable Credentials 2.0](https://www.w3.org/TR/vc-data-model-2.0/).
- **draft a complaint.** Serious findings become a complaint letter in Nepali, with an English translation, for the Department's complaint desk or its online complaint system ([DoFE press note, 19 Mangsir 2083](https://dofe.gov.np/content/374/department-of-foreign-employment-launches-fraud-control-campaign-along-with-seven-digital-service-systems/)).
- **look up an agency licence** in a sample of the Department's published list.

Afnai only informs the worker. It never recruits, charges, ranks or selects anyone. **It is not legal advice.**

## Run it

```bash
pip install -r requirements.txt
PORT=8790 python3 app.py          # http://127.0.0.1:8790  (?lang=en for English-first screens)
python3 tests/test_rules.py       # 17 tests
```

It binds to 127.0.0.1, accepts form posts only from its own origin, and caps uploads at 10 MB. `AFNAI_DB` and `AFNAI_UPLOADS` set where the ledger and uploads are kept. `/check?sample=1` and `/fee?sample=1` load a made-up case. No real worker, employer or agency is used: licence 9999/080/81 does not exist.

## Rules and sources (checked 11 December 2026)

| Rule | Source |
|---|---|
| Qatar minimum wage: QAR 1,000 basic; QAR 300 food and QAR 500 housing if not provided | Ministerial Decision No. 25 of 2020 (under Law No. 17 of 2020), art. 2 |
| Qatar hours: 8 a day, 48 a week; 10 a day with overtime; some jobs exempt (art. 76) | Labour Law No. 14 of 2004, arts. 73, 74, 76 |
| Saudi Arabia hours: 8 a day, or 48 a week under a weekly standard | Labour Law, art. 98 |
| UAE hours: 8 a day or 48 a week; overtime at most 2 hours a day | Federal Decree-Law No. 33 of 2021, arts. 17(1), 19 |
| Kuwait hours: 48 a week or 8 a day; overtime at most 2 hours a day | Law No. 6 of 2010, arts. 64, 66 |
| Bahrain hours: 48 a week; 8 a day unless otherwise agreed, never above 10 | Law No. 36 of 2012, arts. 51(a), 53(a) |
| Oman hours: 8 a day, 40 a week; 12 a day with overtime | Labour Law (Royal Decree 53/2023), arts. 70, 71 |
| Malaysia minimum wage: RM 1,700 a month | Minimum Wages Order 2024 [P.U.(A) 376/2024], paras. 3, 5 |
| Malaysia hours: 8 a day, 45 a week | Employment Act 1955, s. 60A(1), as amended by Act A1651 |
| Fee cap NPR 10,000 and employer-paid visa and ticket for Malaysia and the six Gulf states | Nepal, Ministry of Labour decision of 9 June 2015 ("free visa, free ticket") |
| Licensed agencies (sample) | DoFE list of licensed agencies' branch offices, Dec 2024 ([page](https://dofe.gov.np/content/97/details-of-branch-offices-of-licensed-foreign/)) |

Some primary portals refused automated access, so several texts were read from official copies hosted elsewhere. The rules change: Malaysia has announced RM 2,000 from June 2027 (not yet gazetted), and Nepal announced a bill in December 2026 to repeal the free-visa, free-ticket policy (not enacted). The daily-hours rules ignore Ramadan schedules and the weekly totals, which the form does not yet collect.

## Limits of this prototype

- **The licence register is a sample.** 104 licence numbers were read by OCR from a scanned PDF of agencies with branch offices; names may be cut short or missing. A licence not found in it is a prompt to check with the Department, not evidence that the agency is unlicensed.
- **The ledger is consistent, not yet signed.** An in-place edit of any past entry breaks the chain. Deleting the newest entries, or rehashing everything, is not detected without device-key signatures or an outside anchor; both are next steps.
- **One local user.** No accounts or sync. Uploads stay on the machine running Afnai.
- **Rules are a starting set** for seven destinations and need review by a lawyer in each before real use.

## What comes next

Nepali voice for workers who would rather speak than type; reading photographed contracts; signed, portable records; an open fee index by corridor, job and agency; an open protocol that employers, licensed agencies and municipal employment desks can publish to; co-design and a pilot with outgoing and returning workers.

## License

MIT. See [LICENSE](LICENSE).
