# Q&A bank

From PLAN §10, with the numbers filled from [`claims.md`](claims.md) (ids in brackets). Answer, evidence, stop.

## IFSCA / GIFT jurors

1. **"Our paper says obsolescence, not wear, drives value."** For the average card, yes. We price that leg with
   the market curve, and futures will hedge it once the CFTC approves them [A7]. Lessors remarket individual
   cards, and Titan shows 13.8× the failure hazard between identical cards (Cox model, controlling for batch and
   slot) [T3]. That spread is what a flat rent mis-prices.
2. **"Is Chirayu itself regulated?"** We are a technology and analytics provider to lessors, not a lender. The
   likely route is the TechFin and Ancillary Services Regulations, 2025, or the 2026 FinTech Sandbox Framework for
   a pilot; we'd confirm with IFSCA.
3. **"What does a GIFT lessor gain?"** Rent that follows risk, a reserve account, monthly marks lenders accept,
   and evidence that the identified asset is the one leased (the Ind AS 116 test in your paper). On our book the
   lessor's expected loss falls from 10.0% to 5.9% of pool cost [V1, V2].
4. **"No GPU lease has happened at GIFT yet."** Right, which is why the tooling has to exist before the first
   deal, as it did for aircraft.

## Bankers / finance

5. **"How do you define loss?"** Residual shortfall against the residual assumed at pricing, net of the reserve
   balance. For defaults, the PV of remaining rent plus residual, minus repossession value. No netting across
   leases.
6. **"Your tranching targets are made up."** They are illustrative and labelled. The Value screen shows the
   sensitivity across senior targets of 0.25–2%. The spreads come from 2026 GPU-backed deals (SOFR+225 vs
   +800–900 [A6]).
7. **"Why would a lessee accept a meter?"** USD.AI already requires an on-site monitoring node in its GPU loans.
   Careful lessees pay less under Chirayu than under a flat rent: the light archetype saves $3,336 over 36
   months [P1].
8. **"Reserves make the lease look expensive."** The flat rent already prices the average risk. Reserves move
   cost from careful lessees to careless ones; the lessor's yield is unchanged at 12% [P3].
9. **"Futures don't trade yet."** Correct: announced, awaiting CFTC approval, CME launch date TBD [A7]. The
   hedge is optional; pricing condition doesn't depend on it. We show the method (h* = ρσ_V/σ_F) and estimate
   no ratio from a single snapshot.
10. **"The book is synthetic."** Yes, and we say so. Behaviour comes from 400 real labelled job traces [X1],
    failures from a real 30,207-GPU fleet [T1]. That's why our ask is a pilot.
11. **"The lender saving is tiny."** It is: 0.64 points of senior advance, about 2.1 bp a year [V4, V5], below
    our 16 bp fee [V7]. We report it as computed, never tuned. The value sits with the lessor (expected loss 10.0%
    → 5.9% of pool cost) and the residual insurer (premium −44%) [V1, V2, V9]. The tail is mostly market risk,
    which condition data does not remove [B6].

## Technologists

12. **"Titan failures were an unusual failure mode."** Yes, Titan had an unexpected GPU failure wave from late
    2015 to early 2017. ORNL found its hazard depended on heat dissipation and scheduling. That's the lessor's
    lesson: latent defects exist, and operating conditions decide which cards die within a lease term. We
    control for batch.
13. **"Your table shows 3.3 vs 6.5 failures per 100 GPU-years [T10]. That's 2×, not 13.8×."** Crude rates per
    GPU-year mix cards of different ages. Hot-cage slots were refilled with fresh replacement cards that hadn't
    aged yet, which dilutes the rate. The hazard ratio compares cards at the same age, batch and slot. The
    number a lessor cares about is the 36-month failure share: 22.5% vs 1.3% [T5, T6].
14. **"V100 and K20X are old."** We transfer relative effects and detection physics (power in = heat out) only.
    H100 baselines come from published H100 studies (Meta, NCSA Delta, Llama 3).
15. **"Can the lessee fake the power supply too?"** The witness is the lessor's or the colo's meter, not the
    lessee's. Faking it means tampering with a third party's sealed hardware. The only undetectable strategy is
    running cooler, which is what we want.
16. **"Is Summit's PSU reading really independent?"** It is a different sensor on a different path
    (power-supply input vs on-chip GPU power). PSU power also includes CPUs, memory and fans, so we fit an
    offset and gain per node rather than demand equality. At the pilot, the witness is physically separate
    hardware.
17. **"How often does it cry wolf?"** 24.5 false alarms per 1,000 clean node-days on 340 held-out nodes, above
    our target of 10 [D1–D3]. An alarm switches the lease to worst-case billing and triggers a check; it is not a
    default. Detection is strongest where wear is: a 20% under-report above 60% load is caught within an hour
    every time [D6]; at idle there is almost no wear to hide.
18. **"Temperature can be under-reported without touching power."** That's why billing uses a temperature floor
    implied by witnessed power (−2σ). Small offsets can't lower the bill below that floor. A separate
    thermal-consistency check catches a 10 °C lie in every held-out case [D14] but raises 178 false alarms per
    1,000 node-days [D15], so we use it only as a corroborating flag.
19. **"Why not NVIDIA Fleet Intelligence?"** It runs on the operator's host, and NVIDIA sells the asset whose
    useful life is being argued about. A wear judge must be neutral.
20. **"Reliability constants are guesses."** Each has a range and a source or an assumption flag: 104
    parameters, 46 of them assumptions [X2]. The archetype ranking is stable across the ranged parameters; that
    ranking is what the reserve needs.
21. **"Privacy: does the meter see workloads?"** No. Power, temperatures, error counters and clocks only. No job
    content.

## Academics / mechanism design

22. **"Is truthful reporting incentive-compatible?"** In our attack grid every attack is detected, unprofitable
    under the worst-case billing rule, or capped at the 2-sigma temperature floor: all 6 contract rules hold
    [D12]. The most hidden before an alarm is $0.08 per GPU per event for a 20% under-report (p95) [D9], against
    a $34 re-billed month [D11]. Formalising this is our principal–agent paper.

## Anyone

23. **"What's next in January?"** A pilot with one lessor and one GPU cloud: 8–64 GPUs, the colo PDU as witness,
    NVML meter live, GSU billing shadow-run against the existing lease for 3 months.
24. **"Why you two?"** ML infrastructure and quant background; the code is public and reproducible today
    (`make finale`). *(Team to add their own credentials.)*
