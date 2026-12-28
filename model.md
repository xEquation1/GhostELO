# Accounting and guarantees

## Evidence

Each pool uses rated standard games ordered by (end_time UTC, game URL). The URL provides a deterministic tie break if the API gives identical seconds. The true order within a tie is unknown. Games appear in two archives and are scheduled once. The previous post in the same class supplies the prior, crossing months and ignoring other classes and variants. A recorded anchor starts after that game. An assumed start includes the first game. No rating is inferred from PGN or result.

An archive can contain refunds, provisional changes, corrections and silent omissions. A rating difference measures the interval between two posts. The model attributes that difference to the later game and flags absolute jumps of at least 100 for review. This threshold is a diagnostic choice. Smaller corrections can also occur. Member UUIDs take precedence over names. Without a UUID, a name fallback is flagged. Same-service account redirects are checked. Changed identifiers, closed profiles, missing months or incompatible copies can break a chain. Unknown priors are never filled with a win/loss estimate. A gap in the root feed stops the timeline. Lost holder coverage moves the last provable balance to unresolved. If an outgoing debit has no verifiable recipient prior, the entire debit is unresolved, including any possible burn. Incoming ancestry with unknown donor loss stays unexplored.

## Forward proof

For pre-rating R, post S, set d = max(R − S, 0) and g = max(S − R, 0). For each ordered pair i to j let t = min(dᵢ, gⱼ). Every origin tag xᵢ contributes

* xᵢ(1 − dᵢ/Rᵢ) retained,
* xᵢ t/Rᵢ credited to j,
* xᵢ(dᵢ − t)/Rᵢ burned.

The remaining gain gⱼ − t is minted with a fresh origin. Both directions are evaluated from the same pre-game wallets. Two losses burn independently, two gains mint independently, and draws use precisely the same rule. Summing all tags reconstructs the observed post-rating.

For the opening tag the three terms sum to xᵢ. Redirecting a credit below ε to unresolved for a previously untracked recipient replaces precisely one term by the same amount. Moving a whole unlocatable balance there does likewise. Neither unresolved nor burned ever contributes to a later wallet. Induction from the single initial balance proves

**sum of held + burned + unresolved = opening rating.**

For fixed underlying ratings each exact wallet update is a matrix with nonnegative coefficients. Suppose tracked holdings are coordinatewise below the full vector, with absent holders counted as zero. Applying the same matrix preserves the inequality. Dropping selected nonnegative credits or zeroing a lost balance preserves it again. Starting with equality proves the lower bound, including return paths and previously skipped players later admitted. A game involving only omitted tags cannot change the truncated vector. The difference at any one holder is bounded by total unresolved. The proof assumes the same underlying schedule, seed, corrections and prior ratings. It cannot bound distortions from undetected missing records or a wrong assumption. A partial run bounds the stated prefix only.

A min-heap merges active timelines and month boundaries. Only a tagged loss triggers an untracked opponent lookup. The API has no separate gain field, so a counterparty's preceding post must be checked at the proposed transfer, even to discover zero gain or a sub-threshold credit. This can download a whole monthly page. Future events enter the queue only after the first accepted credit. A failed budget check before a game commits leaves its input state intact. A completed run means coverage through the selected cutoff subject to archive availability. Replays charge distinct pages, while live limits count attempts including retries and redirects. Actual request counts depend on cache freshness. The service can return stale archives. HTTP 429 and transient server errors use exponential retry and respect Retry-After. Long waits stop the run.

## Backward partition

For a present-day share a in a post-wallet S, a loss leaves the entire a attributable to the earlier wallet. A gain g instead assigns ag/S to the incoming lot and a(1 − g/S) to the earlier wallet. The incoming lot is split into at/S from the donor and a(g − t)/S minted. Thus every split preserves the share. The direct view keeps each donor attribution. Earlier origins replace a donor attribution by its own history strictly before that transfer. The largest known surviving share leaves the priority queue first. Branch limits count donor expansions. Unvisited shares, unknown first priors and insufficient requests appear as unexplored. Both views sum separately to the last post. Time strictly decreases, even through rematches. The number of possible paths can grow rapidly.

## Worked synthetic world

Each player starts with 100. Ada loses 20, Bea gains 15. Ada holds 80, Bea holds 15 of Ada's tag and 5 burn. Bea loses 23 out of 115 to Cy, who gains 25. Three Ada points move to Cy and two fresh points are minted. Cy loses 25 out of 125 to Ada, transferring 0.6 of her own tag back. Finally Dee loses 3 while Ada gains 5, minting two more. Ada ends rated 110.

The exact opening tag is distributed as Ada 80.6, Bea 12, Cy 2.4 and burn 5. With ε = 4 the 3 sent to Cy become permanently unresolved. Ada then shows 80, Bea 12, burn 5 and unresolved 3. Direct ancestry gives Ada's 80 continuously held, Cy 25, Dee 3 and mint 2. Fully expanded ancestry recovers the returning 0.6 and 0.4 of earlier mint. Hypothesis checks generated schedules against a separate rational-arithmetic ledger and checks forward/backward duality.

## Dilution

For game k set fₖ = 1 − dₖ/Rₖ. Repeated multiplication gives continuous opening ownership Hₙ = H₀ ∏ fₖ. An original point that leaves and returns contributes to the holder ledger, but has left the continuous cohort. FIFO spends the opening lot first, so H becomes max(0,H − d). LIFO spends newer arrivals first, so H becomes min(H,S). The comparison concerns the home cohort, with all incoming lots treated as new arrivals.

Observed half-life is the first game with H ≤ H₀/2. For negative mean log retention m, a constant geometric decay fit gives log(0.5)/m games from opening. The forecast starts at the current H and resamples the observed factors independently with replacement, including unchanged factors. It plots pointwise 5th, 50th and 95th percentiles across 4,000 seeded paths. These are conditional simulation quantiles. They cannot forecast skill drift, changing opponent mix or rating-system adjustments. The ten-game replay never reached half. Its fitted value of about 117 games is an extrapolation.
