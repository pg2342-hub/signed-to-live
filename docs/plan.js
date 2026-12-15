// The same rollout plan as stl/plan.py, for the page. tests/test_js_parity.py checks the two agree on every agency.
(function (root) {
  const HOLIDAYS = new Set(["2026-11-11", "2026-11-26", "2026-12-25", "2027-01-01", "2027-01-18", "2027-02-15", "2027-05-31",
    "2027-06-18", "2027-07-05", "2027-09-06", "2027-10-11", "2027-11-11", "2027-11-25", "2027-12-24", "2027-12-31"]);
  const SVC = ["nursing", "pt", "ot", "speech", "social", "aide"];
  const THERAPY = ["pt", "ot", "speech"];

  function iso(d) { return d.toISOString().slice(0, 10); }
  function addBusinessDays(startIso, n) {
    const d = new Date(startIso + "T12:00:00Z");
    while (n > 0) {
      d.setUTCDate(d.getUTCDate() + 1);
      const wd = d.getUTCDay();
      if (wd !== 0 && wd !== 6 && !HOLIDAYS.has(iso(d))) n -= 1;
    }
    return iso(d);
  }
  // Python's round() rounds halves to even; match it so the page and the repo never disagree.
  function pyRound(x) {
    const f = Math.floor(x), diff = x - f;
    if (Math.abs(diff - 0.5) < 1e-9) return f % 2 === 0 ? f : f + 1;
    return Math.round(x);
  }
  // CMS rates have two decimals; round half up to one decimal in integer steps, exactly as stl/plan.py does.
  function fmt1(x) { const v = Math.round(x * 100); return (Math.floor((v + 5) / 10) / 10).toFixed(1); }

  function agency(row) {
    const [ccn, name, city, state, phone, own, svc, certified, stars, timely, info, episodes] = row;
    return {
      ccn, name, city, state, phone,
      ownership: { P: "PROPRIETARY", N: "NON-PROFIT", G: "GOVERNMENT OPERATED" }[own] || null,
      services: SVC.filter((s, i) => svc[i] === "1"),
      certified, stars, timely, info_provider: info, episodes,
    };
  }

  function size(a, C, beyond, perWeek) {
    if (!a.episodes) return { known: false, why: "no_episodes" };
    const periods = a.episodes / C.EPISODE_YEARS * beyond;
    const svc = new Set(a.services);
    const nurseV = svc.has("nursing") ? periods * C.NURSING_VISITS_PER_PERIOD / 52 : 0;
    const therV = THERAPY.some(t => svc.has(t)) ? periods * C.THERAPY_VISITS_PER_PERIOD / 52 : 0;
    const nurses = nurseV ? Math.max(1, Math.ceil(nurseV / perWeek)) : 0;
    const therapists = therV ? Math.max(1, Math.ceil(therV / perWeek)) : 0;
    if (!(nurses + therapists)) return { known: false, why: "no_services" };
    return {
      known: true,
      ffs_episodes_per_year: pyRound(a.episodes / C.EPISODE_YEARS),
      periods_per_year: pyRound(periods),
      visits_per_week: pyRound(periods * C.VISITS_PER_PERIOD / 52),
      admissions_per_year: pyRound(periods / C.PERIODS_PER_USER),
      nurses, therapists, charting_clinicians: nurses + therapists,
    };
  }

  function waves(sz, C) {
    if (!sz.known) return [{ who: "All clinicians (count to confirm at kickoff)", discipline: "all", people: null, group: 1, day: C.FIRST_TRAINING_DAY }];
    const out = [];
    for (const [disc, label] of [["nurses", "Nurses"], ["therapists", "Therapists"]]) {
      const n = sz[disc];
      const groups = n ? Math.ceil(n / C.TRAINING_GROUP) : 0;
      for (let g = 0; g < groups; g++) {
        out.push({ who: `${label}, group ${g + 1} of ${groups}`, discipline: disc, people: Math.min(C.TRAINING_GROUP, n - g * C.TRAINING_GROUP) });
      }
    }
    out.forEach((w, i) => { w.group = i + 1; w.day = C.FIRST_TRAINING_DAY + Math.floor(i / C.SESSIONS_PER_DAY); });
    return out;
  }

  function flags(a, sz, liveDay, C) {
    const out = [];
    const t = a.timely;
    if (t !== null && t !== undefined && t < C.NATIONAL_TIMELY_START - 3) {
      out.push({ key: "late_start", text: `Care started on time in ${fmt1(t)}% of admissions in 2025, against ${fmt1(C.NATIONAL_TIMELY_START)}% nationally. Ask how referrals reach a nurse today; intake is the follow-on conversation.` });
    }
    const p = a.info_provider;
    if (p !== null && p !== undefined && p < C.NATIONAL_INFO_TO_PROVIDER - 10) {
      out.push({ key: "handoff_gap", text: `Health information reached the next provider in ${fmt1(p)}% of transfers, against ${fmt1(C.NATIONAL_INFO_TO_PROVIDER)}% nationally. Show the discharge and transfer notes in training.` });
    }
    if (!sz.known) out.push({ key: "unsized", text: `${sz.why === "no_episodes" ? "CMS has no episode count for this agency" : "CMS lists no nursing or therapy service for this agency"}, so the clinician count is unknown. Get the roster before booking training.` });
    if (a.certified && a.certified >= 2024) out.push({ key: "new_agency", text: `Medicare-certified in ${a.certified}. Expect a small team still building its documentation habits.` });
    if (sz.known && sz.charting_clinicians > 40) out.push({ key: "super_users", text: `About ${sz.charting_clinicians} clinicians will chart. Name one super user per 10 so questions stay inside the agency.` });
    if (liveDay > C.TARGET_LIVE_DAY) out.push({ key: "past_target", text: `Training runs to business day ${liveDay - 1}, past the 14-day go-live target. Add a third session a day or train super users first.` });
    const svc = new Set(a.services);
    const missing = THERAPY.filter(x => !svc.has(x));
    if (svc.has("nursing") && missing.length && missing.length < 3) {
      const names = { pt: "physical", ot: "occupational", speech: "speech" };
      out.push({ key: "therapy_scope", text: "Does not offer " + missing.map(m => names[m]).join(" or ") + " therapy, so those note types can be left out of training." });
    }
    return out;
  }

  function build(a, signed, C, beyond, perWeek) {
    beyond = beyond ?? C.BEYOND_FFS; perWeek = perWeek ?? C.VISITS_PER_CLINICIAN_WEEK;
    const sz = size(a, C, beyond, perWeek);
    const wv = waves(sz, C);
    const lastTraining = Math.max(C.FIRST_TRAINING_DAY, ...wv.map(w => w.day));
    const liveDay = Math.max(C.TARGET_LIVE_DAY, lastTraining + 1);
    const milestones = [
      { key: "kickoff", day: C.KICKOFF_DAY, title: "Kickoff call with the administrator and director of nursing" },
      { key: "access", day: C.ACCESS_DUE_DAY, title: "EMR access granted and clinician roster received" },
      ...wv.map(w => ({ key: `wave${w.group}`, day: w.day, title: `Training: ${w.who}` })),
      { key: "live", day: liveDay, title: "Go-live: every trained clinician charts with the AI on new visits" },
      { key: "adoption", day: C.ADOPTION_CHECK_DAY, title: "30-day adoption check by discipline" },
      { key: "value", day: C.VALUE_REVIEW_DAY, title: "First value review with agency leadership" },
    ];
    milestones.forEach(m => { m.date = addBusinessDays(signed, m.day); });
    return {
      ccn: a.ccn, name: a.name, city: a.city, state: a.state, phone: a.phone, ownership: a.ownership,
      services: a.services, certified: a.certified, stars: a.stars, signed,
      size: sz, waves: wv, live_day: liveDay, live_date: addBusinessDays(signed, liveDay),
      on_target: liveDay <= C.TARGET_LIVE_DAY, milestones, flags: flags(a, sz, liveDay, C),
    };
  }

  const api = { agency, build, addBusinessDays };
  if (typeof module !== "undefined") module.exports = api; else root.Plan = api;
})(this);
