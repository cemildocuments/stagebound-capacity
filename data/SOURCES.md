# Input records and attribution

All date labels are UTC. The archive study ends on 30 November 2026. The notice exports were collected on 29 December 2026. The dates in those exports are retrospective. Follow the IDs and version strings to check an individual match.

## Repository records

Each `<series>.<pocket>.json.xz` file is UTF-8 JSON compressed with XZ. Its fields are as follows.

* `suite` identifies the release or release pocket.
* `cards` gives a dictionary of package control stanzas retaining the 26 fields in `tools/verify_archive.py` when present. The projection keeps fields in input order and includes package identity, source, digest, location, size and dependency fields.
* `states` maps the first 32 hexadecimal characters of the SHA-256 digest of space-separated decimal stanza numbers to that ordered list of zero-based numbers. Equal keys were checked for equal lists within a dictionary.
* `days` gives rows of the form `[lookup date, signed Date, InRelease SHA-256, Packages.xz SHA-256, compressed bytes, state key]`. Standard lookup labels use `YYYYMMDD` and midnight.
* `.phase` files add records to the corresponding daily dictionary, preserving earlier numbers. The `old` field is the length of the original dictionary. Each extra day row also holds the nominal hour and the exact UTC lookup stamp. Midnight replacements and noon observations use the latest of the tested hourly lookups whose signed date is no later than the observation. An archive lookup label need not be the local publication time.

Ubuntu records come from [Canonical's snapshot service](https://snapshot.ubuntu.com/), using `https://snapshot.ubuntu.com/ubuntu/{stamp}/dists/{suite}/`. The release is fixed at the first observation. Its security and updates pockets are sampled by day. Debian records come from [Debian snapshot](https://snapshot.debian.org/), using `https://snapshot.debian.org/archive/{archive}/{stamp}/dists/{suite}/` with `debian` for the base and `debian-security` for security. Both Debian indexes are sampled by day.

For each suite, use `InRelease` and `main/binary-amd64/Packages.xz`. The collection verified archive signatures, suite or codename, index size and digest. Ubuntu uses the 2018 archive signing key. Debian uses the release-specific stable and security keys. `tools/verify_archive.py` records the fingerprints and can check the projection against the original files. The digest ledger identifies the selected historical data even when a service changes its lookup behavior.

### Complete-index controls

`unabridged.json.xz` records a fresh APT comparison on the original status databases and unabridged package indexes. Its `indexes` dictionary maps each selected compressed index digest to the digest after decompression. The 5,233 compressed objects represent 5,232 distinct byte sequences after decompression. The `plans` dictionary groups records by `series.scope`. Each record contains the full security, updates and base SHA-256 digests in that order, then the result digests by profile. An underscore marks an omitted pocket. For each profile the hashed bytes are `json.dumps(plan, sort_keys=True, ensure_ascii=True, separators=(', ', ': ')).encode('utf-8')`, where `plan` maps upgraded or newly selected names to versions.

For each configuration the solver evaluates distinct combinations of uncompressed indexes. Timing and aligned cases reuse previously evaluated full inputs from security and both pockets, respectively. For Ubuntu the profiles are `server` and `minimal`. For Debian the profile is `genericcloud`. The 18,106 selections correspond to 18,086 profile-specific projected inputs. Different complete records can share a projection. `src/full_inputs.py` verifies every mapping and rejects duplicate, missing, extraneous or inconsistent results. Use `tools/full_replay.py` for an independent run against original local data.

## Image records

`profiles.json.xz` stores installed names and versions for standard server and minimal cloud images and three desktop live-media manifests. `refresh-profiles.json.xz` contains six alternate cloud images. `debian-profiles.json.xz` contains the two generic cloud images. Each object gives its original download location, inventory and checksums. In the cloud records, `status` holds the retained fields for installed packages, and `status_sha256` identifies the full original database. The desktop names exclude entries marked `snap:`.

The sources are [Ubuntu cloud images](https://cloud-images.ubuntu.com/), [Ubuntu desktop releases](https://old-releases.ubuntu.com/releases/) and [Debian cloud images](https://cloud.debian.org/images/cloud/). Ubuntu cloud image and manifest hashes were verified using the signed checksum lists. Debian image SHA-512 digests were checked against the published lists retrieved over HTTPS. The cloud inventories were read from `/var/lib/dpkg/status` in the disk files. Each Ubuntu cloud inventory was also checked against its published manifest.

## Resolver observations

`apt.<series>.<scope>.json.xz` maps archive state combinations to profile-specific mappings from binary name to version. Preinstalled names omitted from a plan keep their installed versions. New names can appear for the scopes `add` and `addboth`. The controller sees changes to this combined vector. `src/archive.py` reuses an observation only when the relevant ordered input states and profile configuration are identical.

The frozen resolver is APT 2.8.3 in [Ubuntu Base 24.04.3](https://cdimage.ubuntu.com/ubuntu-base/releases/24.04/release/) on arm64, with the target architecture set to amd64. The root filesystem archive `ubuntu-base-24.04.3-base-arm64.tar.gz` has SHA-256 `7b2dced6dd56ad5e4a813fa25c8de307b655fdabc6ea9213175a92c48dabb048`. Simulations use an isolated status file, Main only, uniform local origins, explicit inclusion of phased updates, and the default upgrade policy or its new-dependencies variant. Each input is a proposed rebuild of the same template. `full-input-checks.json.xz` records control runs on unabridged status and index inputs at the first, middle and last observed date of each initial, refreshed, wider and new-dependency configuration.

## Security records

* The [Ubuntu Security Notice database](https://usn.ubuntu.com/usn-db/database-all.json.bz2) was reduced to release, binary, source name, exact version, notice identifier, publication date, CVE identifiers and an explicit-list indicator. We selected security-pocket binaries in the original release inventories from notices dated 2023 onward. The result retains 2,322 notice and release pairs with 10,053 binary rows. Credit goes to Canonical and the Ubuntu Security Team. The modified USN data remain available under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) as specified by the [upstream project](https://github.com/canonical/ubuntu-security-notices).
* The [CISA Known Exploited Vulnerabilities Catalog](https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json), release 2026.12.29, supplies the addition dates of 48 overlapping identifiers. CISA distributes these data under [CC0 1.0](https://github.com/cisagov/kev-data/blob/develop/LICENSE). The `source` record in `notices.json.xz` gives both original file digests. The `notices` and `kev` records contain only the selected attributes. A notice can mention multiple vulnerabilities and packages.
* The [Debian Security Tracker team](https://salsa.debian.org/security-tracker-team/security-tracker) provides the [DSA list](https://salsa.debian.org/security-tracker-team/security-tracker/-/raw/master/data/DSA/list). `dsa.json.xz` retains 1,544 dated records with a concrete source version for bookworm or trixie from 2023 onward. Each key combines the advisory ID, release and source name. Each value gives date, release, source, version and CVE identifiers. The source file SHA-256 is `bc70fc5bac1eca91e37afb842f57013fc07688a0a2502f7d702cc3f5d722065a`.

### Advisory calendar, 2012–2022

`advisory_dates.json.xz` contains dates, release labels and notice IDs extracted from the same full USN and DSA snapshots of 29 December 2026. The USN source digest is `efb3a0261c4219034c71d21151ed9d92d56d8d4789baf32eaf5c8a8d8b76006c`. The DSA digest is above. Both URLs and digests are recorded in the file. The USN projection has the same Canonical attribution and CC BY-SA 4.0 terms as above.

Use the first 30 full calendar months after issue for [Ubuntu LTS](https://ubuntu.com/about/release-cycle) and [Debian stable](https://www.debian.org/releases/) releases in 2012–2020. Ubuntu 12.04, 14.04, 16.04, 18.04 and 20.04 start on 1 May of their issue years. The Debian 7, 8, 9 and 10 windows start on 1 June 2013, 1 May 2015, 1 July 2017 and 1 August 2019. A USN is included when its release dictionary contains the series. A DSA must list a concrete fixed source version for the release. Include each release and notice once, then collapse simultaneous items by release and calendar day. The first day in this calendar is eligible for an event. There are 6,346 records on 3,676 release-days. No binary version inference is made from a notice here.

`tools/advisory_dates.py` can re-extract these records from the complete, matching source files with `ijson==3.6.0`. The live exports evolve. The offline evaluation reads the dated extract in this directory.

## Terms

The MIT license covers the original experiment code and documentation. The upstream projects retain their respective terms for their metadata. The derived USN records follow the attribution and share-alike terms above. Lengths, version labels, identifiers, checksums and dated outcomes are provided to support verification and replication.
