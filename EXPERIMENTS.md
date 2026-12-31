# Experiment definitions and result tables

## Capacity and sharing

All statistics describe deterministic replays or stated synthetic designs. The paired resource experiments follow the initial image replay. They are exploratory. No estimated frequency of harm in a population or distribution of future arrivals is assumed. All scenarios start from empty queues with separate budgets. Use `tools/summarize.py` to read the main comparisons.

### Join keys and clocks

Use `group, panel, h, d, p` to join result files. The duration h is in whole days and d is the deadline from the arrival date. There are p = d − h + 1 legal daily starts. Each `queue` is a release and profile or an earlier advisory series. For each queue remove only right-censored requests. Retain changes on every day through the final observed boundary. An active slot exists on each interval from one observation to the next. Closing queues process their final changes and completions before retirement but lend no slot after the last boundary.

| Group | Event stream | Queue count |
| --- | --- | ---: |
| `ubuntu` | Ubuntu APT, security pocket | 6 |
| `expanded` | Same cloud inventories, APT including the updates pocket | 6 |
| `debian` | Debian APT, security archive and daily stable index | 2 |
| `advisories` | Earlier notice dates, one queue per release | 9 |
| `usn` | Ubuntu subset of the advisory queues | 5 |
| `dsa` | Debian subset of the advisory queues | 4 |

The capacity group `expanded` is the original APT scope `both`. The separate historical engine called `expanded` in the legacy tables permits new dependencies and is outside this group. The nine earlier series cover 8,229 release-days. Each notice date changes the queue and creates one request. No notice date in that experiment is treated as an image upgrade.

* `original` uses h = 3, d = 7 and seven-day follow-up. Only `ubuntu` in that panel is the primary comparison.
* `matched` uses the same 28-day exclusion for 101 timing pairs. Durations are 1 to 7, 10 and 14. Deadlines run from h through 14, plus 21 and 28. Changing follow-up can change the request count even at the same h and d.
* Pooling uses all 73 matched pairs with p ≥ h, plus the original timing. One serial slot always suffices for timely service there. The 28 other settings remain in `capacity.csv`. Keep the six groups separate. The two earlier subgroups reuse the combined data.

### Controlled dispatch and reference schedules

`src/capacity.py` dispatches the same queue under caps of 1, 2, M = ceil(h/p) and K = 1 + ceil((h−1)/p), removing duplicates. M suffices with future information and K suffices for online exactness. `pin` never restarts. `strict` restarts on every change. `once` permits just one legal restart in a batch. `early` permits restarts strictly before the last legal day. `full` includes that last day. A pending request waits while all slots are reserved. The independent heap implementation checks full trajectories. At one slot the full rule equals Guarded and at K it equals unrestricted StageBound. The backward solver selects the first quiet start for each unforced request and repeatedly takes the rightmost left endpoint of the remaining forced windows.

`capacity.csv` has one row per queue, policy and distinct cap. `minimum` counts unrestricted approvals, `cap_optimum` and `serial_optimum` give the same-cap and one-slot optima. A value of −1 signals infeasibility. Below M the one-slot solver uses its last cut as state. At two slots the last two cuts suffice. Each next cut covers the oldest uncovered arrival. A cut must finish before its slot is reused. The independent enumerator checks these minima including infeasible cases. `feasible_slots` and `exact_slots` are worst-case thresholds M and K. The latter is an online worst-case guarantee.

### Loans and budgets

`src/pool.py` advances all currently present queues one tick at a time. A virtual Guarded queue records the releases that fixed allocation would deliver. A new request blocked by a running reservation is eligible for one borrowed slot. Changes are processed before scheduled releases. Every real promotion needs a completed test. A loan is canceled at a change in its queue, on recall or on loss of budget. A surviving loan continues without interruption on transfer at the virtual start. The planner can reassign physical slot labels. Its time and first-coverage guarantees require instant cancellation, fixed durations and slot interchangeability.

| Policy key | Decision |
| --- | --- |
| `fixed` | Guarded with a dedicated slot in each active queue |
| `shield` | Protected borrowing, oldest blocked request first, then retain an existing loan, then ascending queue ID |
| `eager` | Same initial priority and transfer rule, then reset the scheduler clock to the transferred start |
| `reverse`, `youngest` | Reverse ID tie order, or place younger waiting groups first |
| `one`, `four`, `sixteen` | Maximum cumulative gross loan ticks of 1, 4 or 16 per replay |
| `net0`, `net1`, `net2`, `net4`, `net8`, `net16`, `net32` | Cap additional work at every prefix by the suffix amount, crediting early completions and allowing use of physically free slots |
| `net` | Use released time immediately with no prefix budget limit |
| `late` | Only lend for the single tick before the blocked queue's own virtual start |
| `critical` | Only lend if a change on completion of the prospective serial trial could prevent a restart for the oldest blocked request |
| `both` | Apply both the late and critical filters |

Net spend and filter controls were added after the first comparison. A budget is shared over the whole replay of a given fleet and setting. A new tick gives priority to required work. With v virtual tests, a actual mandatory tests, cumulative excess w before this tick and prefix limit b, at most b − w + v − a loans may run, subject to physical capacity. `net0` returns the fixed schedule. In the ordinary protected variant each virtual test keeps its allocation even if it has completed physically. No loan is held across a change without restarting. At transfer the content is unchanged.

### Release promises

For each arrival the first cut supplied by Guarded is the last permitted cut in a second problem. No request first served current under Guarded may be served stale. At full capacity the lower bounds are the disjoint forced-window count and the number of individually forced requests after shortening these windows. The solver checks that unrestricted protected borrowing attains both.

`src/promises.py` also imposes the dated fleet limits. Each Guarded batch shares a last start. Keeping only the release that serves its final arrival preserves all its dates and suffices for that batch. No cut can serve two such batches because the next batch arrives strictly after the previous cut. Enumerate possible cuts from the final arrival through the Guarded cut, requiring a quiet cut if Guarded was current. Select one per batch and respect the active-slot count in every occupied interval. Remove dominated choices and nonbinding days, separate independent components and branch exactly on remaining starts. The recorded cut choices allow a feasibility check. `tools/check_promises.py` performs an independent check with all per-request windows and first-coverage constraints, without imposing the batch reduction.

### Timing after a burst

Choose p = h for each h from 2 through 8. Queue A receives one request per tick from 0 through h. Queue B receives a request only at 0. Both offer one slot through the last completion. Only A can change after h. Each bit j in `mask`, starting with bit zero on the right, signals a background change at h + 1 + j. The mask covers every subset through 3h − 1. Each row uses identical inputs across three rules. The 43,688 histories are a finite design with no probabilities attached.

A's first batch ends with a test begun at h − 1, which requires approval when the request at h arrives. B frees its slot at h. A's own slot returns at u = 2h − 1. Define `uninterrupted` by no changes at h + 1 through u, including the boundary. There are 2^h uninterrupted histories for each h. Here the final test starts at h for immediate borrowing, u − 1 for Late and u for Guarded. One approval is inevitable and a second is needed exactly when a change occurs by that final test's completion. All three policies use h + 2 starts, 4h − 1 slot-days and two slots at peak. Their daily utilization can differ. This is a control of aggregate work.

On interrupted histories the final start advances to the last change through u if it is later than the intended start. The interval between those starts is additional work. The two queues receive no new requests after h. This restriction and the availability of the second queue's slot are essential to this comparison. The separate fleet studies allow contention and subsequent requests.

### Output guide for the additional experiments

| Result file | Unit and interpretation |
| --- | --- |
| `advisories.csv` | Release windows, raw notice pairs, distinct event days and both follow-up counts |
| `capacity.csv` | Fixed cap, restart rule, outcomes and offline minima for each queue |
| `promises.csv` | One row per eligible timing and group. `unrestricted` uses the original deadline. `full_min` and `full_charged_min` keep Guarded dates. `fleet_min` also imposes daily capacity. `protected` and `guarded` are observed approvals. `nodes` and `largest` describe the exact search. |
| `promise_cuts.csv` | One chosen cut for each fixed batch at the base fleet cap. `fixed` and `chosen` are start dates. Combined advisory and three image panels are recorded. |
| `fleet.csv` | Aggregate outcomes for all 19 policies and variants at the base fleet cap |
| `fleet_by_queue.csv` | Outcomes for selected full, fixed and budgeted policies within each queue |
| `reserve.csv` | Both sharing rules at every reserve from zero to peak queue count. N active queues offer N + min(N, extra) slots. `promised_min` is the exact protected optimum at that capacity. `exact_reserve` hosts the unrestricted trajectory unchanged. `exact_over_days` and `exact_over_work` measure the days and sum of its excess above the original daily slots. `same_trace` checks cuts and attempts. |
| `loans.csv` | Every loan for selected policies, with start, stop, tick count and transfer, recall or change as the end reason |
| `effects.csv` | Requests whose date or first-coverage label changed relative to fixed allocation. A negative `days_saved` is a delay. |
| `occupancy.csv` | Protected days with blocked work, a loan or unequal virtual and physical occupancy. The cap is the active queue count. |
| `sharing.csv` | Sum of blocked queues over ticks and count of dates when demand exceeded virtually free slots |
| `perturbations.csv` | Each originally quiet, noninitial Ubuntu template-day changed in isolation to a background event. Requests are unchanged. |
| `finite_pool.csv` | All ternary pairs over six ticks at (h,p) = (2,2), all binary request pairs over eight ticks at (3,3), and ten-tick ternary words with an idle lender at (3,5). Each word gets a quiet tail through its last possible deadline. |
| `random_pool.csv` | Twelve seeds 23218–23229 with 1,000 fleets each. Each has one to six queues, h from 1 to 10, p from h to h+11, varying entry and exit, background changes, request fractions and prefix budgets. The generator and state comparisons are in `src/stress.py`. |
| `random_cap.csv` | Fifteen seeds 18700–18714 with 1,000 histories each, including unequal deadlines and comparisons against the heap dispatcher |
| `lookahead.csv` | Forty-eight pairs agreeing through a day later than the first decision plus the forecast. Force or forbid cut zero. Compare the optimal counts under each restriction. |
| `burst_timing.csv` | Test duration, background mask, interruption status, last start in queue A, approvals, first coverage under exceptions, trial count, work and fleet peak under fixed, late and immediate protected lending |
| `contested.csv` | Three queues with one available loan and opposite futures. Compare priority orders, hindsight and one additional slot. |

`triggers` counts admitted requests. `missed` includes late and unserved requests. `censored` counts those unserved by the boundary. `charged` counts requests first served by a changed cut. `delay` sums delays among served requests. `peak` is the largest within-queue occupancy and `fleet_peak` the largest concurrent fleet occupancy. `slot_budget` sums the available slots over dates. `bill` sums all pre-transfer loan ticks. `work_delta` and `attempt_delta` subtract fixed totals. `max_delta` is the largest cumulative excess in work over any prefix including the empty prefix. `avoided` subtracts actual approvals from fixed approvals. `spared` and `new_charged` count individual label changes, and `faster` and `slower` count changes in release date.

In finite and random tables, `gain` counts cases with fewer approvals. `harm` counts any later release or any newly charged request. `saved_no_extra_work` counts cases with fewer approvals and no additional total work. `no_benefit_extra_work` counts extra work with no earlier request, spared request or reduction in approvals. Outcomes across settings and effects within a fleet are paired. These tables do not estimate deployment frequencies.

## Original replay

## What changes

A profile is a fixed installed inventory. An observation proposes an upgrade from that inventory. A plan's identity is the ordered mapping from changed binary names to selected versions and the corresponding archive file digests. Installed names outside that mapping retain their fixed version. The comparison between consecutive plans uses Debian version ordering for advancement and exact identity for a change. A fall in a proposed version can occur when the archive or resolver changes, even though each individual plan respects the installed baseline.

| Series | Start | End | Cloud profiles |
| --- | --- | --- | --- |
| `focal` | 2023-04-01 | 2025-03-31 | Ubuntu 20.04 server and minimal |
| `jammy` | 2023-04-01 | 2026-11-30 | Ubuntu 22.04 server and minimal |
| `noble` | 2024-06-01 | 2026-11-30 | Ubuntu 24.04 server and minimal |
| `bookworm` | 2023-07-01 | 2026-05-31 | Debian 12 genericcloud |
| `trixie` | 2025-09-01 | 2026-11-30 | Debian 13 genericcloud |

The primary engine is `apt` with scope `security`. The base release is always included. `both` adds the Ubuntu updates pocket. `candidate` projects the maximum available or installed version of each name independently. The `desktop` rows use the projection on a live-media manifest. `expanded` uses APT with `--with-new-pkgs` for the `add` and `addboth` variants. Each trace has its own test capacity in the original experiments.

A request is one template and day with one or more preinstalled names advancing to a version available in the security pocket. This includes a version common to two pockets. A background change may invalidate a test without creating a request. The first day establishes the reference. In a daily run of N days indexed from 0, events through N−1−D are scored for deadline D. All changed plans through N−1 remain visible. The drift analysis instead covers every selected start with h ticks of follow-up. The duration grid holds the last eligible request date constant at N−1−28.

## How the policies run

A request on date a can be covered by a test started between a and a+D−h, inclusive. The first promoted cut in or after this window determines latency, including late completions. A test started on s occupies [s,s+h). A change on s+h arrives before the release decision. Any change in (s,s+h] incurs an exception if that test is promoted. When there are no quiet eligible starts, a request is forced. A forced request differs from a request with no eligible start on the calendar.

| Name | Decision |
| --- | --- |
| `StageBound` | Start on the first eligible date. On a change, restart at the next eligible date if all pending deadlines permit. Otherwise reserve the prior test for promotion, record the limiting request and admit any new request separately. |
| `restart` | Discard and restart on every change. A late request stays in the queue. |
| `guarded` | Apply the restart test with a single slot. Wait for any reserved test to finish before starting another. |
| `immediate` | Freeze as soon as a slot is free and there is a request. Always finish. |
| `batch` | Wait until the last start of the oldest pending request. Always finish. |
| `P5.k`, `P7.k` | Freeze nonempty batches on start dates congruent to k modulo five or seven days relative to 1970-01-05. The seven-day period can miss deadlines. |
| `W0` through `W6` | Prefer release on Monday through Sunday, respectively, moving a release to the oldest deadline when the desired day is too late. |
| `Oracle`, `Oracle1` | Minimize exceptions, promotions and total delay in lexicographic order. The suffix 1 imposes one slot. |
| `Protect`, `Protect1` | Insert the number of requests first served by an exception immediately after exception count in that ordering. |

The offline graph chooses the next cut after the previous one. It accounts for exactly those unserved dates through the new cut. Only the offline policies, the retrospective checks and the summaries have access to later changes. The scheduling code in `src/schedule.py` is independent of version comparison and package data.

## Original CSV tables

Use the combination of `series`, `profile`, `engine` and `scope` when joining trace-level files. Dates use ISO format. Boolean indicators are integers. Pipe-separated values list names or identifiers. Unless otherwise stated the main interval is h = 3 days and D = 7 days.

| CSV stem | Contents |
| --- | --- |
| `totals` | Pooled counts by distribution, scope, engine, template group and policy. Repeated panel fields give the same denominators across policies. Date counts collapse coincident days. `max_peak` is the largest individual peak. |
| `archive` | Day counts, distinct raw files and projected archive states by pocket. A base pocket may be shared between views. |
| `inventory` | Installed and changing names, transitions, trigger counts, notice links and differences from the per-name maximum. `plan_days` sums proposed upgrades over image-days. |
| `states` | Daily SHA-256 of the sorted upgrade records, plus change and request indicators. |
| `transitions` | Old and new version, source record, security-pocket advancement and notice IDs per changed binary. `prior_available` also counts the installed fallback. |
| `drift` | All possible starts and advancement starts at 1, 3, 7 and 14 days. `different` counts endpoint changes, `changed` any path change, `returned` a changed path ending where it started. `same_binary` includes mixed cases. `other_only` excludes them. |
| `dependencies` | For each APT advancement start with three days of follow-up, overlap with contributing names, source siblings, direct and transitive dependencies and dependents in the initial selected plan. Installed alternatives and providers are included, ignoring version constraints. The graph is structural. |
| `policies` | Deadline failures, promotions, tests, time in slots, peak concurrency and first-coverage delays per policy. `delay` is a sum over observed completions. Divide by `triggers−censored` for their mean. `requests_exposed` counts first coverage by an exception. |
| `requests` | Each fully observed admission and its deadlines, notice flags, forced status, witness status, selected cut, number and dates of quiet starts and delays under every policy. `weekday` uses Monday = 0. Filter `in_sweep=1` for the common 28-day cutoff. The fields `forced_3_6`, `forced_4_7` and `forced_4_8` vary the test duration and deadline respectively. A value of −1 marks incomplete eight-day follow-up. Compare `forced=0` with `forced_4_7=1` to find the newly forced group, then count its sole quiet dates by weekday. |
| `releases` | Batch composition per promoted cut, changed and requested names, intervening dates, releases below a requested floor and prior choices disappearing from the lists. `days_behind` counts observation ticks from the first change through promotion inclusively. |
| `standby` | Advance notice with backups. `alerts` counts distinct notices, `lower` the disjoint windows, `unused` the notices without an exception, and `extras` the extra tests. `starts_lower` and `work_lower` give lower bounds for universal policies attaining both the minimum number of alerts and the minimum number of exceptions. `work_gap` is the distance above that bound. `hold_` fields measure the alternative allowing a completed result to wait. `held` counts delayed releases, `held_ticks` the total wait and `max_hold` its maximum. `held_requests` and `held_request_ticks` count the affected requests and their cumulative wait. `changed_while_held` counts holds with at least one further plan change after completion and through release. |
| `backup_work` | One row per backup, with slack, first intervening change if any, actual backup interval, promotion flag and incremental work bound. `extra_lower` counts only work beyond the original lower bound, so it may differ from `backup_work`. |
| `decision_tree` | Independent solutions for all nine-tick lead cases. `necessary_starts` and `additional_lower` sum the extra starts and the extra work bound over histories. `work_bound_tight` counts histories where the lower bound is the actual minimum. `backup_work_optimal` counts histories where the backup rule attains that minimum. |
| `alert_windows` | Per-lead certificates. Each row gives the witness interval from `arrival` to `last_start`, original trial and completion, the trial for which the alert is raised, its time, latest possible notice, whether the promotion requires approval, and the actual promotion date. |
| `reviews` | Advance notice for each trial that could require an exception under StageBound. For a given `lead` in days, `alerts` is the number of distinct trials needing a reviewer on standby. `known` counts reservations already certain at the cutoff. `late_if_wait` counts reservations learned too late to give that notice. Other alerts resolve as current releases or cancellations. |
| `conflicts` | Witness windows with the observed blocking event for every legal start. The first and last possible start belong to the same window. |
| `work` | Tentative and reserved tests, their occupied ticks and whether the test led to promotion. A canceled test may have occupied its entire nominal duration. |
| `effort` | Mandatory tentative work (`prefix`), additional completion lower bound, achieved time, difference from the bound, occupied and overlapping days. The bound applies to causal controllers guaranteeing the minimum exception count on every continuation. |
| `guard` | Request-level feasibility of a floor on requested versions plus stability of just those names. `without_guard` counts requests with no qualifying individual start. `without_quiet` also requires whole-plan stability. Fields starting with `joint_` and `serial_` give the offline optimum requiring a floor and name stability at first coverage for every assigned request. Values of −1 mark infeasibility. The cut list is in chronological order. |
| `sweep` | Matched 28-day tail exclusion. For each duration in 1–7, 10 and 14, deadlines run from the duration through 14, plus 21 and 28. `serial_misses` and `serial_exceptions` describe Guarded, while `serial_optimum` of −1 indicates no timely offline schedule in one slot. For a pooled comparison group by duration and deadline after selecting the six Ubuntu security APT histories. Any −1 makes the group infeasible with one slot per template. Sum the other columns. Count a tie only when Guarded has zero misses and matches the approval minimum. |
| `calendar` | Daily, weekday and seven weekly promotion calendars. `infeasible` counts empty windows. Other outcomes concern only eligible requests. `weekly0` indicates a Monday release. |
| `sensitivity` | Notice-based subsets, early slices of a template history, heterogeneous deadlines and release-before-change ordering. The mixed case shortens the deadline to five days on retrospectively CVE-linked requests. |
| `matched` | Union of request dates for paired traces. `shared` counts exact advancing name and version matches. A forced flag of −1 marks the side with no request. |
| `timestamps` | Signed Date offsets from the nominal lookup in seconds. `late_changed` requires a positive offset and a change of file from the previous observation. |
| `openings` | Same twice-daily observations and admissions, with starts at midnight, noon or either. `additional_forced` counts requests newly forced relative to both openings. `offline_exceptions` comes from the independent graph optimization. Work and delay use half-day ticks. |
| `timing` | Daily, earlier signed-date, noon, twice-daily, combined adjusted, old and refreshed Ubuntu templates. Half-day traces use six ticks for tests and fourteen for deadlines. `baseline_differences` of −1 means an equal-length day-by-day comparison was omitted. |
| `weekly` | Weekly release comparisons under earlier, noon and combined aligned clocks at D = 9, with one eligible weekly date per request window. |
| `additional` | Upgrade plans permitting new dependencies. `installed` retains the base admission rule. `all` also admits new security dependencies. |
| `additional_transitions` | Changed names in expanded plans, including entries and exits. Empty version strings denote absence. |
| `simulations` | Distinct solver inputs and the number of profile-specific simulations for each configuration. Timing and aligned entries count only additional archive states. `states` and `simulations` refer to projected inputs. `full_states` counts distinct combinations of uncompressed full indexes. `full_simulations` counts those combinations by profile and `full_matches` counts agreements of complete selected plans. |
| `controls` | Full status and unabridged index comparisons at the first, middle and last observations of 32 configurations. Every row matches the projected selection exactly. |
| `exhaustive` | Direct subset enumeration on nine-tick histories with variable deadlines. |
| `calendars` | Seven-tick histories crossed with all opening calendars, plus counterfactual deletion of mandatory starts. |
| `charged` | Six event ticks with common window widths from one to five, checking joint minimization of approvals and the number of requests first served by them. |
| `named` | Six ticks with two distinct names. Checks the constrained first-coverage solver against direct enumeration. |

## Notice flags

`linked` means an exact Ubuntu binary or Debian source match. `listed` narrows Ubuntu matches to the names explicitly listed for a release. `cve` requires a linked notice with a CVE. `prior` also requires the notice date to precede the request. On Ubuntu, `listed_cve` requires one matched notice both to list the advancing binary explicitly and to include a CVE. `listed_prior` imposes both conditions and a strictly earlier notice date on the same record. The Ubuntu-only `kev` flag indicates a notice that carries at least one CVE in the frozen KEV catalog. `kev_prior` requires both dates to be earlier. These are retrospective diagnostics. Multiple IDs on a notice do not establish which particular identifier applies to an installed binary.

## Advance notice

A review is specific to a trial. On the daily calendar, the latest feasible start for the batch is the smallest of its member limits. At positive lead g, check each test from s just after processing changes at s+h−g. Notify if the test is still active and its batch limit is less than s+h. A change exactly at completion would otherwise force a reservation without the required notice. When the limit is at least s+h, any intervening change allows a restart. The code tests the alert against an explicit continuation of each observed prefix. The zero-lead case counts only actual exceptions. This exercise conditions on the specified controller and makes no assumption about review effort or actual consent.

In `src/standby.py`, an active test from s reaches its last start R strictly before completion. Write d = R−s. Start a backup if d ≥ g or d > h−g. If d < g, alert at R for the backup if present, otherwise for the original. If a change forces a reservation and no notice has been given, alert for the original when time permits and otherwise for the backup. Release the announced trial, discarding the other. If the original finishes current, release it and discard any backup. For each lead g, every originally exceptional batch needs a notice. A current batch with fewer than g ticks between its first successful start and last permissible start also needs one. A change at the original completion could force its entire window after the alert cutoff. All these windows are disjoint and appear in `alert_windows.csv`. The program checks every lead against the lower bound on the nine-tick histories.

For a necessary backup, let q be the first change after s, or infinity. The extra work bound is min(q,s+h)−R unless s+h−g < q ≤ s+h, when it is q−s. In the latter case the backup must finish. The original work bound already allows as much as h−(q−s) toward the full test. This accounts for overlap between the two lower bounds.

`src/retention.py` studies an alternative contract. When the passing result can be retained after completion, alert for the original at R if d < g and otherwise upon reservation. The original can be held until the alert has had its full lead time without booking another test slot. For every admitted request the program checks the actual release against its own deadline. It checks all changes through that date, including those while the test result is held.

## Independent checks

`src/exhaustive.py` evaluates ordinary schedules by enumerating cut subsets, independently of interval packing. Variable deadlines allow immediate starts or three ticks of slack, clipped at the last possible start. The calendar experiment uses two ticks of slack. For each attempted cut, `src/effort.py` constructs a continuation with that cut as the only quiet way to serve a pending request, then invokes the offline solver again with that cut forbidden. The common-width six-event design covers all ternary strings of unchanged, background and request events, followed by silence. These three designs use test lengths from one to six ticks. A fourth design checks a veto on changes to the requested name over six ticks. It enumerates four event types (quiet, background and either of two named advances), test lengths from one to four, and deadlines allowing up to two ticks of slack. Only advances with enough time for testing create requests.

The decision tree in `src/decision_tree.py` uses the same nine-tick input alphabet. It first solves for the smallest exception and alert counts separately on each path among policies able to meet deadlines on every path. With unlimited capacity and no test cost, starting every useful trial is safe in this first pass. A call can be delayed to its cutoff without increasing the number of calls. Each release choice and cutoff alert is made after seeing that day's event. Backward induction keeps an action only when every possible next observation still has a feasible continuation. The second pass imposes both minima at every leaf, explicitly branches over retained and newly started tests, and minimizes starts and occupied ticks separately for each leaf. Different policies can realize the individual minima. The solver uses only the event alphabet and the feasibility conditions. It calls the scheduling implementations for comparison after both passes.
