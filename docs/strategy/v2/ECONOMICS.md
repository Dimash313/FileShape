# Infrastructure and unit economics

## Evidence and hosting alternatives

Public list pages accessed 2026-12-05 UTC. USD prices below are rate-card evidence, subject to region, tax, billing minimum, availability and usage. Actual FileUnfold production costs, payout, availability, file workload and infrastructure performance are **unmeasured**. Pages show options for quote review, with no vendor selected.

| Vendor example | Observed public detail | Budget consequences and evidence to obtain |
| --- | --- | --- |
| DigitalOcean Basic Droplets | USD 24/mo for 2 vCPUs/4 GiB RAM/80 GiB SSD/4,000 GiB transfer and USD 48/mo for 4 vCPUs/8 GiB/160 GiB SSD/5,000 GiB transfer, up to published monthly caps | Control + one worker from these examples totals USD 72/mo. Shared CPU, physical SSD/headroom, performance variance, backup, database/replicas, volumes and observability need separate qualification. [Droplet rate card](https://www.digitalocean.com/pricing/droplets) |
| DigitalOcean Spaces | USD 5/mo base, 250 GiB included; storage above base USD 0.02/GiB, additional outbound USD 0.01/GiB as described by provider | Illustrative minimum two nodes + Spaces = USD 77/mo before any extra services. Verify endpoint regional constraints, bundled transfer accounting and retained/multipart objects. [Spaces](https://www.digitalocean.com/pricing/spaces-object-storage) |
| Cloudflare R2 Standard | USD 0.015/GB-month, USD 4.50/million Class A and USD 0.36/million Class B requests, R2 direct egress listed free | Compute, CDN/other-provider transfer, regional/data location and request volume remain separate. E.g. 2,000 parts can be material per job. [R2](https://developers.cloudflare.com/r2/pricing/) |
| Backblaze B2 | USD 6.95/TB-month advertised for pay-as-you-go, egress free up to 3× average monthly stored volume then USD 0.01/GB | Fast deletion can keep stored volume small relative to download volume. Check delivery topology, units, transaction fees and data location separately. [B2](https://www.backblaze.com/cloud-storage/pricing) |
| Web processor fee example | Stripe Spain page lists 1.5% + EUR 0.25 for standard EEA cards, other cards/currencies differ | Fixed fee bites per separately billed term. This EUR example sets no rate for RUB or USD. Check provider/operator eligibility, tax, FX, refunds and disputes. [Stripe Spain](https://stripe.com/en-es/pricing) |
| Telegram Stars rewards | Developer terms indicate USD 0.013 equivalent per Star, subject to eligibility/value and timing. Private-chat topics can trigger an additional documented fee | 199 × 0.013 = USD 2.587 gross reference, distinct from user purchase price, before deductions or collection. Model delayed cash, unavailable payouts and reversal exposure. [Telegram developer terms §6.2](https://telegram.org/tos/bot-developers#6-2-4-rewards-for-stars) |

Use controlled, isolated small-scale infrastructure only after separate owner approval. Quote single-instance, limited staged load and resilient replicas separately. Calculate capacity once: attribute either reserved infrastructure to users/jobs by utilization and show idle cost separately, or put the reserved minimum in fixed expenses and incremental overage in job cost. Avoid charging the model the same compute/storage or support twice. Keep separate rates for ingested, retained, decoded and delivered bytes, including provider/minimum rounding. Use quoted GiB rates on bytes ÷ 2³⁰ and decimal GB rates on bytes ÷ 10⁹. Keep file bytes distinct from reserved allowance.

## Calculation model

Use one channel, currency and service period at a time. Ledger recognition is separate from cash collection. For a term with T months and P total price, illustrative monthly net **r = (P − tax collected from P − payout fees − expected refunds/chargebacks and net FX cost) / T**. Use actual service days and allocate contractual obligations by origin when modelling accounting. Percent/fixed fees apply per collected order to its actual eligible base, and refunds must use the provider settlement amount with unreturned fees attributable once. Actual refunds, reversals and unpaid receivables require versioned reconciled evidence. For XTR substitute **XTR × eligible monetary reward per Star** for nominal P, convert only under evidenced payout/FX terms. Avoid counting a provider deduction again as variable expense. [V1 accounting foundations](../../product/BUSINESS_FOUNDATION.md#4-unit-economics--model-not-forecast)

For a month with N eligible active users and conversion p to actively paying, Free cost per active f, variable Pro cost per paying c and fixed spend K:

- R = N × p × r. V = N × ((1 − p) × f + p × c). Allocate f × (1 − p)/p of Free cost per payer if p > 0. Shared anonymous workload is attributed by controlled aggregate channel/source share, not counted twice across linked accounts. Independently evaluate Telegram and Web without cross-subsidy assumptions.
- Contribution = (R − V)/R. Operating margin = (R − V − K)/R. Both undefined for R = 0. Target contribution ≥60%, operating margin >0 at measured sustainable scale. Per-paying allowance after allocating Free = 0.4r − f(1 − p)/p. Negative allowance fails.
- p for ≥60% contribution is f / (0.4r − c + f) and operating break-even p is (f + K/N)/(r − c + f) when denominators are positive and rates are feasible. Alternatively monthly N must exceed K / (p × r − (1 − p) × f − p × c) for a positive operating margin. Nonpositive unit surplus has no finite positive operating point in this model. These are constraints on an evidenced model, not plans to push conversion.
- Gross billed cash, actual payout received, legal tax/charge due, accrued revenue and refund reserves use separate accounting views. LTV/CAC and payback require mature outcome cohorts, observed retention and paid or attributable organic cost. Keep an explicit withdrawal/chargeback/withholding stress window and unresolved unknown legacy pack obligations.

### Web term economics sensitivity

Illustrative net 80% of list, applied as aggregate deductions, with 60% target computed at full precision. Rates are not measured. RUB rows remain RUB, USD rows USD. Use within each price book and region. Business reference is deferred.

| Term | RUB gross | RUB net per month | RUB variable budget incl. Free | USD gross | USD net per month | USD variable budget incl. Free |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 month | 1099 | 879.20 | 351.68 | 14.99 | 11.9920 | 4.7968 |
| 3 months | 2999 | 799.73 | 319.89 | 39.99 | 10.6640 | 4.2656 |
| 6 months | 4999 | 666.53 | 266.61 | 64.99 | 8.6653 | 3.4661 |
| 12 months | 7999 | 533.27 | 213.31 | 99.99 | 6.6660 | 2.6664 |
| Future Business monthly | — | — | — | 29.99 | 23.9920 | 9.5968 |
| Future Business yearly | — | — | — | 199.99 | 13.3327 | 5.3331 |

Change the net multiplier and fixed per-charge fee independently. E.g. 12-month USD 99.99 at 10%/30% deductions gives 7.49925/5.83275 net per month and 2.9997/2.3331 maximum variable costs. A given Web tier is viable only when measured costs in its own currency, including taxes/fees and conversion economics at the applicable term, satisfy the allowance. Do not apply USD cost numbers to the RUB budget without an evidenced FX/cost mix and payout eligibility. Future native Mobile or Universal has no approved term/price, so compute r and allocation only after SKU, app-store fees and overlapping rights are known.

### Reproducible per-tool example

All rates below are **illustrative USD**, independent from the hosting quotes. Let CPU seconds = t, actual observed resident GiB-hours = m, egress decimal GB = e, retained decimal GB-days = o, transient scratch GB-days = s, storage requests = q. One attempt costs **0.02t/3600 + 0.01m + 0.01e + 0.02o/30 + 0.001s + 0.000005q**. Derive m by integrating RSS over wall time, not multiplying requested memory by CPU duration. Use observed/billable values for successful, failed, cancelled and repeated attempts. Illustrative starter profiles:

| Family | t s | m GiB-h | e GB | o GB-days | s GB-days | q req | USD/attempt |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| PDF page ops/merge/compress | 30 | .030 | .020 | .040 | .005 | 4 | .000718 |
| Office/OCR | 80 | .090 | .040 | .120 | .020 | 6 | .001874 |
| Image/resize/batch | 8 | .015 | .015 | .030 | .003 | 4 | .000387 |
| Audio conversion/inspect/trim/join | 70 | .080 | .070 | .140 | .020 | 4 | .002022 |
| Video/re-encode/animated output | 180 | .250 | .300 | .600 | .120 | 8 | .007060 |
| Archive listing/extraction/small create | 25 | .030 | .100 | .200 | .050 | 6 | .001652 |
| Large 12 GB opaque ZIP, 12.1 GB egress, 6 h retained | 200 | .140 | 12.100 | 6.025 | .271875 | 800 | .131800 |

Local job server byte/CPU cost is zero by model only if telemetry confirms no processing/upload. Availability UI/page serving, operational support and checks still cost money. Tool mixes for the ordered table are Free 25/10/35/15/3/12/0% and Pro 22/12/20/20/9/15/2%. Per attempt these average .0012160333 and .0043841264. Model 4 Free and 12 Pro cloud attempts before retries per active/month, 10% and 15% additional failed/retry attempts conservatively at the same weighted costs, and $.008/$.06 variable other support/service costs. Thus f=.01335055, c=.12050094. Track separate fixed overhead K here as an independent scenario input without double-counting these allocations. These examples mix approved and future tool hypotheses for sensitivity only. A viable launch cohort must use actually qualified operations only.

| USD Web scenario at 10,000 MAU and annual-term r=6.666 | p | Monthly K | R | V | Contribution | Operating |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Low conversion, base f and c | 2% | 77 | 1333.20 | 154.94 | 88.38% | 82.60% |
| Base f and c | 4% | 77 | 2666.40 | 176.37 | 93.39% | 90.50% |
| Larger workload, 2f and 3c | 6% | 150 | 3999.60 | 467.89 | 88.30% | 84.55% |
| Heavy demand, 3f and 4c | 1% | 150 | 666.60 | 444.71 | 33.29% | 10.78% |

Large cohorts stress the price/delivery model. The example 12 GB bundle costs at least USD .1318 using these inputs, before extra delivery or support. A second download costs another .121 at the assumed egress rate, plus requests. One paid case also absorbs Free usage. Do not use these results for pricing assertions or to imply published server capacity. Measure heavy-tail shares, request counts including each part, bytes written by failed attempts, object deletions/grace, delivery retries and actual time to expiry. Use per-tier limits and halt admissions when marginal cost/load exceeds agreed constraints.

### Standalone Telegram scenario

Owner fixture uses N=10,000 MAU, p=1.5% (150 Pro), f=USD .015, c=USD .25 and K=USD 25. There are 9,850 Free users. Gross reward R=388.05 with r=2.587, V=185.25, contribution **52.26%**, operating residual $177.80 or **45.82%**. It fails the ≥60% gate even before payout deductions. At an illustrative 20% deduction R=310.44, V unchanged, contribution **40.33%**, operating **32.27%**. At those inputs 60% requires p ≥1.88% before deductions, ≥2.54% with 20%, or lower cost. At 1.5% paying and no deductions, f must drop to ≤$.01195 when c stays .25. Operating break-even is ≈0.75%/0.96% at these same assumptions, so positive operating margin alone is insufficient.

A fully used Pro Telegram allowance at the illustrative direct rates adds .04 USD CPU (120 min × .02/h) and .05 egress (5 GB × .01), plus RAM, storage, queue, retries, support, Telegram delivery cost and Free allocation. The corresponding Free CPU plus egress piece is .00833 USD. These are resource-only examples, not cost caps. Qualify account-month allowances with observed uptake, expiry, double-delivery, provider deductions and consent. No ParallelVPN receipts, referrals or data can make this channel's modeled margin appear larger. [Owner Telegram fixture](https://github.com/Dimash313/FileShape/issues/266#issuecomment-7439403890)

## Measurement and decisions

Measure a declared workload by accepted/failed/cancelled/abandoned attempt, file size and pair, execution and client, compute/memory integrated usage, ingress/egress, storage lifetime and requests, queues, restoration and human support. Collect matched provider line items, account for unused reserved capacity, run p50/p95/p99 and stress volumes, review sample sizes and unit/currency assumptions. Reconcile with settlement and charge/refund evidence, including payout delay and outstanding legacy rights. Release signoff needs finance/OPS/owner approval of region/scale and green margins under justified expected and downside conditions, actual supplier terms and budget, and independent verification. None of those empirical gates were executed in cycle 005. [OPS/FIN gates](MIGRATION.md#release-readiness-matrix) · [Benchmark protocol](ARCHITECTURE.md#large-file-processing)
