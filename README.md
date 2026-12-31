# StageBound capacity and sharing experiments for security updates

StageBound schedules tests of frozen upgrade plans. An approved exception allows a tested image to be promoted after a plan change. A test that is restarted or abandoned still consumes time. These experiments separate the effect of restart decisions from the number of slots, the timing of borrowed slots and the release dates operators want to preserve.

The main replay uses six Ubuntu and two Debian cloud templates. A separate workload uses the dates of security notices for nine earlier releases. The inputs, solvers, unit tests, result checksums and optional independent verifiers are included here.

## Citation

Yavas, C. E., Mead, N. R., Chen, L., & Shan, L. (2026). *StageBound capacity and sharing experiments for security updates* ([v1.0.0](https://github.com/cemildocuments/stagebound-capacity/releases/tag/v1.0.0)) [Software]. Zenodo. [https://doi.org/10.5281/zenodo.25851044](https://doi.org/10.5281/zenodo.25851044)

See [CITATION.cff](CITATION.cff) for machine-readable citation metadata.

## Reproduce the results

Run from the root of `stagebound-capacity` with Python 3.12. The standard experiment requires the Debian version comparator. Once installed, all main replays and tests run offline.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python run.py --workers 4 --verify
```

On Windows use `.venv\Scripts\python.exe`. Choose `--workers 1` for a sequential run or `--output PATH` for a separate output directory. Keep assertions enabled. Allow several minutes depending on the number of workers and processor speed. The driver checks the 50 inputs in `data/SHA256SUMS`, writes 53 UTF-8 CSV tables in `results/` with stable ordering and LF endings, and checks their contents against `expected.sha256`. The test suite has 82 tests.

## Find a comparison

After the replay, run `.venv/bin/python tools/summarize.py` for paired results across the six panels.

Start with `results/fleet.csv`. Filter on `group=ubuntu`, `panel=matched`, `h=3` and `d=5`. All policies see the same 1,104 requests, deadlines and UTC availability. Every active queue supplies one slot to the fleet. A queue may briefly use two when another is idle. Extra capacity is studied separately in `reserve.csv`.

| Schedule | Approvals | First covered by exceptions | Tests | Slot-days | Earlier requests |
| --- | ---: | ---: | ---: | ---: | ---: |
| Fixed Guarded | 155 | 257 | 1,078 | 2,627 | 0 |
| Last-tick loan | 154 | 256 | 1,079 | 2,629 | 6 |
| Protected borrowing | 152 | 254 | 1,079 | 2,629 | 6 |
| Protected with time reuse | 152 | 254 | 1,079 | 2,629 | 9 |
| Eager borrowing | 152 | 254 | 1,079 | 2,629 | 9 |

For these requests, the unrestricted approval minimum is 115. Keeping the release dates achievable by Guarded and the original fleet size raises the minimum to 152. On the primary seven-day cohort of 1,147 requests, Guarded and protected borrowing each use 14 approvals and 2,631 slot-days. Unrestricted StageBound also uses 14 approvals, with 2,635 slot-days. The measured workload and the maximum available slots are separate quantities.

1. `capacity.csv` crosses five rules with fixed per-queue slot limits. `promises.csv` gives the optimal counts with and without release commitments. `promise_cuts.csv` gives feasible choices attaining the fleet minimum on the main panels.
2. `loans.csv`, `effects.csv` and `occupancy.csv` explain individual improvements and costs. For example, select the Ubuntu 22.04 server (`jammy-server`), two-day tests, four-day deadlines and the 6 June 2026 request. Borrowing advances release from 9 to 8 June and avoids an exception.
3. `finite_pool.csv`, `random_pool.csv`, `contested.csv`, `lookahead.csv` and `perturbations.csv` include unfavorable cases and stress tests. `advisories.csv` describes the separate release-level calendar. [Experiment definitions](EXPERIMENTS.md) give the interpretation of all fields and the scenario design.

## Isolate the timing effect

In the 73 matched Ubuntu settings, protected borrowing and fixed assignment used equal numbers of tests, slot-days and peak slots in 50. Protected borrowing saved an approval in one of those 50 and tied on approvals in 49. Against last-tick lending the corresponding counts are one gain and 58 ties. Equality here is observed after replay. The two rules can use slots on different days.

For a controlled intervention, `burst_timing.csv` contains every background-change pattern after a request burst in two queues for seven test durations. The design fixes two physical slots and the request sequence at each duration. Filter on `uninterrupted=1` to hold trial count, work and peak concurrency constant by construction. A change before transfer can consume additional work. All interrupted histories are included. See [the timing design](EXPERIMENTS.md#timing-after-a-burst) for the mask and exact counts.

## Try the sharing rule

The two queues below share two physical slots. The second can lend its slot to the first. A background change on tick 5 would invalidate the serial trial just as it finished.

```python
from src.pool import History, replay, check_pool

a = History("a", 0, 6, {0, 1, 2, 5}, {0: 1, 1: 2, 2: 3})
b = History("b", 0, 6, set(), {})
pool = replay([a, b], h=2, p=2, budget=1, recycle=True)
summary, loans, effects = check_pool(pool, [a, b], 2)
print(summary["avoided"], summary["work_delta"], summary["max_delta"])
# 1 0 1
print(loans)
# [('a', 2, 3, 'transfer')]
```

The incremental interface is `Pool.step(t, observations, closing)`. Each present queue emits 0 for quiet, 1 for a background change or 2 for a request. A retiring queue observes its last boundary and offers no capacity after it. A monetary value, risk score or prediction is unnecessary.

## Independent optimization and input checks

A second solver reconstructs the release promises from observations, uses a binary variable for every feasible queue and start, and checks 2,442 integer-program optima. This optional check uses NumPy and SciPy. Run after generating the CSV files.

```sh
.venv/bin/python -m pip install numpy==1.26.3 scipy==1.11.4
.venv/bin/python tools/check_promises.py --all-reserves
```

For another output path add `--results PATH`. The earlier advisory dates can also be extracted from the two full snapshots specified in [the source notes](data/SOURCES.md). The optional extractor uses `ijson==3.6.0`.

```sh
.venv/bin/python -m pip install ijson==3.6.0
.venv/bin/python tools/advisory_dates.py database-all.json.bz2 DSA-list
```

## Baseline provenance

The original [StageBound experiments, v1.2.0](https://doi.org/10.5281/zenodo.25846511) supply the baseline histories and 35 original output checksums. This project reproduces those results and adds one earlier advisory dataset and 18 result tables.

## Original image replay

The resolver tables cover 18,086 profile-specific simulations on projected inputs. An independent run on original installed databases and complete indexes distinguishes 20 more profile-specific inputs. The verification pass compares all 18,106 recorded plan digests. A separate set of 96 checks preserves the full name-to-version mappings at three dates per configuration. A complete run checks all seven weekly release days and both daily event orders. It includes 47,844,672 short-history cut subsets and 368,640 advance-notice cases.

### Start with a single decision

The following example replays the first five changes of a December 2023 sequence on the Ubuntu 22.04 server template. Day zero is December 7. A three-day test must be released within seven days of each request. The change on day 5 makes it impossible to restart the test begun on day 4 for the request from day 0.

```python
from src.schedule import stagebound, verify

changes = [0, 1, 4, 5, 8]
latest = {day: day + 4 for day in changes}
out = stagebound(changes, latest, h=3)
verify(out, changes, latest, h=3)
print(out.cuts, out.witnesses, out.peak)
# [4, 8] [0] 2
```

A background change belongs to `changes` and has no entry in `latest`. To model a common release calendar, pass `allowed` as a set of legal **start** days. Subtract the test duration from each permitted release day. Each request must retain at least one legal start. The stream interface in `src/schedule.py` accepts ordered pairs of change time and latest start, with `None` marking background changes.

A second example shows how a backup test changes the time at which review can begin. A request on day zero has a last start on day four. A change on day five arrives at completion of the day-two trial. The backup started on day four finishes on day seven, allowing a reviewer to be called after the change becomes known.

```python
from src.standby import standby

run, alerts = standby([0, 2, 5], {0: 4}, h=3, lead=1)
print(run.cuts, alerts)
# [4] {4: 5}
```

### Inspect the original outputs

1. Filter `results/totals.csv` to `Ubuntu, security, apt, cloud`, then compare policy rows. Each profile has its own test slots. `requests` counts admissions with full seven-day follow-up. `immediate_starts` counts all security advancement days with three days of follow-up for the separate drift calculation.
2. Open `results/requests.csv` to inspect individual request dates. Each policy column gives its delay in days to first coverage. A value of `-1` means no qualifying cut was promoted by the observation boundary.
3. In `results/conflicts.csv`, filter by image, scope, engine and arrival. Every row shows one legal replacement start and the first intervening change that invalidates it. The rows for one witness cover the entire window. Distinct witnesses have disjoint windows.
4. Use `results/work.csv` and `results/effort.csv` to distinguish canceled and completed work and to compare the observed work against the lower bound for causal policies.
5. Compare `results/reviews.csv` and `results/standby.csv` at the same lead. Each row of `results/alert_windows.csv` demonstrates why a separate alert is necessary, even for some tests that end with a current promotion.
6. In `results/backup_work.csv`, group by lead time and sum `extra_lower`. This gives a lower bound on extra test time if a test must be released or discarded upon completion. In `results/standby.csv`, the `hold_` columns allow a completed result to remain valid without occupying a test slot. The retained image can wait for review.
7. Check `results/decision_tree.csv` to compare each lead against independent finite decisions with a common observed past. The policy meets the minimum start count on every tested path. It need not minimize total test time on all paths.
8. To hold the event stream fixed while varying start times, sum `results/openings.csv` by `calendar`. Divide work by two to convert half-days to slot-days. These rows cover 1,236 requests for each calendar.
9. Check `results/simulations.csv`, `results/controls.csv`, `results/exhaustive.csv`, `results/calendars.csv`, `results/charged.csv` and `results/named.csv` for the full-input replay controls and finite scheduling experiments.

The [experiment guide](EXPERIMENTS.md) defines every policy, panel and output. [Input records and attribution](data/SOURCES.md) describes the source locations, archive dictionaries, checksums and notice joins.

### Optional resolver and archive checks

For a local resolver comparison, use an unprivileged Linux environment with APT 2.8.3, Bash, awk and standard command-line utilities. The reference setup uses the arm64 binary with target architecture amd64. The command prepares private status and archive lists from the frozen package records and invokes `apt-get --simulate`.

```sh
.venv/bin/python tools/apt_replay.py --sample 2 --workers 2
.venv/bin/python tools/apt_replay.py --workers 2
```

The first command checks up to two distinct inputs per configuration. The second checks all of them. APT versions can differ in upgrade policy and tie breaking. The tool checks complete name-to-version mappings against the frozen selections and signals a mismatch.

To verify original repository records, the next commands retrieve the first, middle and last lookups for each selected table. They check the frozen InRelease digest, the suite, signed date, package file size and digest, and the ordered field projection. Supply the appropriate distribution keyring to check the archive signatures with `gpgv` as well.

```sh
.venv/bin/python tools/verify_archive.py --series jammy --pocket security updates
.venv/bin/python tools/verify_archive.py --series bookworm --pocket base security \
  --debian-keyring /usr/share/keyrings/debian-archive-keyring.gpg
```

Use `--all` to check every selected lookup. This entails many archive requests. A local mirror is faster for repeated checks. With `--local PATH` the input layout is `indices/SUITE/YYYYMMDD.InRelease` and `lists/SHA256.xz`. Phase lookups use `indices/SUITE/YYYYMMDDThhmmssZ.InRelease`. Use separate roots for Ubuntu and Debian. Historical remote availability and the set of keys shipped by current keyring packages can change.

### Repeat a full-input comparison

To run APT on the unabridged public data, put the original compressed files in `lists/` under the local archive root. Copy each installed database from the corresponding disk image to a separate directory as `SERIES-PROFILE.status`. For the first Ubuntu 22.04 security case the databases are `jammy-server.status` and `jammy-minimal.status`. Use the same unprivileged Linux environment as for `apt_replay.py`.

```sh
.venv/bin/python tools/full_replay.py --series jammy --scope security \
  --local /path/to/ubuntu --status-dir /path/to/status --sample 1
```

The tool verifies the status file, compressed and uncompressed index digests, APT version and complete selected plans. Use `--start` to change the zero-based offset in first-occurrence order. Omitting `--sample` runs all remaining distinct inputs for the selected configuration. For `--scope refresh` use the newer pair of status files. [Source notes](data/SOURCES.md) give the archive paths, image records and solver settings. The offline command at the top of this file compares the stored results without any remote lookups.

## Interpretation and reuse

The image histories describe simulated rebuilds of fixed inventories. The advisory experiment uses publication dates only. Each model assumes that tests pass. Installation success, revocation, vulnerability remediation and risk on operating systems require independent evidence. Grid settings reuse events, and the two distribution-specific advisory pools reuse the combined advisory data.

The experiment code is under the [MIT license](LICENSE). The [source notes](data/SOURCES.md) credit Canonical, the Ubuntu and Debian communities and CISA, and specify the upstream terms.
