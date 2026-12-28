# kirby-campaign

The campaign entity layer's **rules** for the Kirby HERO System platform:
teams, rosters, and the two-tier definition/instance merge.

No database, no HTTP, no tenancy. Its only dependencies are kirby-combat and kirby-world
(`pyproject.toml`); `tests/test_independence.py` forbids importing kirby-cost, kirby-sheet,
kirby-terrain, kirby-ai and kirby-fms.

## Team is not side

A **Team** is an identity that persists between fights — you are a Sentinel
on Tuesday and still one on Wednesday. A **side** is an alignment within one
fight: who is shooting at whom right now.

They usually agree, and they must be able to disagree — a schism, a
temporary alliance against something worse, a mind-controlled turncoat. So
`sides_from_teams` is the *default* mapping, not an identity, and
`assign_sides` never overwrites a side someone already carries.

```python
from kirby_campaign import Team, TeamMember, TeamType, sides_from_teams

sentinels = Team(
    id="sentinels", name="Sentinels of Dawn", team_type=TeamType.HERO,
    members=(TeamMember("aurora", "leader"), TeamMember("bulwark")),
    base_ids=("dawn-spire",),
)
sides_from_teams([sentinels])
# {'aurora': Side(id='sentinels of dawn', name='Sentinels of Dawn',
#                 team_id='sentinels'), 'bulwark': ...}
```

A `Side` is an object, not a string — `Side.named` folds case and spacing
into one identity, so `"Golden"` and `"golden"` are one army rather than
two. It lives in **kirby-combat**, because a free-for-all in an alley has
sides and no campaign at all.

## The dependency runs one way

kirby-campaign sits **above** kirby-combat and imports it. The reverse must
never happen: if the engine imported this package, resolving an attack would
depend on knowing what a campaign is, dragging rosters and narrative prose
behind every roll. `tests/test_independence.py` asserts both halves.

It is also **pure code**: `tests/test_pure_code.py` (0.9.0) fails, naming file and line, on any database,
web or network import, on kirby-ai or a service or gateway package, and on any import outside the standard
library, this package, kirby-combat and kirby-world, and on reading the environment, a file or running a
process. Rows live in the service that stores them.

## Two tiers

A library **definition** is the authored or sourcebook canon; a campaign
**instance** is a thin overlay of nullable overrides where NULL means
inherit, plus instance-only state.

```python
from kirby_campaign import effective_team

effective_team(definition, instance)   # COALESCE(instance, definition)
```

`COALESCE`, not `or`: an override of `""`, `0`, `False` or `()` is a
deliberate statement and is honoured. Only `None` inherits.

## Bases are builds

`Team.base_ids` are opaque references and nothing here dereferences them. A
Base is built with the base-building rules and imported from HDC, the same
as a character — kirby-cost costs it, and in a fight its walls are terrain
with BODY and DEF. Only the edge belongs in the entity layer.

## The world model

A campaign happens in a world that several campaigns can share. The world's
records (`Polity`, `Office`, `Tenure`, `Person`, `Organisation`, `Relation`,
`WorldEvent`, `Law`) are keyed by world, checked together by `WorldState`;
a `CampaignLayer` holds only what one campaign owns: its player characters,
what its players know, and the encounters waiting for its next session.
Geography lives in kirby-world (`Atlas`, `Locale`); records refer to it by id.
Organisations have their own rank ladders and dated, ranked memberships, so the
world knows which soldier or lieutenant died. The underworld's planned moves are
checked by `validate_step` against the world and the GM's `UnderworldLimits`; a
hit's squad is picked by `select_hit_squad`, and its result becomes deaths, an
event and a grudge through `consequences_of_hit`. Run `examples/a_city_of_rival_families.py`.

## Scheduled history

A world can follow a recorded timeline (a real one, or one the GM wrote) until
the players touch it. A `ScheduledEvent` holds a date, the `Condition`s it
depends on, its effects (`Hit`, `Death`, `Join`, `Leave`, `RankChange`,
`TakeOffice`, `LeaveOffice`, `NewRelation`, `EndRelation`, `SetHead`) and its
citations. `due` lists what has come round; `judge` says whether each event
**happens** exactly as recorded, is **dropped** (with every reason) because the
world has moved on, or **waits** for a session (the GM staged it at the table,
or it depends on an event that is waiting). `changes_of` returns what a
happening event changes, for the caller to apply; the package applies nothing.
Run `examples/a_year_of_history.py`. Design: kirby
`docs/superpowers/specs/2026-11-21-scheduled-history-design.md`.

## The campaign log (`kirby_campaign.campaign_log`)

Spec 2026-11-24 section 4b. The log is a campaign's append-only record of everything that changes a
character, the rules or the table. The events are defined here and a service only stores them (one row per
event, payload = `to_wire`).

- **Events.** Each class declares its `kind` and `format_version`; subclassing `CampaignEvent` registers it
  (a hand-kept table would drift, and a duplicate kind fails at import). `VersionSubmitted`,
  `VersionApproved`, `VersionRejected`, `VersionRegressed`, `XpAwarded`, `XpRefunded`, `Rebased`,
  `ModeSwitched`, `ChangeAppliedNow`, `AiGmActApproved`, `AiGmActRefused`. No defaults: a regression names
  `XpOnRegression.REFUND` or `FORFEIT` every time. `to_wire` / `from_wire(kind, format_version, payload)`
  round-trip them; an unknown kind or version raises naming both.
- **Timing.** `when_it_applies(event, setting)` with `AppliesAt` (`NEXT_SESSION`, `IMMEDIATELY`) returns a
  `Timing` (`AT_ONCE`, `NEXT_SESSION`, `IMMEDIATELY`). Events that change a character or the rules follow the
  setting; records of what happened are `AT_ONCE`. The table is explicit, so an event class without an entry
  fails at import.
- **Who must ask.** `acts_of(event)` returns the `GmAct`s the event records (a refunding regression records
  REGRESS and REFUND_XP); `needs_person(author, acts, policy)` is true only for an `AI_GM` author when any act
  is in the campaign's policy.
- **XP on regression.** `regression_xp(xp=, published_cost=, republished_cost=)` is what a regression does
  with XP once it takes effect (`RegressionXp(refunded, forfeited)`): the published cost (0 when none) less
  the republished one's, refunded or forfeited as the GM said, and only when it is positive.
- **Does an entry take effect now.** `takes_effect(timing, needs_person=, approved=, trigger=)` with
  `Trigger` (`APPENDED`, `SESSION_STARTED`, `APPLY_NOW`, `PERSON_APPROVED`): while a needed approval is
  outstanding nothing makes an entry take effect; a person's approval lifts only that gate, so an approved
  NEXT_SESSION entry still waits for the session; the GM's apply-now overrides the timing. The one pure rule,
  so a service holds none.

## Versions (`kirby_campaign.versions`)

Spec 2026-11-24 section 4. An instance's changes are versions, in djangocms-versioning's states plus one:
`VersionState` `DRAFT`, `PUBLISHED`, `ARCHIVED`, `REJECTED`.

- **Transitions.** `TRANSITIONS` is an explicit table: draft to published (approve) or rejected (reject),
  published to archived (supersede), archived to published (regress). `next_state` refuses every other pair by
  name. `APPROVED_STATES` (published and archived) is derived from the table, and is what a service's CHECK
  and its "approved" reads come from; `is_approved` reads it.
- **Mode.** `InheritanceMode` `LIVE` or `PINNED`; `mode_of(campaign, instance)` is the instance's own mode,
  else the campaign's (COALESCE). `base_version_to_read(mode, latest=, pinned=)` is the base version a read
  uses.
- **Pins.** An instance stores one pin, read whenever its mode is PINNED. `check_pin` says which switches
  state one; `check_rebase` moves a PINNED instance's pin to another version; `check_switch` allows a switch
  to PINNED only at the version the instance reads now (it freezes it) and refuses any other as `UseRebase`:
  a pin moves only by rebase. `check_campaign_switch` refuses a campaign switch to the mode it already has.
  An instance that reads nothing (PINNED with no pin) may be pinned at any stated version.
- **XP.** `xp_spent(blended_cost=, base_cost=)` is a version's cost over its base and may be negative.
  `check_xp(spent=, awarded=, already_spent=, forfeited=)` refuses a draft that spends more than
  `awarded - already_spent - forfeited` (`NotEnoughXp`); the caller passes the draft's cost less the
  published cost as `spent`, so the published cost is not counted twice. A negative `awarded` or
  `already_spent` is accepted (a sell-back); a negative `forfeited` is refused.
  `check_version_xp(version_cost=, published_cost=, awarded=, forfeited=)` composes those arguments from the
  raw numbers (`published_cost` is None when nothing is published), so no caller composes them.
- **Approvable.** `check_approvable(submitted_against=, reads_now=)` refuses (`BaseMoved`) a draft whose
  instance reads another base version than the one it was costed on: never re-aimed, resubmitted.

Both modules are pure: no I/O, no database; the campaign service supplies the numbers and stores the rows.

## The campaign core's rules (0.5.0)

Plan 2b-1 of the kirby-api lift moves the rules the service held into this package, so the service
stores and calls them and decides nothing. Each is pure; the service supplies the facts.

- **`pending`.** What blocks a change while another waits: `PendingEntry`, `blocking_entry`,
  `blocking_campaign_switch` and `what_unblocks` (a person approves or refuses an AI GM's act; any other
  queued change is applied now). `may_submit` says who may file a version (a GM, or an active `PLAYER`
  who owns the character). `check_campaign_pinnable` refuses a campaign switch to PINNED while an
  inheriting instance lacks a pin.
- **`roster`.** An instance is added through the log. `check_may_add`, `check_rosterable` (a player adds
  only a base they own; no duplicate) and `check_add_pin` (stated in a PINNED campaign, refused in a LIVE
  one); `RosterStatus`. `InstanceAdded` carries the base's baseline XP and the pin, so the entry alone is
  what a person approves, and a waiting add blocks a campaign mode switch.
- **`xp_ledger`.** `XpKind`, `kind_of`, `check_award` (a clawback may not take the ledger below zero or
  below what the published version spent; a positive award is never refused) and `bulk_targets` (active
  instances only). `XpAwarded` is format version 2 (a non-zero amount, a nullable `session_id`);
  version 1 is read-only.
- **`campaign_roles`.** `CampaignRole`, `MemberStatus`, `FightPurpose` (`ARENA`, `TEST_FIGHTS`) and
  `may_fight_in`. A purpose names its fixed fields but not a title: whoever provisions a fight campaign
  states its name.
- **Withdraw.** `ChangeWithdrawn`, `may_withdraw` and `NotWithdrawable`: a person withdraws their own
  waiting change.

See the CHANGELOG for the full list. Release: after the plan's whole-branch review, from merged main.

## The campaign documents' rules (0.6.0)

Plan 2b-2 of the kirby-api lift moves the rules for journal entries, items, scenes, sessions, events,
relationships and knowledge tiers here. Each is pure and takes every fact as a required keyword argument;
the service loads the rows and stores the result.

- **New gates.** `GmAct` gains `RENAME_CAMPAIGN`, `ARCHIVE_CAMPAIGN`, `WRITE_BIBLE`, `ADD_MEMBER` and
  `REMOVE_MEMBER`, so an AI GM's rename, archive, bible write and member add or remove can wait for a person.
  Their events are `CampaignRenamed`, `CampaignArchived`, `BibleWritten` (carrying the stated `BibleField`
  changes, so a queued write is applied from the entry), `MemberAdded` and `MemberRemoved`. The settings events
  `AppliesAtSet` and `AiGmApprovalsSet` record no act, and `may_change_settings` refuses an AI GM by name
  (`SettingsArePersons`): a campaign setting is a person's. `CampaignRestored` (an archived campaign made
  active again) records no act either: `may_restore_campaign` refuses an AI GM by name (`RestoreIsPersons`),
  so an AI GM cannot undo an archive a person may have had to approve.
- **New vocabularies.** `Genre`, `MemberStatus.PENDING` (an AI GM's gated add, holding no access) and, for
  the documents, `EntityType`, `JournalKind`, `ItemKind`, `SceneKind`, `EventKind`, `BodyFormat`, `PageType`,
  `SummaryState`, `ShareTier`, `TierSource`, `Confidence`, `LinkType`, `UnlockMethod` and `BlockReason`. The
  service mirrors each as a CHECK generated from the Enum and pins it with a test.
- **`acl`.** `ShareTier` (`NONE`, `LIMITED`, `OBSERVER`, `OWNER`), `resolve_tier` (the GM, the owner, a page
  grant, an entity grant, else none), `can_read`, `can_read_pages` (the pages are the body: OBSERVER up),
  `can_edit`, `project` with `LIMITED_FIELDS` (a LIMITED reader receives the whitelisted fields of the type; a
  type with none raises `NoLimitedView` and never returns everything) and `SHAREABLE`. Every tier gate refuses
  a bare int.
- **`documents`.** `may_create` (a player creates only a player note), `may_publish` (publishing is the GM's),
  `reading_tier` (an active member reads a published entry at OBSERVER at least), `may_read_relationship`
  (the GM, or an active member the edge is shared with), `normalise_tag` (the one form of a tag, a document's
  or a tier's; `BlankTag`) and `RELATABLE`.
- **`sessions`.** `check_move` (summary states move `unstarted`, `draft`, `published`, and `published` back to
  `draft`; `MoveRefused` names both states), `on_end` and `may_read_by_session` (the GM, or an active member
  listed on the session; an event is read through its session, and one with no session is the GM's alone).
- **`investigation`.** `evaluate_unlocks(tiers, unlocked, check)` says which knowledge tiers a roll unlocks
  and which stay blocked, with `BlockReason` values, evaluating in ascending tier number so a prerequisite
  cascades within one call. Beside it `may_read_tier` and `check_prerequisite` (a loop is
  `PrerequisiteCycle`). It rolls no dice and records nothing: who may record a check, and writing the unlock
  rows, are the service's.

The CHANGELOG has each signature. 0.6.0 is merged to main and on PyPI (2026-12-15).

## House rules and name conflicts (0.7.0)

Plan 2b-3 of the kirby-api lift. Merged to main (tag `v0.7.0`) and published 2026-12-16.

- **`bible`.** `HouseRules(build_total, max_active_points_per_power, max_multipower_pool, vpp_allowed,
  prohibitions)`: every field stated, None a rule the bible does not state, numbers whole and 0 or more.
  `Prohibition(kind, xmlid)` with `ProhibitedKind` (`POWER`, `ADVANTAGE`, `LIMITATION`) and an upper-cased
  Hero Designer XMLID. A Variable Power Pool is stated only by `vpp_allowed`: a POWER prohibition of `VPP`
  is refused. `sentences()` gives the stated rules in a fixed order; `to_wire()` / `from_wire()` are exact.
  The bible only states what the campaign rules out: kirby-cost's `CampaignRules.remove` and its
  `Limit.Kind.ACTIVE_POINTS` are what hold a build to it, and nothing wires them to the bible yet (plan
  2b-4). This package does not import kirby-cost.
- **`conflicts`.** `normalize_name`, `match_names(draft, existing) -> NameMatch | None`, `rank(candidates)`
  (best first, one per kind and entity, at most `MAX_CANDIDATES` = 5), `ConflictKind`, `SuggestedAction`,
  `SIMILAR_TEXT` = 0.85 and `MIN_PROSE` = 20. kirby-api's thresholds, moved exactly: equal after normalizing
  is 0.99 and MERGE; a token Jaccard of at least 0.5, or one token set inside the other, is REVIEW. The
  service reads the rows and vectors; every decision is here.
- **`documents.Strictness`** (`strict`, `moderate`, `loose`, `pure_fiction`), the stored vocabulary of
  `real_history_strictness`.
- **`campaign_log`.** `BibleField` loses `SOURCE_DOCUMENTS`; `BibleWritten` is format 2, its house rules a
  `HouseRules`. Format 1 has no reader: the service's migration refuses a stored version-1 entry.

The CHANGELOG has each signature.

## Characters, versions for review and teams (0.8.0)

Plan 2b-4 of the kirby-api lift. Built on the branch `lift/2b4-rules` (head `d1dc4b7`): not reviewed as a
whole, merged, pushed or published. Still no kirby-cost import (`tests/test_independence.py`).

- **`tiers`.** `effective_character(definition, instance)` merges a campaign's instance over its base, the
  same shape as `effective_team`: `CHARACTER_OVERRIDES` (`character_name`, `background`, `personality`,
  `quote`, `tactics`, `appearance`, `notes`) win when stated, None inherits, `""` is honoured; then
  `CHARACTER_STATE` (`current_state`, `current_location`, `status_notes`, `is_active`). No instance answers
  the definition with state None. The current vitals are not character state.
- **`pending`.** Who may act on a version, each taking `is_gm`, `actor_sub` and `submitted_by_sub`:
  `may_approve` and `may_reject` refuse the actor who submitted the version whether or not they hold GM,
  then allow a GM; `may_rebase_draft` and `may_read_version` allow the submitter or a GM.
- **`roster.may_submit_version(*, status)`.** Only an ACTIVE character takes a new version or a re-aimed
  draft.
- **`versions.xp_available(*, published_cost, awarded, forfeited)`.** The XP an instance has to spend now:
  awarded, less the published version's xp_cost, less what regressions forfeited. `check_xp` uses the same
  statement, so the check and the figure agree.
- **`bible.binds(*, is_npc)`.** House rules bind a player character, not a GM's NPC. Nothing calls it yet:
  binding house rules to a version waits for a decision about the campaign's gear economy (kirby tracker,
  "Plan 2b-4").
- **`team.TeamType`** (`HERO`, `VILLAIN`, `AGENCY`, `NEUTRAL`, `OTHER`) replaces the `TEAM_TYPES` tuple;
  `Team.team_type` is a required `TeamType` (breaking: a bare string is refused).
- **`campaign_log`.** `GmAct.ADD_TEAM` and `TeamAdded(instance_id, team_def_id)`, beside `InstanceAdded`, so
  an AI GM's team add can wait for a person; `DraftRebased(instance_id, version_number, from_base_version,
  to_base_version, xp_cost)`, a record with no act, for a draft re-aimed at the base its instance reads now.

The CHANGELOG has each signature.

## Fights: seating, matchmaking, who may do what (0.9.0)

Plan 3 (fights) of the kirby-api lift, Tasks 6 and 8, on the branch `lift/3-fights`: not merged, pushed or
published. The rules the old fight routes held, pure; the campaign service calls them.

- **`seating.check(seats) -> tuple[Refusal, ...]`.** Every refusal a seating earns, each naming its
  combatants: a player character seated to anything but its player (player agency), and the two squad
  limits (a player in a squad; a model-seated squad member in a fight with a player). The squad limits are a
  capability limit of the harness, not a game rule (Q9), and lift when the gap behind them closes. A
  campaign instance that is not active (`InstanceInactive`) or is retired (`InstanceRetired`) is refused a
  seat (plan 3b). `Seat` (its `instance` is the instance's `InstanceStanding`, or None for a base with no
  instance) and kirby-campaign's own `Controller` (`PLAYER`, `GM`, `MODEL`, `EV`).
- **`seating.character_player(...)`, `seating.may_seat_as_player(...)` (0.12.0).** Whose choice a campaign character is
  (its owner's, or the GM's while they control it), and who may seat somebody to it: in a story campaign the GM, or its own
  player; in a fight campaign anybody.
- **`fight_setups.SETUPS`** (0.11.0): named setups for a random fight (Quick brawl, Long war, First blood). Each `FightSetup`
  states every term but the seed and the campaign; it is used only when somebody picks it, so it is not a default.
- **`matchmaking.pick(pool, *, count, rng, bands, fewest, most)` and `matchmaking.by_names(pool, *, names,
  fewest, most)`.** Point parity over a pool of `Candidate`s the caller built: a random anchor, the band
  widened band by band until enough fit, or `RosterUnavailable`. Bands and bounds are stated on every call.
- **`fights.declare_refusal`, `fights.may_watch`, `fights.may_read_decisions`.** Why a declaration for a
  combatant is refused (`DeclareRefusal.NOT_YOURS`, then `A_SEAT_ANSWERS`), or None: its player, or the GM,
  and only for a player's combatant; operators count as the GM, who may watch (Q10: a story
  campaign's GM, operators and active members; a fight campaign's, whoever `may_fight_in` admits), and who
  may read the seats' decisions (Q7: the GM and operators).
- **`fights.may_advance`, `fights.may_read_orders`** (plan 3b). Who may step or run a fight (its creator, the
  GM, an operator; the creator only while still admitted to the campaign) and who may read a fighter's
  standing orders (the GM and operators, and the fighter's own player: never an opponent's).
- **`GmAct.SET_FIGHT_TERMS` and `FightTermsSet(gear_economy, doubling)`.** A campaign's part of every fight's
  terms (its gear economy and the GM's doubling ruling, plan 3 Q5), stated whole and logged as a GM act an
  AI GM's policy can hold for a person. The two types are kirby-combat's re-exports of kirby-cost's
  `GearEconomy` and `Doubling`, so this package gains no dependency.

## A note on content

The **shape** here is publishable. The **teams** are not.

Team exists as a first-class entity because villain teams do: the corpus
sources are CV1–CV3 (Champions Villains Volumes 1–3, with **CV2 a volume
dedicated to villain teams**) and Old School Enemies, and a team entry in
those books *is* the book's prose. All of it is paid Hero Games material —
local by default, published never. Every fixture and example in this
repository uses an **invented** team for that reason.

## Naming

`Team.tactics` is a paragraph about how a team fights. `kirby_combat.tactics`
is the doctrine catalogue that decides a combatant's action this Phase. They
are unrelated; this package holds neither.

## Licence

PolyForm Noncommercial License 1.0.0. For personal, non-commercial use.
Not affiliated with or endorsed by Hero Games.
