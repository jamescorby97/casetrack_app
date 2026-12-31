"""Fill one adviser's account on the LOCAL STACK with fake clients and cases.

For trying the app with realistic data: about 20 clients and their cases, at
every stage, with backdated stage history, notes and proc fees. Sign up on the
stack first (https://localhost:8443/signup), then from the repo root:

    docker compose -f compose.local.yml run --rm -T api python -m app.scripts.fake_data you@example.com

Runs only where CASETRACK_FAKE_DATA=allowed, which only compose.local.yml
sets: never against the dev database or Azure. Fills an empty account only
(nothing can be deleted, so to start again wipe the stack: `down -v`).

Everything goes through the real service functions, as if the adviser had
clicked through the app: every business rule, row-level security, stage
history and audit entry applies. Dates are backdated by passing a past `now`.
The same seed gives the same data (relative to the day it's run).

FAKE DATA ONLY: made-up households, @example.com emails, phone numbers from
Ofcom's range kept for TV and film (07700 900xxx) and invented lenders.
"""

import argparse
import os
import random
import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta

from sqlalchemy.orm import Session, sessionmaker

from app.core.clock import UK, uk_date, utcnow
from app.core.database import get_session_factory
from app.modules.cases import service as cases
from app.modules.cases.models import MortgageType, NotProceedingReason, Stage
from app.modules.cases.schemas import CaseCreate
from app.modules.clients import service as clients
from app.modules.clients.schemas import Applicant, ClientCreate
from app.modules.identity import service as identity
from app.modules.identity.service import SessionContext

ALLOW_VARIABLE = "CASETRACK_FAKE_DATA"
ALLOW_VALUE = "allowed"
SEED = 2027

# --- How much data, and what mix. Change these to taste. ---

# Active cases, one per stage listed (13), each given one of these next
# contact dates (days from today; None = no date): 4 overdue, 2 due today,
# 2 with no date and 5 later.
ACTIVE_STAGES = [
    Stage.NEW_LEAD,
    Stage.NEW_LEAD,
    Stage.MEETING_COMPLETED,
    Stage.MEETING_COMPLETED,
    Stage.DOCS_OUTSTANDING,
    Stage.DOCS_OUTSTANDING,
    Stage.FACT_FIND,
    Stage.RECOMMENDATION,
    Stage.RECOMMENDATION,
    Stage.APPLICATION,
    Stage.APPLICATION,
    Stage.OFFERED,
    Stage.OFFERED,
]
NEXT_CONTACT_DAYS: list[int | None] = [-9, -4, -2, -1, 0, 0, None, None, 1, 3, 5, 8, 14]
# Completed cases. The first RETURNING of them belong to clients who came
# back later for a new case (e.g. a remortgage when their fixed rate ends).
COMPLETED = 7
RETURNING = 4
# Cases that fell through: where they stopped, and why.
NOT_PROCEEDING = [
    (Stage.MEETING_COMPLETED, NotProceedingReason.OTHER),
    (Stage.DOCS_OUTSTANDING, NotProceedingReason.WITHDRAWN),
    (Stage.RECOMMENDATION, NotProceedingReason.WENT_ELSEWHERE),
    (Stage.APPLICATION, NotProceedingReason.DECLINED),
]
# 3 + 4 completed, 13 active (4 of them returning clients), 4 not proceeding:
# 20 clients, 24 cases.

# --- Made-up words to build them from. ---

FIRST_NAMES = [
    "Olivia", "Amelia", "Isla", "Ava", "Freya", "Grace", "Sophie", "Ella",
    "Priya", "Aisha", "Hannah", "Megan", "Oliver", "George", "Harry", "Noah",
    "Jack", "Leo", "Arthur", "Oscar", "Rohan", "Callum", "Daniel", "Tom",
]  # fmt: skip
LAST_NAMES = [
    "Ashby", "Brennan", "Carver", "Dalton", "Ellison", "Fairley", "Garside",
    "Hartley", "Ingram", "Jarvis", "Kendrick", "Lomax", "Marsden", "Nolan",
    "Oakley", "Pennington", "Quinlan", "Radcliffe", "Sheldon", "Thorne",
    "Underwood", "Varley", "Whitlock", "Yardley",
]  # fmt: skip
LENDERS = [
    "Harbour Bank", "Northgate Building Society", "Fenwick & Hale",
    "Meridian Home Loans", "Lowfield Building Society", "Crescent Bank",
    "Thistle Mortgages", "Albion Mutual",
]  # fmt: skip
STAGE_NOTES = {
    Stage.NEW_LEAD: [
        "Enquiry from the website. Prefers a call after 5pm.",
        "Referred by an existing client.",
        "Estate agent referral. Offer accepted on a property.",
    ],
    Stage.MEETING_COMPLETED: [
        "First meeting done. Sent the document checklist.",
        "Met on Teams. Clear on budget and timescales.",
    ],
    Stage.DOCS_OUTSTANDING: [
        "Chased for three months' payslips and bank statements.",
        "Still waiting on proof of deposit.",
        "ID received. Bank statements still to come.",
    ],
    Stage.FACT_FIND: [
        "Fact find completed in Finplan.",
        "Income and outgoings confirmed.",
    ],
    Stage.RECOMMENDATION: [
        "Recommendation sent. Prefers a two-year fix.",
        "Talked through a five-year fix against a tracker.",
    ],
    Stage.APPLICATION: [
        "Full application submitted.",
        "Lender asked for another payslip. Sent.",
    ],
    Stage.OFFERED: [
        "Mortgage offer received and sent to the solicitor.",
        "Offer issued. Valid for six months.",
    ],
    Stage.COMPLETE: [
        "Completed. Review before the fixed rate ends.",
        "Completed. Client happy, may refer a friend.",
    ],
}
BACK_A_STEP_NOTE = "Back a step: more information needed from the client."
NOT_PROCEEDING_NOTES = {
    NotProceedingReason.WITHDRAWN: "Client has decided not to move this year.",
    NotProceedingReason.DECLINED: "Declined by the lender after underwriting.",
    NotProceedingReason.WENT_ELSEWHERE: "Went direct to their own bank.",
    NotProceedingReason.OTHER: "Sale fell through. Will call when they find another place.",
}
# Proc fee as basis points of the loan (35 = 0.35%).
PROC_FEE_BASIS_POINTS = [30, 35, 38, 40, 45]
STAGE_ORDER = list(Stage)


# --- The plan: what to create, worked out in memory (no database). ---


@dataclass(frozen=True)
class FakeNote:
    at: datetime
    body: str


@dataclass(frozen=True)
class FakeCase:
    created_at: datetime
    details: CaseCreate
    moves: tuple[tuple[datetime, Stage], ...]  # after new lead, oldest first
    actual_fee: tuple[datetime, int] | None  # complete cases only
    not_proceeding: tuple[datetime, NotProceedingReason] | None
    notes: tuple[FakeNote, ...]

    @property
    def stage(self) -> Stage:
        return self.moves[-1][1] if self.moves else Stage.NEW_LEAD


@dataclass(frozen=True)
class FakeClient:
    created_at: datetime
    details: ClientCreate
    cases: tuple[FakeCase, ...]


def make_plan(now: datetime, seed: int = SEED) -> list[FakeClient]:
    """The fake clients and cases, every event dated at least a day before `now`."""
    rng = random.Random(seed)
    today = uk_date(now)
    contacts = NEXT_CONTACT_DAYS.copy()
    rng.shuffle(contacts)
    last_names = rng.sample(LAST_NAMES, k=20)
    references = rng.sample(range(1000, 10_000), k=20)
    phones = rng.sample(range(1000), k=40)

    # Each household's cases, oldest first.
    households: list[list[FakeCase]] = []
    active = list(zip(ACTIVE_STAGES, contacts, strict=True))
    for i in range(COMPLETED):
        if i < RETURNING:
            first = _completed(rng, today, started_days_ago=rng.randint(450, 720))
            stage, contact = active.pop()
            later = _active(rng, today, stage, contact, returning_from=first)
            households.append([first, later])
        else:
            households.append([_completed(rng, today, rng.randint(60, 330))])
    for stage, contact in active:
        households.append([_active(rng, today, stage, contact)])
    for stage, reason in NOT_PROCEEDING:
        households.append([_not_proceeding(rng, today, stage, reason)])
    rng.shuffle(households)

    plan = []
    for n, household in enumerate(households):
        latest_stage = household[-1].stage
        # A brand-new lead may not be in Finplan yet, so may have no reference.
        has_reference = latest_stage != Stage.NEW_LEAD or rng.random() < 0.5
        applicant = _applicant(rng, last_names[n], phones[2 * n])
        partner = None
        if rng.random() < 0.4:
            surname = last_names[n] if rng.random() < 0.6 else rng.choice(LAST_NAMES)
            partner = _applicant(rng, surname, phones[2 * n + 1], applicant.first_name)
        details = ClientCreate(
            client_reference=f"CLA00{references[n]}" if has_reference else None,
            first_applicant=applicant,
            second_applicant=partner,
        )
        plan.append(
            FakeClient(
                created_at=household[0].created_at,
                details=details,
                cases=tuple(household),
            )
        )
    return plan


def _applicant(
    rng: random.Random, last_name: str, phone: int, not_named: str = ""
) -> Applicant:
    first_name = rng.choice([name for name in FIRST_NAMES if name != not_named])
    return Applicant(
        first_name=first_name,
        last_name=last_name,
        email=f"{first_name}.{last_name}@example.com".lower(),
        phone=f"07700 900{phone:03d}" if rng.random() < 0.9 else None,
    )


def _moment(rng: random.Random, today: date, days_ago: int) -> datetime:
    """A time in UK working hours, `days_ago` days before today (UTC, as stored)."""
    when = time(rng.randint(9, 17), rng.choice([0, 15, 30, 45]))
    return datetime.combine(today - timedelta(days=days_ago), when, UK).astimezone(UTC)


def _path(rng: random.Random, target: Stage) -> list[Stage]:
    """The stages a case moves through after new lead to reach `target`.
    Sometimes one is skipped, sometimes the case goes back a step and on again."""
    path = STAGE_ORDER[1 : STAGE_ORDER.index(target) + 1]
    if len(path) >= 3 and rng.random() < 0.25:
        del path[rng.randrange(len(path) - 1)]  # skip one, never the last
    if len(path) >= 3 and rng.random() < 0.2:
        i = rng.randrange(1, len(path) - 1)
        path[i + 1 : i + 1] = [path[i - 1], path[i]]  # back a step, then on
    return path


def _amounts(rng: random.Random, mortgage_type: MortgageType) -> tuple[int, int, int]:
    """Loan, property value and expected proc fee, in pence."""
    value = rng.randrange(150_000, 650_001, 5_000)
    if mortgage_type == MortgageType.FURTHER_ADVANCE:
        loan = rng.randrange(15_000, 80_001, 1_000)
    else:
        low, high = {
            MortgageType.FTB: (85, 95),
            MortgageType.HOME_MOVER: (60, 85),
            MortgageType.REMORTGAGE: (40, 75),
            MortgageType.BTL_PURCHASE: (55, 75),
            MortgageType.BTL_REMORTGAGE: (55, 75),
        }[mortgage_type]
        loan = value * rng.randint(low, high) // 100 // 500 * 500
    fee = loan * 100 * rng.choice(PROC_FEE_BASIS_POINTS) // 10_000
    return loan * 100, value * 100, fee


def _case(
    rng: random.Random,
    today: date,
    *,
    mortgage_type: MortgageType,
    target: Stage,
    started_days_ago: int,
    last_move_days_ago: int,
    next_contact: int | None,
    not_proceeding: NotProceedingReason | None = None,
) -> FakeCase:
    path = _path(rng, target)
    last_move_days_ago = max(1, last_move_days_ago)  # never today or later
    # One distinct day per move (and for falling through), oldest first.
    days_needed = len(path) + (1 if not_proceeding else 0)
    started_days_ago = max(started_days_ago, last_move_days_ago + days_needed)
    days = sorted(
        rng.sample(range(last_move_days_ago, started_days_ago), k=days_needed),
        reverse=True,
    )
    created_at = _moment(rng, today, started_days_ago)
    moves = tuple(
        (_moment(rng, today, d), stage) for d, stage in zip(days, path, strict=False)
    )

    notes = []
    if rng.random() < 0.7:
        notes.append(
            _note_after(rng, created_at, rng.choice(STAGE_NOTES[Stage.NEW_LEAD]))
        )
    previous = Stage.NEW_LEAD
    for at, stage in moves:
        went_back = STAGE_ORDER.index(stage) < STAGE_ORDER.index(previous)
        if went_back:
            notes.append(_note_after(rng, at, BACK_A_STEP_NOTE))
        elif rng.random() < 0.6:
            notes.append(_note_after(rng, at, rng.choice(STAGE_NOTES[stage])))
        previous = stage

    # Early leads often have no figures or lender yet.
    known = (
        target not in (Stage.NEW_LEAD, Stage.MEETING_COMPLETED) or rng.random() < 0.4
    )
    loan, value, fee = _amounts(rng, mortgage_type)
    has_lender = STAGE_ORDER.index(target) >= STAGE_ORDER.index(Stage.RECOMMENDATION)
    details = CaseCreate(
        mortgage_type=mortgage_type,
        lender=rng.choice(LENDERS) if has_lender else None,
        loan_amount_pence=loan if known else None,
        property_value_pence=value if known else None,
        expected_proc_fee_pence=fee if known else None,
        next_contact_date=(
            today + timedelta(days=next_contact) if next_contact is not None else None
        ),
    )

    actual_fee = None
    if target == Stage.COMPLETE:
        # Usually as expected; sometimes the lender pays a little more or less.
        actual = fee if rng.random() < 0.7 else fee * rng.choice([90, 95, 105]) // 100
        actual_fee = (moves[-1][0] + timedelta(hours=1), actual)

    fell_through = None
    if not_proceeding:
        at = _moment(rng, today, days[-1])
        fell_through = (at, not_proceeding)
        notes.append(_note_after(rng, at, NOT_PROCEEDING_NOTES[not_proceeding]))

    return FakeCase(
        created_at=created_at,
        details=details,
        moves=moves,
        actual_fee=actual_fee,
        not_proceeding=fell_through,
        notes=tuple(notes),
    )


def _note_after(rng: random.Random, at: datetime, body: str) -> FakeNote:
    return FakeNote(at=at + timedelta(minutes=rng.randint(5, 50)), body=body)


def _any_type(rng: random.Random) -> MortgageType:
    return rng.choices(list(MortgageType), weights=[3, 3, 3, 1, 1, 1])[0]


def _completed(rng: random.Random, today: date, started_days_ago: int) -> FakeCase:
    return _case(
        rng,
        today,
        mortgage_type=_any_type(rng),
        target=Stage.COMPLETE,
        started_days_ago=started_days_ago,
        last_move_days_ago=started_days_ago - rng.randint(45, 110),
        next_contact=None,
    )


def _active(
    rng: random.Random,
    today: date,
    stage: Stage,
    next_contact: int | None,
    returning_from: FakeCase | None = None,
) -> FakeCase:
    if returning_from is None:
        mortgage_type = _any_type(rng)
    elif returning_from.details.mortgage_type in (
        MortgageType.BTL_PURCHASE,
        MortgageType.BTL_REMORTGAGE,
    ):
        mortgage_type = MortgageType.BTL_REMORTGAGE
    else:
        mortgage_type = rng.choice(
            [MortgageType.REMORTGAGE, MortgageType.FURTHER_ADVANCE]
        )
    depth = STAGE_ORDER.index(stage)
    return _case(
        rng,
        today,
        mortgage_type=mortgage_type,
        target=stage,
        started_days_ago=2 + depth * rng.randint(5, 12),
        last_move_days_ago=1,
        next_contact=next_contact,
    )


def _not_proceeding(
    rng: random.Random, today: date, stage: Stage, reason: NotProceedingReason
) -> FakeCase:
    started_days_ago = rng.randint(30, 200)
    return _case(
        rng,
        today,
        mortgage_type=_any_type(rng),
        target=stage,
        started_days_ago=started_days_ago,
        last_move_days_ago=started_days_ago - rng.randint(10, 25),
        next_contact=None,
        not_proceeding=reason,
    )


# --- Putting the plan into the database, through the real services. ---


def fill_account(db: Session, user: SessionContext, plan: list[FakeClient]) -> None:
    for fake_client in plan:
        client = clients.create_client(
            db,
            user=user,
            columns=fake_client.details.to_columns(),
            now=fake_client.created_at,
        )
        for fake_case in fake_client.cases:
            _fill_case(db, user, client.id, fake_case)


# One thing that happens to a case: a stage move, the actual proc fee (pence),
# falling through, or a note.
Event = Stage | int | NotProceedingReason | FakeNote


def _fill_case(
    db: Session, user: SessionContext, client_id: uuid.UUID, fake: FakeCase
) -> None:
    case = cases.create_case(
        db,
        user=user,
        client_id=client_id,
        columns=fake.details.to_columns(),
        now=fake.created_at,
    )
    # Everything that happened to the case, replayed in time order.
    events: list[tuple[datetime, Event]] = list(fake.moves)
    if fake.actual_fee:
        events.append(fake.actual_fee)
    if fake.not_proceeding:
        events.append(fake.not_proceeding)
    events += [(note.at, note) for note in fake.notes]
    for at, event in sorted(events, key=lambda e: e[0]):
        if isinstance(event, Stage):
            cases.change_stage(db, user=user, case_id=case.id, stage=event, now=at)
        elif isinstance(event, NotProceedingReason):
            cases.mark_not_proceeding(
                db, user=user, case_id=case.id, reason=event, now=at
            )
        elif isinstance(event, FakeNote):
            cases.add_note(db, user=user, case_id=case.id, body=event.body, now=at)
        else:
            cases.update_case(
                db,
                user=user,
                case_id=case.id,
                changes={"actual_proc_fee_pence": event},
                now=at,
            )


def main(
    argv: list[str] | None = None,
    session_factory: sessionmaker[Session] | None = None,  # tests pass their own
    environ: Mapping[str, str] | None = None,  # tests pass their own
    now: datetime | None = None,
) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("email", help="the login email of the account to fill")
    args = parser.parse_args(argv)

    if (os.environ if environ is None else environ).get(ALLOW_VARIABLE) != ALLOW_VALUE:
        print(
            "Fake data only goes into the local stack (compose.local.yml), "
            f"which sets {ALLOW_VARIABLE}={ALLOW_VALUE}. Nothing changed."
        )
        return 1

    now = now or utcnow()
    with (session_factory or get_session_factory()).begin() as db:
        user = identity.act_as_adviser(db, email=args.email)
        if user is None:
            print(
                "No adviser with that email. Sign up on the stack first. Nothing changed."
            )
            return 1
        if clients.list_clients(db, user=user, now=now):
            print(
                "This account already has clients, and fake data only goes into "
                "an empty one. To start again, wipe the stack "
                "(docker compose -f compose.local.yml down -v), start it, sign up "
                "and run this again. Nothing changed."
            )
            return 1
        plan = make_plan(now)
        fill_account(db, user, plan)
        case_count = sum(len(c.cases) for c in plan)
        # IDs and counts only, never personal details, in anything that might be logged.
        print(
            f"Added {len(plan)} fake clients and {case_count} cases "
            f"for adviser {user.adviser_id}."
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
