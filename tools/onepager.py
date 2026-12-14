"""F4 one-page leave-behind (PLAN §5 F4): docs/finale/onepager.html -> onepager.pdf (A4).

Numbers come from the claims ledger (tools/claims.py), so the page cannot drift from artifacts/.
The PDF is printed by Playwright's Chromium (`npx playwright pdf`, from web/). Team names, emails
and phone numbers are placeholders for the team to fill in: they are not in the repo.
"""
from __future__ import annotations

import io
import shutil
import subprocess
import sys

from tools.artifacts import ROOT
from tools.claims import CLAIMS

OUT_HTML = ROOT / "docs" / "finale" / "onepager.html"
OUT_PDF = ROOT / "docs" / "finale" / "onepager.pdf"
REPO = "https://github.com/kalpshah18/Chirayu"


def c(cid: str) -> str:
    for i, _what, fn, fmt, _src in CLAIMS:
        if i == cid:
            return fmt(fn())
    raise KeyError(cid)


def qr_svg(url: str) -> str:
    import qrcode
    import qrcode.image.svg

    img = qrcode.make(url, image_factory=qrcode.image.svg.SvgPathImage, box_size=8, border=1)
    buf = io.BytesIO()
    img.save(buf)
    return buf.getvalue().decode("utf-8").split("?>", 1)[-1]


def html() -> str:
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>Chirayu: a logbook a lender can trust</title>
<style>
@page {{ size: A4; margin: 14mm 15mm; }}
body {{ font-family: Inter, "Segoe UI", Arial, sans-serif; color: #1a202c; font-size: 10.5pt; line-height: 1.4; margin: 0; }}
h1 {{ font-size: 24pt; margin: 0; letter-spacing: -0.5px; }}
.tag {{ color: #4a5568; font-size: 12pt; margin: 2mm 0 5mm; }}
.nums {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 4mm; margin: 4mm 0 5mm; }}
.n {{ border: 1px solid #e2e8f0; border-radius: 3mm; padding: 3mm 4mm; }}
.n b {{ display: block; font-size: 20pt; color: #2b6cb0; line-height: 1.1; }}
.n span {{ font-size: 9pt; color: #4a5568; }}
h2 {{ font-size: 12pt; margin: 4mm 0 1.5mm; }}
.flow {{ display: flex; align-items: center; gap: 2mm; font-size: 9.5pt; margin: 2mm 0; flex-wrap: nowrap; }}
.flow div {{ border: 1.5px solid #4a5568; border-radius: 2mm; padding: 1.5mm 2.5mm; text-align: center; }}
.flow .m {{ border-color: #2b6cb0; }} .flow .w {{ border-color: #dd6b20; }}
.flow i {{ color: #718096; font-style: normal; }}
ul {{ margin: 1mm 0; padding-left: 5mm; }} li {{ margin: 0.8mm 0; }}
.ask {{ background: #ebf4ff; border-radius: 3mm; padding: 3mm 4mm; font-size: 11.5pt; margin-top: 4mm; }}
.foot {{ display: flex; justify-content: space-between; align-items: flex-end; margin-top: 5mm; }}
.foot svg {{ width: 28mm; height: 28mm; }}
.small {{ font-size: 8pt; color: #718096; }}
.team div {{ margin: 0.6mm 0; }}
</style></head><body>
<h1>Chirayu</h1>
<div class="tag">A logbook a lender can trust for every leased GPU. Rent and maintenance reserves follow how hard
each card is run, measured against a power meter the lessee cannot edit.</div>

<div class="nums">
  <div class="n"><b>{c("T3")}</b><span>the failure hazard of the hottest vs coolest identical Titan GPUs (Cox model,
  controlling for batch and slot): {c("T5")} vs {c("T6")} dead within 36 months, {c("T1")} cards</span></div>
  <div class="n"><b>{c("D13")} min</b><span>machine time to catch a 20% under-report, at 10 test points in a replay of a real
  Summit node; on {c("D1")} held-out nodes, {c("D6")} caught within 1 h above 60% load, at most {c("D9")}
  hidden per event (p95)</span></div>
  <div class="n"><b>{c("V1")} → {c("V2")}</b><span>lessor expected loss (% of pool cost) once rent and reserve follow
  condition; residual insurance {c("V9")} cheaper; senior lender +{c("V5")}/yr</span></div>
</div>

<h2>The problem</h2>
<ul>
<li>IFSCA made GPUs leasable at GIFT (IFSCA/GN/2026/017). Every lease is a bet on the card's value at return;
lenders' residual estimates run from 10% to 60%.</li>
<li>The market leg has an index, and futures are announced and awaiting CFTC approval. The unit leg, how hard
<em>this</em> card was run, is unpriced: a flat rent makes careful lessees subsidise careless ones.</li>
</ul>

<h2>How it works</h2>
<div class="flow">
  <div class="m">Meter<br><span class="small">GPU power, temp</span></div><i>+</i>
  <div class="w">Witness<br><span class="small">PSU / PDU power</span></div><i>→</i>
  <div>Ledger<br><span class="small">signed chain, CUSUM</span></div><i>→</i>
  <div>GSU<br><span class="small">wear clock</span></div><i>→</i>
  <div>Risk desk<br><span class="small">price, reserve, marks</span></div><i>→</i>
  <div>Lessor · lender · insurer</div>
</div>
<ul>
<li><b>Price:</b> light lessee saves {c("P1")} over 36 months vs a flat rent; bursty pays {c("P2")} more; the lessor
earns {c("P3")} either way.</li>
<li><b>Trust:</b> the only way to beat the witness is to run the GPU cooler, which is what the reserve is meant to
buy. Every attack in our grid is detected, unprofitable, or capped at the temperature floor.</li>
<li><b>Honest limits:</b> synthetic book (behaviour from {c("X1")} real job traces); K20X/V100 effects transfer as
relative effects only; {c("D2")} false alarms per 1,000 node-days, above our target of {c("D3")}.</li>
</ul>

<div class="ask"><b>Our ask:</b> one GIFT lessor or IFSC banking unit and one Indian GPU cloud for a pilot starting
in January: 8–64 GPUs, the colocation PDU as the witness, GSU billing shadow-run for 3 months.</div>

<div class="foot">
  <div class="team">
    <div><b>[Name]</b> · [email] · [phone]</div>
    <div><b>[Name]</b> · [email] · [phone]</div>
    <div class="small">IIT Gandhinagar · GIFT FutureLab Grand Challenge 2026–27 · every number:
    docs/finale/claims.md · reproduce: make finale</div>
  </div>
  <div style="text-align:center">{qr_svg(REPO)}<div class="small">{REPO.replace("https://", "")}</div></div>
</div>
</body></html>
"""


def main() -> int:
    OUT_HTML.write_text(html(), encoding="utf-8")
    print(f"wrote {OUT_HTML.relative_to(ROOT).as_posix()}")
    npx = shutil.which("npx") or shutil.which("npx.cmd")
    if npx is None:
        print("npx not found: open onepager.html in a browser and print to PDF (A4)")
        return 0
    subprocess.run([npx, "playwright", "pdf", "--paper-format", "A4", OUT_HTML.as_uri(), str(OUT_PDF)],
                   cwd=ROOT / "web", check=True)
    print(f"wrote {OUT_PDF.relative_to(ROOT).as_posix()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
