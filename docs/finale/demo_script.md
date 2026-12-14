# Demo and pitch script (finale, 22 Dec 2026)

Every number below is quoted from [`claims.md`](claims.md) (ids in brackets) or Appendix A of the plan. If
`python -m tools.claims --check` reports a difference, update this file before rehearsing. The team owns
the final words; this is the agent's draft.

**Roles.** Presenter **P** holds the clicker and tells the story. Driver **D** runs the laptop and answers
technical questions. Both must be able to do the whole pitch alone.

**Before going on stage**

- `mingw32-make demo` (or `python -m tools.demo`): dashboard on http://127.0.0.1:8000, full screen (`f`).
- Laptop in airplane mode. The dashboard, its font and every artifact are local.
- Press `r` to reset the replay; check the footer shows the run id.
- Backup recordings are in `docs/finale/videos/`; backup screenshots in `docs/finale/fig/screen_*.png`.

## 10-minute version

| Time | Who | On screen | Words |
| --- | --- | --- | --- |
| 0:00–0:40 | P | Slide 1 | "This October, IFSCA made GPUs leasable at GIFT City [A1]: the same toolkit that built GIFT's aircraft-leasing cluster, now for the hardware behind AI. IFSCA's consultation paper cites an estimate of 650,000 to 700,000 GPUs and 23 billion dollars over five years [A2]. Every one of those leases hides one bet: what is this GPU worth when it comes back? Today nobody can answer that for a specific card. We built the tool that does." |
| 0:40–1:40 | P | Slides 3–4 | "Lenders' residual estimates run from 10% to 60% [A3]. Even the best market curve missed: Silicon Data's June curve implied about $2.57 an hour for H100 in late November; the index finished at $3.08 [A4]. GPU debt is priced on the customer, not the chip: SOFR plus 225 with investment-grade offtake, 800 to 900 without [A6]. That's where Indian AI clouds sit. IFSCA's paper says obsolescence drives value for the class. We agree. That's the market leg: an index sets it, and futures will hedge it once the CFTC approves them [A7]. But a lessor remarkets *this* card, and nobody prices how hard *this* card was run." |
| 1:40–2:30 | P | Slide 5 (Titan curve) | "30,207 identical GPUs in one machine [T1]. Cards where the air was hottest carried 13.8 times the failure hazard, controlling for batch and slot [T3]. Within a 36-month lease, 22.5% of the hottest cards were dead, versus 1.3% of the coolest [T5, T6]. Same chip, same price, same flat rent. The careful lessee subsidises the careless one, and leaves." |
| 2:30–3:00 | P | Slide 6 | "Aircraft lessors solved this decades ago: maintenance reserves per flight hour, against a logbook everyone trusts. Chirayu is that logbook for GPUs. The GSU is an accelerated-life clock: an hour at reference heat and power is one GSU, hotter and harder runs it faster. The witness is a power meter the lessee doesn't control." |
| 3:00–3:45 | D | **Screen 1: Book** (`1`) | "A lessor's book: 500 leases [B1], three Indian AI-cloud lessees whose behaviour comes from 400 real labelled job traces [X1]. The book is synthetic; failures come from a real 30,207-GPU fleet. Marks, LTV, expected loss 5.9% and VaR99 26.7% of pool cost [B3, B4]. And this bar shows where the tail comes from: 78% market, 5% condition, 16% default [B6–B8]. Futures take the first slice once approved; we price and meter the second; credit enhancement takes the third." |
| 3:45–4:45 | D | **Screen 2: Price** (`2`) | Light load on the left, bursty on the right. "Same GPU, same hours. The light lessee saves $3,336 over 36 months, the bursty one pays $5,185 more [P1, P2], and the lessor earns its 12% either way [P3]. The grey line is the flat rent everyone pays today." Optional: drag the power cap to 80% with heavy steady training selected: "Cap the card at 80% and the reserve falls $31.16 a month for 5% less throughput [P6]." |
| 4:45–5:45 | P/D | **Screen 3: Value** (`3`) | "Now the lessor and its lender. Without condition data the lessor carries an expected loss of 10.0% of pool cost; with rent and reserve following condition it is 5.9% [V1, V2]. Residual-value insurance falls from $2,332 to $1,298 per GPU, 44% less [V8, V9]. For the senior lender alone the gain is small: 0.64 points more advance, about 2.1 bp a year [V4, V5], less than our 16 bp fee [V7]. So the fee is paid out of the lessor's loss and the insurance premium, not the loan spread. The tail is mostly market: VaR99 moves only from 26.1% to 25.5% [V3]." |
| 5:45–7:15 | D | **Screen 4: Trust** (`4`) | Replay a real Summit node. "Blue is what the lessee's server reports. Orange is the power supply, which the lessee doesn't control." Press `i`: "Now the lessee under-reports by 20%." When the banner fires, read its number: "Caught in N minutes of machine time (across 10 test injections in this window: 6 to 7 [D13]), and on Book this lease's mark has switched to worst case." Fleet tab: "Across 340 held-out real Summit nodes [D1]: a 20% under-report is caught within an hour 44% of the time, and 100% of the time when the card is busy, above 60% load [D4, D6]. False alarms run at 24.5 per 1,000 node-days, above our target of 10 [D2, D3]; an alarm triggers worst-case billing and a check, not a default. The most a cheater hides before the alarm is 8 cents per GPU per event at the 95th percentile [D9], against a $34 re-billed month if caught [D11]. **The only way to beat the witness is to actually run the GPU cooler, which is exactly what the reserve is meant to buy.**" |
| 7:15–8:15 | P | Slides 10–11 | "Monitoring exists: Aravolta, NVIDIA Fleet Intelligence. Valuation exists: AM Compute, Silicon Data's residual curve. Residual insurance exists. We found no product that prices per-use GPU wear during a lease and verifies it against an independent power source. Business model: a per-GPU-month fee, under the loss it removes." |
| 8:15–9:15 | P | Slide 12 | "The GIFT path: the TechFin and Ancillary Services Regulations, or IFSCA's FinTech Sandbox for a pilot. The ledger is identified-asset evidence, the Ind AS 116 test in IFSCA's own paper. Pilot design: 8 to 64 GPUs, the colocation PDU as the witness, an open GSU specification." |
| 9:15–10:00 | P | Slide 13 | "Aircraft lessors lend against an engine because its logbook is trusted. Chirayu gives every GPU leased out of GIFT a logbook a lender can trust. Our ask: one GIFT lessor or IFSC banking unit and one Indian GPU cloud for a pilot starting in January." Stop talking. |

## 7-minute cut

Merge slide 3 into slide 4 (one sentence on the 10–60% range and the curve miss), drop slide 7 (the demo
shows the architecture), and shorten slide 11 to "We found no product that prices per-use GPU wear during a
lease against a meter the lessee can't edit." **Never cut slide 12.**

## 3-minute cut

0:00–0:30 hook (slide 1) · 0:30–1:15 Titan (slide 5: 13.8× hazard; 22.5% vs 1.3% dead in 36 months) ·
1:15–2:30 Trust screen: press `i`, alarm within minutes of machine time (read the banner), "the only way to beat the witness is to run
cooler" · 2:30–3:00 the ask (slide 13).

## Demo safety

- If anything hangs for more than 5 s, D says "let me show you the recording", plays the matching file from
  `docs/finale/videos/` and moves on. Rehearse the switch at least twice.
- Keys: `1`–`4` screens, `i` inject the 20% under-report, `r` reset, `f` full screen.
- The physical witness prop (B5) is not part of this demo: the Tapo variables were not set, so it was skipped
  and is not mentioned anywhere.
