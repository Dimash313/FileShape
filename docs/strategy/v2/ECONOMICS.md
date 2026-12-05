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

Each row represents one channel, one price book and a cohort where every active payer has that term. Use exact order amounts and one service-month equivalent (30 days for Telegram) for comparisons. Real recognition must prorate to actual service days, net receipts, eligible taxes and recording rules. Gross billed cash, recognized service revenue, collected payouts, refund reserve and historic pack liabilities are separate measures.

- For price P and term T months, per-order deductions **D = P × (tax% + payment fee% + refund% + reversal/dispute% + FX%) + flat order fee**. All percentages in the synthetic rows are applied against gross P for reproducibility. The refund and reversal shares are mutually exclusive expected adjustments. Model one payment per term. The fixed fee is per order including fee irrecoverability on reversals in the given scenario. Real percent fee bases, settlement FX, refunds and irrecoverable fees need receipts. Do not deduct the same expense again from variable cost. Net monthly **r=(P−D)/T**, gross **g=P/T**. For Telegram the illustrative USD reward basis is P=199×0.013=2.587 from XTR. It does not give a consumer exchange rate or actual payout. [V1 accounting foundations](../../product/BUSINESS_FOUNDATION.md#4-unit-economics--model-not-forecast)
- At N=10,000 eligible MAU, p actively paying, f variable cost per Free active, c variable cost per paid active and K monthly fixed spend in the same currency, **F=f(1−p)/p** is Free allocation per payer, **A=K/(Np)** fixed per payer, **V=Np(c+F)**, **R=Npr**. Contribution **CM=1−(c+F)/r**, operating **OM=1−(c+F+A)/r**. CM ≥60% and OM >0 are independent gates. Budget for variable costs including Free = 0.4r. Unknown revenue or r≤0 means percentages N/A and disabled scope.
- Threshold **p60=f/(0.4r−c+f)** with positive denominator, feasible at ≤100%; otherwise 60% unreachable for these inputs (if f=0, use the original inequality directly). Operating break-even percentage **pBE=(f+K/N)/(r−c+f)** with positive denominator; strictly greater required for profit. At fixed p, **N_BE=K/(pr−(1−p)f−pc)** only if per-account surplus positive; strictly greater required. If denominator nonpositive, no finite positive operating scale. A result of 100% for pBE leaves no strictly profitable p. Rows use positive f and p in (0,1]. Report thresholds from unrounded arithmetic, with display rounding for readability. Any hypothetical single-term MAU is sensitivity, not forecast.
- No cross-book USD/RUB aggregation without actual evidenced FX/cost mix. Under actual multi-term workload compute receipts and incurred costs separately per cohort and combine only in a reconciled currency/scope. Isolate Free allocation by channel and one attributed entry source, preserving unknown exposure. No partner project credit or subsidy. Financing, provider signup and purchases are outside this planning task.

### Deductions and scenario inputs

Rates are **hypothetical**, separate from public rate cards. Columns are tax share / variable fee / refund / reversal or dispute / FX. Zero means deliberately zero in the scenario. Unknown real amounts remain blocked. The H FX line models a cost drag without using any currency conversion pair or rate. RUB scenario values and costs are independently specified in RUB. For Telegram, the provider-conditional USD-equivalent reward is before all modeled deductions, and the order fee is zero only as a scenario assumption.

| Channel | Scenario | Tax % | Fee % | Refund % | Dispute/reversal % | FX % | Flat per order | p |
| --- | --- | ---: | ---: | ---: | ---: | ---: | --- | ---: |
| Web USD/RUB | L | 0 | 2.5 | 1 | 0.5 | 0 | USD 0.25 / RUB 25 | 5% |
| Web USD/RUB | B | 10 | 3 | 2 | 1 | 0 | USD 0.35 / RUB 35 | 4% |
| Web USD/RUB | H | 18 | 4 | 4 | 2 | 2 | USD 0.50 / RUB 50 | 1% |
| Telegram | L | 0 | 0 | 0 | 0 | 0 | USD-equivalent 0 | 2.5% |
| Telegram | B | 10 | 4 | 2 | 1 | 3 | USD-equivalent 0 | 1.5% |
| Telegram | H | 15 | 8 | 6 | 2 | 4 | USD-equivalent 0 | 1% |

Run deduction-only sensitivity by varying the deduction row while holding p/f/c/K constant. E.g. Web USD 12-month net r at L/B/H deductions is 7.97837 / 6.97013 / 5.79108 while holding 12-month price fixed. For Telegram base workload the zero-deduction owner reference and B row isolate payout-deduction exposure. Conversely hold deductions fixed and swap volume, mix/retries and p independently. The matrix below pairs low/base/high deduction and workload stresses and is not an estimate of adoption.

### Cost ledger and workload inputs

Per-attempt quantities: t CPU-seconds; m integrated resident GiB-hours; i/e admitted ingress/actual egress decimal GB; o retained private object GB-days (input, parts and output lifecycle); s transient scratch GB-days; a/b billed storage write/read/list requests split per provider invoice. CPU unit price applies to t/3,600, retained object month price to o/30. **Cost = cpu×t/3,600 + ram×m + in×i + out×e + storage×o/30 + scratch×s + write×a + read×b.** Model failed work and repeated transfer even when a job grants no user charge. Local tool job execution and file transfer are 0 server cost when no-upload evidence proves it; serving UI and providing support remain attributed.

| Purely incremental scenario rate | USD | RUB | Observed billing reconciled separately |
| --- | ---: | ---: | --- |
| CPU / vCPU-h | .02 | 1.80 | Actual metered processing/overage, or allocate paid reserved use once |
| RAM / GiB-h | .01 | .95 | Integral of actual charged memory or allocation, not CPU duration × requested RAM |
| Ingress / GB | .002 | .18 | Quote provider path, multi-hop or private transfer charges and actual ingress; 0 only if contract includes it |
| Egress / GB | .01 | .80 | Actual result/download retries, proxy/CDN and Bot delivery observed separately |
| Retained objects / GB-month | .02 | 1.70 | Prorate parts/input/output and tombstone retention, reconcile actual rounded units and separate backup policy |
| Scratch / GB-day | .001 | .08 | Private workspace and previous attempts until verified cleanup |
| Write or multipart requests / request | .000005 | .0004 | Count parts, retries, finalize, cleanup if billed; map provider Class A equivalent |
| Read/list requests / request | .000001 | .00008 | Count storage reads/range/list under actual class mapping, regardless of HTTP request price |

| Family profile per cloud attempt | t | m | i | e | o | s | a | b |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| PDF ops | 30 | .030 | .02 | .02 | .04 | .005 | 2 | 2 |
| Office/OCR | 80 | .090 | .04 | .04 | .12 | .020 | 3 | 3 |
| Image | 8 | .015 | .015 | .015 | .03 | .003 | 2 | 2 |
| Audio | 70 | .080 | .07 | .07 | .14 | .020 | 2 | 2 |
| Video | 180 | .250 | .30 | .30 | .60 | .120 | 4 | 4 |
| Small ZIP | 25 | .030 | .10 | .10 | .20 | .050 | 3 | 3 |
| 12 GB generated ZIP | 200 | .140 | 12 | 12.10 | 6.025 | .271875 | 800 | 20 |

Table order matches mix weights Free 25/10/35/15/3/12/0%, paid 22/12/20/20/9/15/2%. These mixes deliberately include currently planned operations and do not carry forecast weight. The weighted per-attempt costs are USD .0012984133/.0049912864 and RUB .1139005667/.4193664667 (Free/paid). At the stated illustrative rates the generated 12 GB case has direct cost USD .15581965 or RUB 12.75776667 before other support/overlap. For each group let M be weighted attempt cost, j submitted cloud attempts per active excluding repeat work, e_r extra/retry fraction costed at M, U variable support + static UI per active, and h independent *incremental* old/new scratch overlap GB-days beyond the ordinary attempt rows. **f or c = j × M × (1+e_r) + U + h × scratch_rate**. If overlapping input/retention exists outside this illustrative scratch-only h, measure it separately. Model repeated work at full typical cost and overlap with concurrent reservations; reconcile actual billed work in qualification. Costs for anonymous activity follow equivalent Free subject-months with observed attribution coverage.

| Web workload | Free / paid j | Free / paid e_r | Free / paid h | Free / paid U in USD | Free / paid U in RUB | K in USD | K in RUB |
| --- | --- | --- | --- | --- | --- | ---: | ---: |
| L | 2 / 6 | .05 / .08 | .002 / .04 | .004 / .030 | .35 / 2.50 | 77 | 7000 |
| B | 4 / 12 | .10 / .15 | .008 / .10 | .008 / .060 | .70 / 5.20 | 150 | 14500 |
| H | 12 / 48 | .30 / .45 | .040 / .75 | .024 / .240 | 2.10 / 21.00 | 300 | 30000 |

K is fixed idle/availability reserve, control/backup/ops, and base support of USD 20+30+27, 40+55+55, 100+105+95 respectively, or RUB 1800+2700+2500, 3800+5200+5500, 9500+10500+10000. U includes only incremental support and UI; labor time logged against base support is excluded. Model costs are incremental usage/attribution plus separate idle allocation. The public USD 77 host example is a rate-card calculator, not the K derivation. In an actual reserved worker budget allocate **total paid worker cost = busy attributed + idle allocated**, recording provider bundles and crediting included usage. Never add the quoted entire worker/volume invoice on top of fully attributed capacity. Before selection, quote incremental overage and separately measure utilization, rate limits, storage operations, fee/refund FX and observed staffed on-call cost.

For Telegram, keep the original f=.015 and c=.25 at B as illustrative same-currency proxy values. Reproduce them from per active-month contributions (Free/Pro) in order: CPU .002/.040, RAM .001/.025, ingress .0005/.006, delivery .003/.025, storage .0005/.008, scratch .0005/.010, requests .0005/.006, retries/overlap .001/.030 and UI/variable support .006/.100. These are additive illustrative allocations, no shared Web subsidy. L uses ⅔ of each Free component and 0.8× of each paid component; H uses 7/3 and 2.2× respectively. K USD-equiv 25/25/75, assumed 5+10+10 / 5+10+10 / 20+30+25 for idle/monthly control/base support. Operator overhead and provider settlement terms remain unknown. Full monthly resource-allowance CPU and egress pieces alone at illustrative USD rates are .00833 Free and .09 Pro; the workload table uses separate assumed utilization and pays for other components. [Owner Telegram fixture](https://github.com/Dimash313/FileShape/issues/266#issuecomment-7439403890)

## Term and channel matrix

All amounts are in the row's currency, except percentages and N_BE (active accounts at fixed p). P/D is **term total gross and deductions per order**, g/r are monthly equivalent. f is cost per Free active. F/c/A are the Free allocation, paid variable and fixed expense **per payer per month**. “Both” requires CM ≥60% and OM >0 in the modeled row. A row with a “no” is excluded from a viable proposal under these assumptions; actual scope is always release-gated.

| Book/term | Case | P | D | g | r | f | F | c | A | CM | OM | p60 | pBE | N_BE | Both |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| USD 1m | L | 14.9900 | 0.8496 | 14.9900 | 14.1404 | 0.0067 | 0.1278 | 0.0624 | 0.1540 | 98.65% | 97.57% | 0.120% | 0.102% | 110.39 | yes |
| USD 1m | B | 14.9900 | 2.7484 | 14.9900 | 12.2416 | 0.0137 | 0.3293 | 0.1290 | 0.3750 | 96.26% | 93.19% | 0.287% | 0.237% | 318.25 | yes |
| USD 1m | H | 14.9900 | 4.9970 | 14.9900 | 9.9930 | 0.0443 | 4.3852 | 0.5881 | 3.0000 | 50.23% | 20.21% | 1.283% | 0.786% | 5976.54 | no |
| USD 3m | L | 39.9900 | 1.8496 | 13.3300 | 12.7135 | 0.0067 | 0.1278 | 0.0624 | 0.1540 | 98.50% | 97.29% | 0.134% | 0.114% | 122.97 | yes |
| USD 3m | B | 39.9900 | 6.7484 | 13.3300 | 11.0805 | 0.0137 | 0.3293 | 0.1290 | 0.3750 | 95.86% | 92.48% | 0.318% | 0.262% | 353.03 | yes |
| USD 3m | H | 39.9900 | 12.4970 | 13.3300 | 9.1643 | 0.0443 | 4.3852 | 0.5881 | 3.0000 | 45.73% | 13.00% | 1.419% | 0.862% | 7158.26 | no |
| USD 6m | L | 64.9900 | 2.8496 | 10.8317 | 10.3567 | 0.0067 | 0.1278 | 0.0624 | 0.1540 | 98.16% | 96.68% | 0.165% | 0.140% | 151.48 | yes |
| USD 6m | B | 64.9900 | 10.7484 | 10.8317 | 9.0403 | 0.0137 | 0.3293 | 0.1290 | 0.3750 | 94.93% | 90.78% | 0.392% | 0.322% | 436.96 | yes |
| USD 6m | H | 64.9900 | 19.9970 | 10.8317 | 7.4988 | 0.0443 | 4.3852 | 0.5881 | 3.0000 | 33.68% | -6.33% | 1.804% | 1.068% | 11879.02 | no |
| USD 12m | L | 99.9900 | 4.2496 | 8.3325 | 7.9784 | 0.0067 | 0.1278 | 0.0624 | 0.1540 | 97.62% | 95.69% | 0.215% | 0.182% | 197.74 | yes |
| USD 12m | B | 99.9900 | 16.3484 | 8.3325 | 6.9701 | 0.0137 | 0.3293 | 0.1290 | 0.3750 | 93.43% | 88.04% | 0.513% | 0.419% | 575.87 | yes |
| USD 12m | H | 99.9900 | 30.4970 | 8.3325 | 5.7911 | 0.0443 | 4.3852 | 0.5881 | 3.0000 | 14.12% | -37.68% | 2.499% | 1.416% | 36687.81 | no |
| RUB 1m | L | 1099.0000 | 68.9600 | 1099.0000 | 1030.0400 | 0.5894 | 11.1977 | 5.2207 | 14.0000 | 98.41% | 97.05% | 0.145% | 0.126% | 138.12 | yes |
| RUB 1m | B | 1099.0000 | 210.8400 | 1099.0000 | 888.1600 | 1.2018 | 28.8433 | 10.9953 | 36.2500 | 95.51% | 91.43% | 0.348% | 0.302% | 427.31 | yes |
| RUB 1m | H | 1099.0000 | 379.7000 | 1099.0000 | 719.3000 | 3.8800 | 384.1248 | 50.2479 | 300.0000 | 39.61% | -2.10% | 1.608% | 1.022% | 10529.00 | no |
| RUB 3m | L | 2999.0000 | 144.9600 | 999.6667 | 951.3467 | 0.5894 | 11.1977 | 5.2207 | 14.0000 | 98.27% | 96.80% | 0.157% | 0.136% | 149.74 | yes |
| RUB 3m | B | 2999.0000 | 514.8400 | 999.6667 | 828.0533 | 1.2018 | 28.8433 | 10.9953 | 36.2500 | 95.19% | 90.81% | 0.374% | 0.324% | 459.90 | yes |
| RUB 3m | H | 2999.0000 | 949.7000 | 999.6667 | 683.1000 | 3.8800 | 384.1248 | 50.2479 | 300.0000 | 36.41% | -7.51% | 1.710% | 1.081% | 12061.40 | no |
| RUB 6m | L | 4999.0000 | 224.9600 | 833.1667 | 795.6733 | 0.5894 | 11.1977 | 5.2207 | 14.0000 | 97.94% | 96.18% | 0.188% | 0.163% | 179.66 | yes |
| RUB 6m | B | 4999.0000 | 834.8400 | 833.1667 | 694.0267 | 1.2018 | 28.8433 | 10.9953 | 36.2500 | 94.26% | 89.04% | 0.449% | 0.388% | 554.12 | yes |
| RUB 6m | H | 4999.0000 | 1549.7000 | 833.1667 | 574.8833 | 3.8800 | 384.1248 | 50.2479 | 300.0000 | 24.44% | -27.74% | 2.113% | 1.302% | 21350.70 | no |
| RUB 12m | L | 7999.0000 | 344.9600 | 666.5833 | 637.8367 | 0.5894 | 11.1977 | 5.2207 | 14.0000 | 97.43% | 95.23% | 0.235% | 0.204% | 225.29 | yes |
| RUB 12m | B | 7999.0000 | 1314.8400 | 666.5833 | 557.0133 | 1.2018 | 28.8433 | 10.9953 | 36.2500 | 92.85% | 86.34% | 0.564% | 0.485% | 700.92 | yes |
| RUB 12m | H | 7999.0000 | 2449.7000 | 666.5833 | 462.4417 | 3.8800 | 384.1248 | 50.2479 | 300.0000 | 6.07% | -58.80% | 2.799% | 1.654% | 106879.76 | no |
| XTR→USD eq. 30d | L | 2.5870 | 0.0000 | 2.5870 | 2.5870 | 0.0100 | 0.3900 | 0.2000 | 0.1000 | 77.19% | 73.33% | 1.184% | 0.521% | 500.75 | yes |
| XTR→USD eq. 30d | B | 2.5870 | 0.5174 | 2.5870 | 2.0696 | 0.0150 | 0.9850 | 0.2500 | 0.1667 | 40.33% | 32.27% | 2.530% | 0.954% | 1996.96 | no |
| XTR→USD eq. 30d | H | 2.5870 | 0.9054 | 2.5870 | 1.6816 | 0.0350 | 3.4650 | 0.5500 | 0.7500 | -138.77% | -183.37% | 22.205% | 3.643% | — | no |

Every “—” threshold has no feasible value under the documented domain in that row. CM/OM are measured only as mathematical outputs in this table. E.g. Telegram B preserves the original 150 payers, 9,850 Free and K=25. With zero deductions R=388.05, V=185.25, CM=52.26% and OM=45.82%. With the modeled B deductions R=310.44, CM=40.33% and OM=32.27%. Both fail ≥60%. The original reference needs p ≥1.87547% or f ≤.01195127 at the stated other inputs; the B row needs p ≥2.53019%. L's illustrative pass depends on lower workload and higher conversion that are unverified. No project transfer may make the Telegram result appear to pass.

### Evidence blocked by book, operator or scope

| Actual channel and terms | Current evidence status | Owner and acceptance before activation |
| --- | --- | --- |
| Web RUB 1/3/6/12 months | **BLOCKED** real provider, region-specific eligibility, settlement currency and tax/FX, actual cost book and refunds unknown | PAY/FIN/owner confirm approved operator, provider contract, lawful region, settlement evidence by term and whether expenses actually occur in RUB; reconcile separately evidenced FX and liabilities |
| Web USD 1/3/6/12 months | **BLOCKED** same items in USD; public example provider fees in EUR have no applicability assumed | PAY/FIN/owner verify local terms, currencies, posted and settled outcomes, tax and support workload. Document timing and compare actual per-order costs to the model |
| Telegram 199 XTR/30d | **BLOCKED** actual eligible reward, operator/jurisdiction, deduction, timing, reversal/refund and actual resource usage | PAY/FIN/legal authorize suitability and independently reconcile eligible reward/FX/fee line items and both margin conditions; respect payment and age/region terms. Keep checkout disabled |
| Business USD 29.99/mo or 199.99/year | **Deferred reference**, adoption/cost/provider and team obligations N/A while unapproved | Owner approves scope, separate book and sustainable workloads for 24 GB before modelling launch |
| Native Mobile and Universal | **Deferred**, literal tariffs, store fees and overlap terms N/A | Storefront, operator, consent, platform entitlement and eligible receipts terms required before a candidate |
| Comparative pricing | **PARTIAL**, official observations with dynamic localized prices and conflicting credit/time terms | Dated same-region plan/checkout disclosures and matched workload, no claims using unavailable price fields. [Competitor evidence](COMPETITORS.md) |

## Measurement and decisions

Collect observed byte and resource use by admitted, failed, stopped, abandoned and replayed attempt. Verify network hops including Telegram delivery, billable storage lifecycle and request classes, restore/backup, reserved capacity, staffed support and scope-specific ratios. Track versions, charges, tax, refund and original-grant liabilities. Validate model on observed workload mix, accompanied by reconciled invoices and approved stress-envelope evidence before an owner decision. Record measured and quoted amounts and their region, units and sample period separately from illustrative figures. Production measurements, private provider eligibility and payments were not executed. [OPS/FIN gates](MIGRATION.md#release-readiness-matrix) · [Class benchmark design](ACCEPTANCE.md#performance-and-sampling)
