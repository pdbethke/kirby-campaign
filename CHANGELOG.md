# Changelog

## 0.12.0 — unreleased

### Added
- `seating.character_player` (whose choice a campaign character is: its owner's, or the GM's while they control it) and
  `seating.may_seat_as_player` (in a story campaign only the GM seats somebody else to a character, or takes an NPC).

## 0.11.0 — 2026-12-27

### Added
- `fight_setups`: named setups for a random fight (`SETUPS`: Quick brawl, Long war, First blood), each a
  `FightSetup` stating every term but the seed and the campaign. Chosen by name, never applied unasked.

## 0.10.0 — 2026-12-26

The experience a character brings from another campaign enters the ledger only as a GM's decision, made as
the character joins; until then the whole character waits (Peter, 2026-12-26).

### Added
- `xp_ledger`: `credit_on_add` (what an add credits, or None: a GM must decide first), `check_credit` (none, some or
  all of the claim), `CreditRefused` and its `CreditRefusal`.
- `campaign_log`: `InstanceAdmitted` and `InstanceTurnedAway` (a GM's decision on an undecided add), `is_undecided`,
  `Trigger.GM_DECIDED`.

### Changed (breaking)
- `InstanceAdded` is format 2: `claimed_xp` and `credited_xp` (None: undecided) replace `baseline_xp`. A stored format 1
  entry still reads, as `InstanceAddedV1`.
- An add or an admission that credits experience is `AWARD_XP` as well as `ADD_INSTANCE`, so an AI GM who needs a
  person to award XP needs one to credit any.
- `takes_effect` and `PendingEntry` take `undecided`.

## 0.9.0 — 2026-12-25

Plan 3 (fights) of the kirby-api lift, Tasks 6 and 8: the campaign rules the old fight routes and create door
held, pure, and a campaign's part of a fight's terms. Requires kirby-combat 0.51.0 (the plan's engine; released before this package). No new
dependency, and nothing imports a seat implementation: `Controller` is this package's own.

### Added
- `seating`: `Controller` (`PLAYER`, `GM`, `MODEL`, `EV`; the consumer maps its seat layer's controller
  to it at the seam), `Seat(combatant_id, controller, is_npc, squad)` (frozen, every field stated, squad
  None is "in no squad"), `Refusal(combatant_ids)` and its three kinds `PlayerCharacterSeatedToAModel`,
  `PlayerInASquad`, `ModelSquadAgainstPlayers`, and `check(seats) -> tuple[Refusal, ...]`: every refusal
  that applies in a fixed order (the old door raised only the first), combatant ids sorted. A combatant
  seated twice is a `ValueError`. The two squad refusals are a capability limit of the harness (Q9),
  not a game rule.
- `matchmaking`: `Candidate(base_id, name, total_cost)`, `Roster(base_ids, names, costs, anchor_cost,
  band_pct)`, `RosterUnavailable`, `pick(pool, *, count, rng, bands, fewest, most)` (the pool ordered by
  base id, one anchor from `rng`, the band widened in the order stated until `count - 1` others fit) and
  `by_names(pool, *, names, fewest, most)` (each name matches one candidate whole, case-insensitive; band
  `round(100 * spread / anchor)`; a name given twice is refused). Bands and bounds are required; the harness's 10/20/35 and 3..10 are
  the caller's to state.
- `fights`: `DeclareRefusal` (`NOT_YOURS`, `A_SEAT_ANSWERS`) and
  `declare_refusal(*, is_gm, is_operator, actor_sub, player_sub, controller) -> DeclareRefusal | None`
  (ownership asked first, then the controller, the old declaration order),
  `may_watch(*, purpose, is_gm, is_operator, membership_active)` (Q10; a fight campaign's answer is
  `may_fight_in`'s) and `may_read_decisions(*, is_gm, is_operator)` (Q7). Operators count as the GM.
- `campaign_log`: `GmAct.SET_FIGHT_TERMS` and the event `FightTermsSet(gear_economy, doubling)` (kind
  `fight_terms_set`, version 1): a campaign's part of a fight's terms, both stated whole, AT_ONCE (a fight
  pins its terms at create), act `SET_FIGHT_TERMS`. The two types are kirby-combat's `GearEconomy` and
  `Doubling` (kirby-cost's own classes, on kirby-combat 0.51.0's import surface); no new dependency.

### Added (plan 3b, Task 2: items 12, 13, 30; Peter 2026-12-22)
- `fights.may_advance(*, purpose, is_gm, is_operator, membership_active, actor_sub, creator_sub) -> bool`:
  the campaign's GM or an operator (anywhere, as in `may_fight_in`), or the fight's creator while still
  admitted to the campaign (the admission is `may_fight_in`'s, asked of the actor's facts), may step or run a
  fight. Plan 3 Task 10's D3 lets members create, and a creator who could not advance would hold a dead fight;
  a creator removed from a story campaign is refused (coordinator ruling 2026-12-22). `creator_sub` is the
  subject the caller stored at create; never inferred from a participant.
- `fights.may_read_orders(*, is_gm, is_operator, actor_sub, player_sub) -> bool`: the GM and operators read
  every fighter's standing orders; a player reads the orders of a fighter they play (`player_sub`, the
  ownership half of `declare_refusal`). Reading an opponent's orders is refused: metagaming, the reason of
  `may_read_decisions` (Q7; Peter's item 12, coordinator ruling 2026-12-22).
- `seating.InstanceStanding(is_active, roster_status)` and two refusals named for their reason,
  `InstanceInactive` and `InstanceRetired`, returned by `check` after the other three (an instance both
  inactive and retired earns both). Only those two: a benched or a dead character may be seated (Peter 2026-12-25).

### Changed (plan 3b, Task 2)
- `seating.Seat` gains a required field `instance: InstanceStanding | None` (None is "a base seated with no
  campaign instance", a fight campaign's fighter). Day 0: no default, so every caller states it; the campaign
  service's `fights.create` and random fights must pass it (plan 3b Task 5).

### Changed (plan 3b, Task 5a: item 6, widened to None)
- `roster.check_rosterable(base_owner_sub=...)` and `pending.may_submit(owner_sub=...)` take `str | None`.
  None is the codex's grantee view, "owned outside your org" (kirby-codex-api withholds a granted base's
  owner): a GM may add the base or submit a version of it; nobody else is ever its owner, so a player is
  refused (`NOT_THE_OWNER`, `False`). None is never compared as a sub. A blank string is still a `ValueError`.

### Added (plan 3b, Task 5b: item 17)
- `campaign_log.GearListSet(items)` (kind `gear_list_set`, version 1): a money campaign's gear list became
  `items`, whole. Each item is a JSON object as the campaign service's wire states it (a kirby-arsenal item id,
  or a GM's own purchase); this package reads nothing inside one, since it may not import kirby-cost. An empty
  tuple is a list with nothing on it. Act `SET_FIGHT_TERMS` (no new `GmAct`: the economy and its list are the
  campaign's gear, gated together), AT_ONCE. `to_wire` writes a tuple field as a list and `from_wire` reads a
  list back as a tuple (a non-list is refused, naming the field).

### Added (player AI proxy, Task 1)
- `proxy`: `BreakOff` (`HURT`, `BADLY_HURT`, `NEVER`), `LethalForce` (`FREELY`, `LAST_RESORT`), `FROM_BUILD`
  (the stated style value for "the build's own"), `MAX_LINES` 12, `MAX_LINE_LENGTH` 200 and
  `Guidelines(style, break_off, protect_instance_id, lethal, lines)` (frozen, every choice stated;
  `protect_instance_id=None` is "nobody"; refuses a blank, an over-long or a thirteenth line).
  `guidelines_refusal(...)` answers `GuidelinesRefusal` (`UNKNOWN_STYLE`, `PROTECT_SELF`,
  `PROTECT_NOT_IN_CAMPAIGN`, `PROTECT_NOT_ACTIVE`) or None; the caller passes `known_styles` (kirby-ai's
  catalog, which this package cannot import). `may_set_guidelines` / `may_read_guidelines` delegate to
  `fights.may_read_orders`. `proxy_switch_refusal(*, proxy_seat, controller, has_guidelines)`
  answers `ProxySwitchRefusal` (`PROXIES_OFF`, `NOT_A_PLAYER_FIGHTER`, `NO_GUIDELINES`,
  in that order); ownership stays `declare_refusal`'s. A fighter with canon directives may go on proxy:
  his player's guidelines win over them (Peter, 2026-12-25).
- `BreakOff.rung`: the engine health rung each break-off names, typed as kirby-combat's `HealthState`
  (`hurt` is `"wounded"`, `badly_hurt` `"critical"`, `never` None), checked against `HealthState` at import
  (final review M1b; was a service constant).
- `SeatedInstance(combatant_id, side)`, `ProtecteeSeated(combatant_id)`, `ProtecteeAbsent()` and
  `protectee_placement(*, protect_instance_id, own_side, seated)`: the protectee counts only when seated on
  the fighter's own side; not seated, across the table, or a free-for-all (side None) is absent (final review
  M1a; was service code).
- `fights.DeclareRefusal.ON_PROXY` and `fights.phase_declare_refusal(*, ..., on_proxy)`: `declare_refusal`
  first, then a fighter on proxy refuses a declaration of his own Phase (`on_proxy`) for everybody, since
  nothing reads it (final review I1). `declare_refusal` itself takes no proxy fact: an out-of-turn answer and
  standing orders stay the player's on proxy.
- `campaign_log.GmAct.SET_PROXY` and the event `ProxySettingSet(enabled, seat)` (kind `proxy_setting_set`,
  version 1): proxies on with a named seat, or off with no seat; AT_ONCE (a fight pins the seat at create).

### Tests
- `tests/test_pure_code.py` (Peter, 2026-12-19: "add the purity guard now"): parses every tracked module of
  `kirby_campaign/` with `ast` and fails, naming file and line, on a database, web or network library, on
  kirby-ai or any service or gateway package, on any import outside the standard library, this package and
  its two dependencies, and on reading the environment, a file or running a process. Modelled on kirby-cost's guard of the same name. Aliased or non-literal dynamic imports
  are beyond a static check.

## 0.8.0 (not published on its own; first shipped in 0.9.0)

Plan 2b-4 of the kirby-api lift: the pure rules the characters and teams services call. No new
dependency: kirby-cost is not imported (`tests/test_independence.py` stands).

### Added
- `tiers.CHARACTER_OVERRIDES` (`character_name`, `background`, `personality`, `quote`, `tactics`,
  `appearance`, `notes`), `tiers.CHARACTER_STATE` (`current_state`, `current_location`,
  `status_notes`, `is_active`) and `tiers.effective_character(definition, instance)`, the same
  shape as `effective_team`: None inherits, `""` is honoured, no instance answers the definition
  with state None. The three current vitals are not character state (plan 2b-4, R4).
- `pending.may_approve(*, is_gm, actor_sub, submitted_by_sub)`: False for the actor who submitted
  the version whether or not they hold GM, then GM only (R10). `pending.may_reject`, same
  signature and the same rule (one body): kirby-api's approver rule guarded reject too.
- `bible.binds(*, is_npc)`: house rules bind a player character, not a GM's NPC (Q3).
- `team.TeamType` (`HERO`, `VILLAIN`, `AGENCY`, `NEUTRAL`, `OTHER`).
- `campaign_log.TeamAdded(instance_id, team_def_id)` (AT_ONCE, act `ADD_TEAM`) and
  `GmAct.ADD_TEAM`, beside `InstanceAdded`.
- `versions.xp_available(*, published_cost, awarded, forfeited)`: the XP an instance has to
  spend now (awarded, less the published version's xp_cost, less what regressions forfeited).
  `check_xp` uses the same statement, so the check and the figure agree (plan 2b-4 Task 10).
- `campaign_log.DraftRebased(instance_id, version_number, from_base_version, to_base_version,
  xp_cost)`: a draft re-aimed at the base version its instance reads now. A record (AT_ONCE),
  no GM act, like the `VersionSubmitted` it repeats (Q2).
- `pending.may_rebase_draft` and `pending.may_read_version` (`*, is_gm, actor_sub,
  submitted_by_sub`): the actor who submitted the version, or a GM.
- `roster.may_submit_version(*, status: RosterStatus)`: only an ACTIVE character takes a new
  version, as kirby-api's proposals refused any other status.

### Changed (breaking)
- `team.TEAM_TYPES` (the tuple) and its export are removed; `TeamType` replaces it, so the domain
  value is an object and not a string.
- `Team.team_type` is now a required `TeamType` with no default (it defaulted to `"other"`). A
  bare string is refused; read a stored or wire value with `TeamType(value)`, which raises on an
  unknown one.
## 0.7.0

Plan 2b-3 of the kirby-api lift: the bible's house rules as typed values, and the name half of
conflict detection as pure rules. Builds on 0.6.0. No new dependency: kirby-cost is not imported
(`tests/test_independence.py` stands).

### Added
- `bible`: `HouseRules(build_total, max_active_points_per_power, max_multipower_pool, vpp_allowed,
  prohibitions)`, frozen, every field stated; None is a rule the bible does not state. Numbers are
  whole numbers of 0 or more (a bool is refused), `vpp_allowed` a bool or None, `prohibitions` a
  `frozenset[Prohibition]`. `sentences()` gives one sentence per stated rule in a fixed order (build
  total, Active Points cap, Multipower cap, VPPs, then prohibited powers, Advantages, Limitations,
  each sorted). `to_wire()` / `from_wire()` are exact: a missing or extra key, a bool as a number,
  an unknown kind and a prohibition named twice are refused by name.
- `bible.ProhibitedKind` (`POWER`, `ADVANTAGE`, `LIMITATION`) and `Prohibition(kind, xmlid)`: a Hero
  Designer XMLID, upper-cased, a blank one or a display name (holding a space) refused. The bible
  states what the campaign rules out; kirby-cost's `CampaignRules.remove` is what holds a build to
  it (not wired here; a later plan). A POWER prohibition of `VPP` is refused whatever
  `vpp_allowed` is, naming `vpp_allowed`: that flag is the only way to state it.
- `conflicts`: `normalize_name`, `match_names(draft, existing) -> NameMatch | None`,
  `NameMatch(confidence, action)`, `ConflictKind` (`FUZZY_NAME`, `VECTOR_SIMILAR`),
  `SuggestedAction` (`REVIEW`, `MERGE`), `rank(candidates)` (best first, stable, one per kind and
  entity, at most `MAX_CANDIDATES` = 5; reads a caller's candidate by a `Candidate` protocol),
  `SIMILAR_TEXT` = 0.85 and `MIN_PROSE` = 20 (both compared with `>=`). kirby-api's thresholds
  move exactly: equal after normalizing is 0.99 and MERGE; a token Jaccard of at least 0.5, or one
  token set inside the other, is REVIEW at `max(jaccard, 0.6)` for a subset and the Jaccard
  otherwise; anything else is no match; a blank name matches nothing.
- `documents.Strictness` (`STRICT`, `MODERATE`, `LOOSE`, `PURE_FICTION`): how closely a real
  person's or event's record is followed; `pure_fiction` is content that is invented and follows
  no record. The four stored values, as the parked kirby-api's `real_history_strictness` column
  comment names them (kirby/characters/models.py and kirby/teams/models.py).

### Changed (breaking)
- `BibleField.SOURCE_DOCUMENTS` is removed (plan 2b-3, D4): nothing wrote it.
- `BibleWritten.format_version` is 2. `changes[HOUSE_RULES]` must be a `HouseRules` (never None;
  cleared house rules are a `HouseRules` with every rule unstated) and travels as
  `HouseRules.to_wire()`. Format 1 has no reader (Day 0): `from_wire("bible_written", 1, ...)`
  raises naming the kind and version. The log is append-only, so the service migration refuses a
  stored version-1 entry.

## 0.6.0

Plan 2b-2 of the kirby-api lift: the gates and vocabularies the campaign documents need. Builds on
0.5.0.

### Added
- `GmAct.RENAME_CAMPAIGN`, `ARCHIVE_CAMPAIGN`, `WRITE_BIBLE`, `ADD_MEMBER`, `REMOVE_MEMBER`.
- Events (all AT_ONCE, all with `to_wire`/`from_wire`): `CampaignRenamed(name)`,
  `CampaignArchived()`, `BibleWritten(changes)`, `MemberAdded(holder_sub, role)`,
  `MemberRemoved(holder_sub)` (each records its act), and the settings `AppliesAtSet(applies_at)`
  and `AiGmApprovalsSet(acts)` (no act: a setting is a person's). A `frozenset[GmAct]` field goes
  on the wire as a sorted list of values.
- `CampaignRestored()`: an archived campaign made active again. It records no act, because an AI GM
  never restores a campaign: `may_restore_campaign(author)` / `RestoreIsPersons` refuses an AI GM or
  the system by name. Archiving is a gated act, so an AI GM undoing it ungated would undo what a
  person had to approve.
- `BibleField`: the bible's nine writable fields. `BibleWritten.changes` maps each `BibleField` written
  to its JSON value (non-empty; a bare-string key or a non-JSON value is refused, NaN and infinity
  included, since JSONB has no such number), so a gated write is applied from the log entry when a
  person approves. `from_wire` raises `ValueError` naming an unknown field, and an
  `AiGmApprovalsSet` payload that is not a list.
- `may_change_settings(author)` / `SettingsArePersons`: only a PERSON changes a campaign setting;
  an AI GM or the system is refused by name (R9).
- `MemberStatus.PENDING`: an AI GM's gated add waiting for a person; holds no access. Nothing in
  the package branched on `MemberStatus`, so no existing rule treats it as ACTIVE.
- `Genre` (`CHAMPIONS`): any other value is refused.
- Document rules (R3, R7, R8, the knowledge unlock rule; every keyword argument is required):
  - `acl`: `ShareTier` (`NONE`..`OWNER`, an IntEnum), `resolve_tier(*, is_gm, is_owner, page_grant,
    entity_grant)` (GM, owner, page grant, entity grant, else NONE), `can_read`, `can_edit`,
    `project(tier, entity_type, payload)` and `LIMITED_FIELDS` (the whitelist per type; LIMITED on a
    type with none raises `NoLimitedView`, it never returns everything), `SHAREABLE`.
    `can_read_pages(tier)`: the pages are the body, read from OBSERVER up (a LIMITED reader sees the
    whitelist and no page). `can_read`, `can_edit` and `can_read_pages` refuse a bare int: the tier
    is a `ShareTier`.
  - `documents`: `EntityType` (one Enum: character, journal_entry, item, scene, event,
    relationship), `JournalKind`, `ItemKind`, `SceneKind`, `EventKind` (every value the old code
    named), `RELATABLE`, `may_create` (`NotCreatable`: a player creates only a player note),
    `may_read_relationship(*, is_gm, is_active_member, live_share)` (the GM reads every edge; an active
    member reads one shared with them; a share grants nothing to a non-member; `is_secret` is no input),
    `reading_tier(*, tier, is_published, is_active_member)` (a published entry is READ at OBSERVER at
    least by an active member, even over an explicit LIMITED grant; publication gives a non-member
    nothing), and `BodyFormat` (markdown, html, plaintext) and `PageType` (text, image, pdf, video),
    the journal page vocabularies the old model's comments named.
  - `documents.may_publish(*, is_gm)`: publishing or withdrawing an entry is the GM's, whatever tier
    is held.
  - `documents.normalise_tag` (trim and lowercase; `BlankTag` for a blank one): the one form of a
    tag, a document's or a knowledge tier's.
  - `sessions`: `SummaryState`, `check_move` (`MoveRefused`; R8, a restated state is no move),
    `on_end`, and `may_read_by_session(*, is_gm, is_active_member, listed)`: the GM reads every
    session and event; an active member reads a session that lists them and an event whose session
    lists them; a listing held by a removed or waiting member reads nothing; an event with no
    session is the GM's alone.
  - `investigation`: `evaluate_unlocks(tiers, unlocked, check)` with `Tier`, `Check`, `Unlock`,
    `Unlocks` (the result: the newly unlocked tiers and the blocked ones), `Blocked`, `BlockReason`,
    `UnlockMethod`, `TierSource`, `Confidence`, `LinkType`, `TIERABLE`.
    A tier unlocked earlier in the same call satisfies a later dependant (the old loop's cascade).
    `Tier.tier` is the tier number and the function evaluates in ascending number, ties by id,
    whatever order it is given: a dependant of a LOWER number than its prerequisite does not
    cascade in the same call. `Tier` and `Check` refuse a wrong-typed field at construction:
    `satisfied_*` must be a `frozenset` (a `str` would make the gates substring matches), `made_by`
    an int or None. A blank or whitespace-only `skill` or `prerequisite_relationship` is refused
    (None means no gate): a deliberate difference from the old loop, which gate-checked `""` but
    recorded the unlock as `gm_grant`, where this would have said `ROLL`; neither means anything.
    The source Enum is `TierSource` because `KnowledgeSource` is already `knowledge.py`'s passage
    record.
  - `investigation.may_read_tier(*, is_gm, is_active_member, holds_unlock)`: the GM reads every tier, an
    active member the tiers whose unlock they hold, a person with no standing none (an unlock held by a
    removed or waiting member opens nothing). `check_prerequisite(*, tier_id, prerequisite_id,
    prerequisites)`: refuses (`PrerequisiteCycle`) a prerequisite that is the tier or whose chain
    leads back to it.

## 0.5.0

Plan 2b-1 of the kirby-api lift: the rules 2a left in kirby-campaign-service (R5-R7), the roster, the
XP ledger and the fight campaigns' rules. Builds on 0.4.0. Not yet published: it is released from merged
main after the whole-branch review (Peter, 2026-12-12), before the service's pin
`kirby-campaign>=0.5.0` can resolve.

### Added: pending
- `PendingEntry`, `Blocker`, `blocking_entry`, `blocking_campaign_switch`, `what_unblocks`;
  `INSTANCE_CHANGES` / `VERSION_CHANGES` move here from the service.
- `may_submit` (a GM, or an active `PLAYER` who owns the character).
- `InstancePin`, `check_campaign_pinnable`, `InstancesUnpinned`.

### Added: xp_ledger (Task 8)
- `XpKind` (`AWARD`, `ADJUSTMENT`, `ROSTER_BASELINE`), `kind_of`, `check_award` (raises
  `XpBelowZero` / `XpBelowSpent(would_have, spent)`; both bind only a reduction, so a ledger that a
  regression put below its spend can still receive awards), `bulk_targets` (ACTIVE only).
- `XpAwarded` is format version 2: a non-zero amount (negative is a clawback) and a required
  nullable `session_id`. The 0.4.0 shape is `XpAwardedV1`, read-only, so a stored v1 entry reads.

### Added: campaign_roles, campaign_log
- `CampaignRole` (`GM`, `PLAYER`, `SPECTATOR`) and `MemberStatus`: the vocabularies the service's
  membership CHECKs are generated from.
- `FightPurpose` (`ARENA`, `TEST_FIGHTS`; `fixed_fields`, `archivable`; no title: names are stated by whoever provisions) and `may_fight_in`:
  who may start a fight in which campaign (Task 10).
- `GmAct.ADD_INSTANCE`; `InstanceAdded` (AT_ONCE, act `ADD_INSTANCE`; it carries the base's
  `baseline_xp` and the add's `pin`, because the entry alone is what a person approves);
  `ChangeWithdrawn` (control kind, AT_ONCE); `may_withdraw` / `NotWithdrawable`.
- A waiting `InstanceAdded` blocks a campaign mode switch (the pending-change table).

### Added: roster
- `RosterStatus`, `RosterRefusal`, `NotRosterable`; `check_may_add` (a GM, or an active `PLAYER`),
  `check_rosterable` (a player adds only a base they own; no duplicate), `check_add_pin` (a pin is
  stated in a pinned campaign and refused in a live one).

## 0.4.0

Plan 2a of the kirby-api lift (campaign storage, campaign log, character
versions). Builds on 0.3.0 (real weapons); release after it. Design: kirby
`docs/superpowers/specs/2026-11-24-*` §4, §4b, §8.2.

### Added: campaign_log
The campaign log's event kinds and the one rule for when an entry takes effect.
- Events: `VersionSubmitted`, `VersionApproved`, `VersionRejected`,
  `VersionRegressed` (with a required `XpOnRegression`), `XpAwarded`,
  `XpRefunded`, `ModeSwitched` (carrying its pin), `Rebased`,
  `ChangeAppliedNow`, `AiGmActApproved`, `AiGmActRefused`; `to_wire` /
  `from_wire`.
- `Author` / `AuthorKind`, `GmAct`, `AppliesAt`, `Timing`, `Trigger`.
- `when_it_applies`, `takes_effect` (an explicit per-kind table with
  import-time coverage checks), `acts_of`, `needs_person`.
- `regression_xp` / `RegressionXp`: a regression's XP consequence, the
  published cost less the republished one, refunded or forfeited as the GM
  said, only when positive.

### Added: versions
- `VersionState`, `VersionAct`, `next_state` (an explicit transition table),
  `is_approved`; `InheritanceMode`, `mode_of`, `base_version_to_read`.
- XP: `xp_spent`, `check_xp` (counts forfeited XP; the ledger's numbers may be
  negative), `check_version_xp` (composes `check_xp`'s arguments from the raw
  costs), `NotEnoughXp`.
- `check_approvable` / `BaseMoved`: a draft is approvable only against the
  base version it was costed on.
- Pins and rebasing: `check_pin`, `require_pin_when_pinned`, `check_rebase`,
  `check_switch`, `check_campaign_switch` and their errors.

## 0.3.0

### Added: real_weapons
Stored Real Weapon statements become the engine's start-of-fight statements.
- `WeaponGroupRecord`, `CalibreRecord`: one row per statement.
- `weapon_groups_in_fight`, `calibres_in_fight` (`campaign_id`, `character_id`
  required): that campaign's and character's rows, sorted by `power_id`, as
  `WeaponGroup` / `WeaponCalibre`.
- `state_real_weapon`: the GM's act. Checks a WF group against
  `wf_vocabulary()`, a calibre on a charged weapon (and none on a blade), and
  returns the records to store; raises `RealWeaponRefused` naming the power.
- Needs kirby-combat 0.47.1.

### Added: the world model
Records for a campaign world that several campaigns can share. Design: kirby
`docs/superpowers/specs/2026-11-21-living-world-design.md` §6.2-6.7.

- `Polity`, `Office`, `Tenure` (a reign is a tenure of the head-of-state office).
- `Person` (a world identity, optionally linked to a HERO build; player
  characters exist only in Kirby and belong to one campaign) and `Kin`.
- `Organisation` (a dynasty, a mob family and a villain organisation are one
  structure; it may be backed by several source families) with its own ladder of
  `Rank`s (each with an archetype build, how hard its members are to hit, and how
  many guards they keep); `Relation`, `EntityRef`.
- `Membership`: dated and ranked. A person may belong to several organisations;
  a promotion ends one membership and starts another, keeping the history.
- Offices, tenures, relations and memberships carry source ids like every
  other world record.
- `WorldEvent` with a truth and a public account, `Cause`, `Law`, and two
  knowledge tiers (`PUBLIC`, `TRUTH`, `account_at`).
- `WorldState`: one world's records, checked together. Structural references
  must resolve; kin and member ids may name people a source has pruned.
- `CampaignLayer`, `EncounterHook`, `visible_account`: what one campaign owns
  and what its players may read.
- The underworld: `UnderworldLimits` (no defaults: no limits, no underworld;
  protection per person, `untouchable` or, for a player character,
  `encounters_only`; the outsider and leak chances),
  `Chain`, `ChainStep`, `validate_step(step, *, chain, state, limits,
  hits_sent_this_week)` (send, defer over the weekly cap or while the step it
  answers has not happened, drop, or route a step against a player character
  to their session). Limits or a chain from another world raise.
- `WorldState` refuses a `SourceRef` claimed by two records or naming another world.
- Hits (`hits.py`): `select_hit_squad` (the target and their guards against an
  equal squad, lowest ranks first), `failure_chance` / `resolve_hit_by_odds` (the
  fallback for organisations with no builds to fight with), and
  `consequences_of_hit` (every casualty, a "hit" or "failed_hit" event with its
  street account, and the target's side's grudge). A purge (an organisation
  hitting its own member) is allowed: the target faces their own crew alone and
  no grudge results. Both resolving functions refuse a squad with nobody to send
  and any contradictory result. The off-screen fight itself is
  the consumer's: it hands in a `HitResult`.
- `WorldDate` (years may precede year 1).
- Depends on kirby-world 0.2.2 (`SourceRef`); `kirby_fms` is forbidden here.

### Added: scheduled history
A recorded timeline that runs until the players touch it. Design: kirby
`docs/superpowers/specs/2026-11-21-scheduled-history-design.md`.

- `ScheduledEvent` (date, same-day `ordinal`, conditions, effects, the truth
  and street accounts, citations, `origin` historical or gm, `at_table`,
  status), `Condition` (`CONDITION_KINDS`), and one record per effect kind:
  `Hit`, `Death`, `Join`, `Leave`, `RankChange`, `TakeOffice`, `LeaveOffice`,
  `NewRelation`, `EndRelation`, `SetHead`.
- `due(schedule, *, through)`, `judge(event, *, state, schedule)` →
  `HistoryVerdict` (`happens`, `dropped` with every reason, or
  `waiting_on_session`); effects bring their own conditions (a hit needs its
  target and shooters alive), so a world the players have changed drops an
  event with reasons; only bad data (an unknown rank, a reused id, an event
  that contradicts itself) raises. An event waiting on a staged one waits with
  it, even if its other conditions are not yet met.
- `changes_of(event, *, state, schedule)` → `HistoryChanges`: a death closes
  the dead person's memberships and tenures; a historical hit's deaths and
  grudge come from the shared hit core.
- `settle`, `played_as_history`, `changed_at_table`: the GM stages an event at
  the table and records how the session went.
- `hit_outcome` / `HitOutcome`: the checks, deaths and grudge rule of
  `consequences_of_hit`, split out with no chain step; `consequences_of_hit` is
  unchanged.
- The `history` cause kind (names its scheduled event), the `history` hit how,
  and the `informant` relation kind.
- `WorldState` accepts a dead head or heir until a successor is named.

## 0.2.0 — 2026-11-15

### Added — GM rulings
`RulingRecord` (a campaign's stored ruling) and `rulings_in_fight(records, *, campaign_id, character_id)`, which turns the records for one character in one campaign into the engine's `kirby_combat.rulings.Ruling` tuple, ordered by `(power_id or "", fact)`. An unknown fact raises `ValueError` (the engine validates it). Requires kirby-combat 0.39.0.
