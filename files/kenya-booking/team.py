"""Named back-office accounts, a step below the main admin key.

The key in ``ADMIN_KEY`` is the owner: full access, and the only way to create
or change these accounts. Everybody else who needs the booking list gets a
named account here — an email, a password hashed by Werkzeug, and a permission
level that is deliberately narrower than the owner's:

``staff``
    Work the booking list, write status notes and follow-ups, look at photos and
    outdated images. No prices, payments or receipts: the money columns are
    simply not sent to them. Cannot change anything on the public site or
    delete files.

``manager``
    Everything staff can do, plus posting and removing gallery photos, seeing
    every payment, and deciding what happened to a money difference.

There is a third level, ``owner``, for the business owner's own named sign-in: it
holds everything the main admin key does, including managing accounts, the
sign-in and activity report, and deleting images for good. Staff and managers
cannot do any of those.

The job decides the rest. Most jobs add nothing — a driver, a guide or the
reservations desk works from the booking details and the briefings, and never
sees what a guest paid. The one exception is the accounts desk, whose job adds
access to money whatever level it signs in at. So money is visible to the owner,
to managers, and to the accounts desk, and to nobody else. Passwords are
hashed with Werkzeug's default (scrypt), never stored or logged in the clear, and
an account that is switched off is refused at the next request even if the
browser still holds a session cookie.
"""

from __future__ import annotations

import hmac
import re

from werkzeug.security import check_password_hash, generate_password_hash

# Permission level -> the label shown to the team.
LEVELS = {"staff": "Staff", "manager": "Manager", "owner": "Owner"}

# What the person actually does on a trip, which decides the briefing they get:
# the crew on the road are emailed the day, the departure time and the route;
# the desks that buy beds are emailed the room, the party and the nights. The
# list is the roster a tour and travel desk actually runs, so the owner picks a
# job rather than a free-text title. This is separate from the permission level
# — a driver signs in at the staff level, not above it.
JOB_ROLES = {
    "office": "Office & bookings",
    "reservations": "Reservations & sales",
    "ticketing": "Ticketing & accommodation",
    "operations": "Operations & fleet",
    "driver": "Driver",
    "guide": "Tour guide",
    "airport": "Airport meet & greet",
    "accounts": "Accounts & payments",
}

# The briefing each job is sent on a booking. "driver" is the day, the
# departure time, the meeting point and the route; "ticketing" is the rooms,
# the party and the nights to book; None means the person works off the booking
# list and is never emailed a crew briefing.
JOB_BRIEFINGS = {
    "office": None,
    "reservations": "ticketing",
    "ticketing": "ticketing",
    "operations": "driver",
    "driver": "driver",
    "guide": "driver",
    "airport": "driver",
    "accounts": None,
}

# One line per job in the owner's own words, shown next to the picker so the
# right role is obvious before the account is created.
JOB_NOTES = {
    "office": "Answers the phone and runs the booking list. Listed as the office contact on crew briefings.",
    "reservations": "Sells trips and books beds, park fees and suppliers. Gets the ticketing & accommodation briefing.",
    "ticketing": "Buys the beds, park fees and supplier confirmations. Gets the ticketing & accommodation briefing.",
    "operations": "Runs the fleet and the crew's day. Gets the day, departure time, meeting point and route.",
    "driver": "Drives the guest. Gets the day, departure time, meeting point and route.",
    "guide": "Guides the trip. Gets the day, meeting point, travellers and the route programme.",
    "airport": "Meets the guest on arrival. Gets the day, meeting point and transfer plan.",
    "accounts": "Watches payments, refunds and supplier bills. No crew briefing.",
}

# Who appears in each picker on the "Brief the crew" screen.
DRIVER_BRIEF_ROLES = frozenset(
    role for role, briefing in JOB_BRIEFINGS.items() if briefing == "driver"
)
TICKETING_BRIEF_ROLES = frozenset(
    role for role, briefing in JOB_BRIEFINGS.items() if briefing == "ticketing"
)
OFFICE_ROLES = frozenset({"office", "accounts"})

# What each permission level may do on its own, before the job adds to it.
# The owner holds everything, including the account list and the sign-in
# report. A manager runs the day and may see and settle money. Plain staff
# work the booking list and the photos: no prices, no receipts.
LEVEL_CAPABILITIES = {
    "owner": frozenset(
        {
            "bookings.view",
            "bookings.update",
            "money.view",
            "money.resolve",
            "photos.view",
            "photos.change",
            "images.view",
            "images.purge",
            "team.manage",
            "team.activity",
            "leave.manage",
        }
    ),
    "manager": frozenset(
        {
            "bookings.view",
            "bookings.update",
            "money.view",
            "money.resolve",
            "photos.view",
            "photos.change",
            "images.view",
            "leave.manage",
        }
    ),
    "staff": frozenset(
        {
            "bookings.view",
            "bookings.update",
            "photos.view",
            "images.view",
        }
    ),
}

# What the job adds on top of the level. Only the accounts desk is here: it
# looks after payments, refunds and supplier bills, so it sees and settles
# money whatever level it is signed in at. Every other job works without
# prices at all — the booking list simply leaves the money columns out.
JOB_CAPABILITIES = {
    "accounts": frozenset({"money.view", "money.resolve"}),
}

# The crew on the road only ever need to ring the guest: a driver, a guide and
# the airport desk get the phone number and never the email address, either in
# the booking list or in their briefing. Everybody else keeps both.
PHONE_ONLY_ROLES = frozenset({"driver", "guide", "airport"})


# One plain line per job about money, shown next to the picker so the owner
# knows what each person will and will not see before the account is made.
JOB_ACCESS = {
    "office": "No prices, payments or receipts — booking details only.",
    "reservations": "No prices, payments or receipts — booking details and supplier contacts.",
    "ticketing": "No prices, payments or receipts — booking details, rooms and supplier contacts.",
    "operations": "No prices, payments or receipts — days, routes and crew briefings only.",
    "driver": "No prices, payments or receipts — the day, the route and the guest's phone number, never their email.",
    "guide": "No prices, payments or receipts — the day, the route and the guest's phone number, never their email.",
    "airport": "No prices, payments or receipts — the arrival, the transfer and the guest's phone number, never their email.",
    "accounts": "Sees every payment, receipt and money difference, and decides what a shortfall was.",
}

MIN_PASSWORD = 10

# The sign-in page finds the account from the password alone, so no two active
# accounts may share one.
DUPLICATE_PASSWORD = (
    "Another account already signs in with that password. Use a different one — "
    "the sign-in page tells the accounts apart by password, so two of them "
    "sharing one would sign in as the same person."
)

# Passwords the site itself answers to (the owner's access key), handed over by
# the app at start-up. An account using one would sign in as the owner, not as
# whoever it was meant for.
RESERVED_PASSWORD = (
    "That is the owner's access key. An account using it would sign in as the "
    "owner, so choose a different password."
)

_reserved: tuple[str, ...] = ()


def reserve_passwords(*passwords) -> None:
    """Password(s) already spoken for by the site — the owner's access key."""
    global _reserved
    _reserved = tuple(p for p in passwords if p)


def password_reserved(password) -> bool:
    """Whether this is one of the site's own passwords."""
    password = password or ""
    return bool(password) and any(
        hmac.compare_digest(password, held) for held in _reserved
    )

# A run of wrong passwords rests the account for a while, so nobody can sit at
# the sign-in page guessing. Counted in the database (team_login_attempt), not
# in memory, so restarting the site does not hand a guesser a fresh set of tries.
MAX_SIGN_IN_FAILURES = 5
SIGN_IN_LOCK_MINUTES = 15

EMAIL_RE = re.compile(r"^[^@\s,;<>\"']+@[^@\s,;<>\"']+\.[A-Za-z]{2,}$")


def tidy_email(raw) -> str:
    """Tidy an address the way people actually type or paste it.

    Phones add a space after the @, contacts paste "Name <a@b.co.ke>" or a
    mailto: link, and a full stop often trails the end. None of that is a
    mistake worth refusing the address over.
    """
    text = (raw or "").replace("\u00a0", " ")
    if text.lower().startswith("mailto:"):
        text = text[7:]
    # Wrapping brackets/quotes and anything after the address inside them.
    wrapped = re.match(r"^[^<]*<([^<>]+)>", text)
    if wrapped:
        text = wrapped.group(1)
    return re.sub(r"\s+", "", text).strip("\"'`,;:.")


def email_problem(email) -> str | None:
    """Why this address cannot be used, or None when it is fine."""
    if not EMAIL_RE.match(email or "") or ".." in (email or ""):
        return (
            "That email needs an @ and a dot in the domain, like "
            "wanjiru@xpresstours.co.ke."
        )
    return None

_SELECT = """
SELECT id::text AS id,
       email::text AS email,
       full_name,
       permission_level,
       job_role,
       phone,
       is_active,
       to_char(created_at AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI') AS created_at,
       to_char(last_login_at AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI') AS last_login_at
  FROM team_user
"""

_SELECT_WITH_PASSWORD = """
SELECT id::text AS id,
       email::text AS email,
       full_name,
       permission_level,
       job_role,
       is_active,
       password_hash
  FROM team_user
"""


class TeamError(ValueError):
    """Something the owner can fix, with a message they can act on."""


def permissions(level: str, role: str | None = None) -> frozenset:
    """What this person may do: their level, plus whatever their job adds."""
    return LEVEL_CAPABILITIES.get(level, frozenset()) | JOB_CAPABILITIES.get(
        role, frozenset()
    )


def role_problem(role) -> str | None:
    """The reason this job title cannot be used, or None if it is one of ours."""
    if role not in JOB_ROLES:
        return "Choose the job: " + ", ".join(JOB_ROLES.values()) + "."
    return None


def clean_email(email) -> str:
    return tidy_email(email).lower()


def clean_phone(phone) -> str:
    """A phone number as the team types it: +254 793 847 917."""
    return " ".join(str(phone or "").split())


def phone_problem(phone) -> str | None:
    """The reason a number cannot be used, or None (empty is allowed)."""
    phone = clean_phone(phone)
    if not phone:
        return None
    if len(re.sub(r"\D", "", phone)) < 9:
        return (
            "That phone number looks too short — give it in full, with the "
            "country code, so a guest can ring it from abroad."
        )
    return None


def name_problem(full_name) -> str | None:
    """The reason a display name cannot be used, or None if it is fine."""
    name = " ".join(str(full_name or "").split())
    if len(name) < 2:
        return "Give the account a name the team will recognise."
    if len(name) > 80:
        return "That name is too long — keep it under 80 characters."
    return None


def password_problem(password) -> str | None:
    """The reason a password cannot be used, or None if it is fine."""
    if len(password or "") < MIN_PASSWORD:
        return (
            f"Use at least {MIN_PASSWORD} characters — this account can see "
            "guests' names, phone numbers and what they paid."
        )
    return None


def users(conn) -> list[dict]:
    """Every account, active ones first."""
    return conn.execute(
        _SELECT + " ORDER BY is_active DESC, full_name, email"
    ).fetchall()


def by_id(conn, user_id: str) -> dict | None:
    """One account by id, including its password hash, or None."""
    try:
        return conn.execute(
            _SELECT_WITH_PASSWORD + " WHERE id = %s::uuid", (user_id,)
        ).fetchone()
    except Exception:  # not a uuid, or the row is gone
        return None


def by_email(conn, email: str) -> dict | None:
    return conn.execute(
        _SELECT + " WHERE email = %s", (clean_email(email),)
    ).fetchone()


def create(
    conn,
    *,
    email,
    full_name,
    password,
    level: str = "staff",
    role: str = "office",
    phone=None,
) -> dict:
    """Add an account. Raises ``TeamError`` with a message for the owner."""
    email = clean_email(email)
    full_name = (full_name or "").strip()
    level = (level or "staff").strip().lower()
    role = (role or "office").strip().lower()

    problem = email_problem(email)
    if problem:
        raise TeamError(problem)
    if not full_name:
        raise TeamError("Give the account a name the team will recognise.")
    if level not in LEVELS:
        raise TeamError("Choose Staff, Manager or Owner.")
    problem = role_problem(role)
    if problem:
        raise TeamError(problem)
    phone = clean_phone(phone)
    problem = phone_problem(phone)
    if problem:
        raise TeamError(problem)
    problem = password_problem(password)
    if problem:
        raise TeamError(problem)
    if by_email(conn, email) is not None:
        raise TeamError("Somebody already signs in with that email.")
    if password_taken(conn, password):
        raise TeamError(DUPLICATE_PASSWORD)
    if password_reserved(password):
        raise TeamError(RESERVED_PASSWORD)

    return conn.execute(
        """
        INSERT INTO team_user (
            email, full_name, password_hash, permission_level, job_role, phone
        ) VALUES (%s, %s, %s, %s, %s, %s)
        RETURNING id::text AS id, email::text AS email, full_name, permission_level,
                  job_role, phone
        """,
        (email, full_name, generate_password_hash(password), level, role, phone or None),
    ).fetchone()


def authenticate(conn, email: str, password: str) -> dict | None:
    """The account for these credentials, or None.

    A switched-off account is refused even when the password is right. On
    success the sign-in time is recorded (the caller commits).
    """
    row = conn.execute(
        _SELECT + " WHERE email = %s", (clean_email(email),)
    ).fetchone()
    if row is None:
        return None
    hashed = conn.execute(
        "SELECT password_hash FROM team_user WHERE id = %s::uuid", (row["id"],)
    ).fetchone()
    if not hashed or not hashed["password_hash"]:
        return None
    if not check_password_hash(hashed["password_hash"], password or ""):
        return None
    if not row["is_active"]:
        return None
    conn.execute(
        "UPDATE team_user SET last_login_at = now() WHERE id = %s::uuid", (row["id"],)
    )
    return row


def password_taken(conn, password, *, except_id=None) -> bool:
    """Whether another active account already signs in with this password.

    The sign-in page finds the account from the password alone, so two people
    sharing one would leave the second unreachable and both of them signing in
    as whoever was created first. Paused accounts are skipped: they cannot sign
    in, so their password is free to use again.
    """
    password = password or ""
    if not password:
        return False
    rows = conn.execute(
        "SELECT id::text AS id, password_hash FROM team_user "
        "WHERE is_active AND password_hash IS NOT NULL"
    ).fetchall()
    me = str(except_id or "").strip()
    for row in rows:
        if me and str(row["id"]) == me:
            continue
        if check_password_hash(row["password_hash"], password):
            return True
    return False


def by_password(conn, password: str) -> dict | None:
    """The active account this password belongs to, or None.

    The sign-in page has a single box and never asks for an email, so the
    password itself has to find its own account. Active accounts are few, and
    each hash is checked in turn; a switched-off account is skipped, so pausing
    someone also stops their password opening the door. Duplicates are refused
    when a password is saved, so a match is the only account with that password.
    On a match the sign-in time is recorded (the caller commits).
    """
    password = password or ""
    if not password:
        return None
    rows = conn.execute(
        _SELECT_WITH_PASSWORD + " WHERE is_active ORDER BY created_at"
    ).fetchall()
    for row in rows:
        hashed = row["password_hash"]
        if hashed and check_password_hash(hashed, password):
            conn.execute(
                "UPDATE team_user SET last_login_at = now() WHERE id = %s::uuid",
                (row["id"],),
            )
            return row
    return None


def lock_minutes(conn, email: str) -> int:
    """How long this email must wait before it may try again; 0 when it may try."""
    email = clean_email(email)
    if not email:
        return 0
    row = conn.execute(
        """
        SELECT GREATEST(
                   1,
                   CEIL(EXTRACT(EPOCH FROM (
                       last_failed_at + make_interval(mins => %s) - now()
                   )) / 60)
               )::int AS minutes
          FROM team_login_attempt
         WHERE email = %s
           AND failures >= %s
           AND last_failed_at > now() - make_interval(mins => %s)
        """,
        (SIGN_IN_LOCK_MINUTES, email, MAX_SIGN_IN_FAILURES, SIGN_IN_LOCK_MINUTES),
    ).fetchone()
    return int(row["minutes"]) if row else 0


def note_failure(conn, email: str) -> int:
    """Record one wrong password. Returns the tries left before the account rests."""
    email = clean_email(email)
    if not email:
        return MAX_SIGN_IN_FAILURES
    conn.execute(
        "DELETE FROM team_login_attempt "
        "WHERE last_failed_at < now() - make_interval(days => 1)"
    )
    row = conn.execute(
        """
        INSERT INTO team_login_attempt (email, failures, last_failed_at)
        VALUES (%s, 1, now())
        ON CONFLICT (email) DO UPDATE
           SET failures = CASE
                            WHEN team_login_attempt.last_failed_at
                                 <= now() - make_interval(mins => %s)
                            THEN 1
                            ELSE team_login_attempt.failures + 1
                          END,
               last_failed_at = now()
        RETURNING failures
        """,
        (email, SIGN_IN_LOCK_MINUTES),
    ).fetchone()
    failures = int(row["failures"]) if row else 0
    return max(0, MAX_SIGN_IN_FAILURES - failures)


def forget_failures(conn, email: str) -> None:
    """Clear the wrong-password count after a successful sign-in."""
    conn.execute(
        "DELETE FROM team_login_attempt WHERE email = %s", (clean_email(email),)
    )


def set_active(conn, user_id: str, active: bool) -> bool:
    """Switch an account on or off. Returns False when it is already gone."""
    cursor = conn.execute(
        "UPDATE team_user SET is_active = %s WHERE id = %s::uuid",
        (bool(active), (user_id or "").strip()),
    )
    return cursor.rowcount > 0


def set_level(conn, user_id: str, level: str) -> bool:
    level = (level or "").strip().lower()
    if level not in LEVELS:
        raise TeamError("Choose Staff, Manager or Owner.")
    cursor = conn.execute(
        "UPDATE team_user SET permission_level = %s WHERE id = %s::uuid",
        (level, (user_id or "").strip()),
    )
    return cursor.rowcount > 0


def set_role(conn, user_id: str, role: str) -> bool:
    """Change what this person does, which changes the briefing they are sent."""
    role = (role or "").strip().lower()
    problem = role_problem(role)
    if problem:
        raise TeamError(problem)
    cursor = conn.execute(
        "UPDATE team_user SET job_role = %s WHERE id = %s::uuid",
        (role, (user_id or "").strip()),
    )
    return cursor.rowcount > 0


def set_phone(conn, user_id: str, phone) -> bool:
    """Save the number a guest can ring on the day; empty clears it."""
    phone = clean_phone(phone)
    problem = phone_problem(phone)
    if problem:
        raise TeamError(problem)
    cursor = conn.execute(
        "UPDATE team_user SET phone = %s WHERE id = %s::uuid",
        (phone or None, (user_id or "").strip()),
    )
    return cursor.rowcount > 0


def driver_card(conn, user_id):
    """The name and number a guest sees for the driver on their booking.

    Only a switched-on account is shown: a paused driver is not going to answer
    the phone, so the guest is better off with the office number.
    """
    if not user_id:
        return None
    try:
        return conn.execute(
            "SELECT full_name, phone FROM team_user "
            " WHERE id = %s::uuid AND is_active",
            (user_id,),
        ).fetchone()
    except Exception:  # not a uuid, or the account is gone
        return None


def set_details(conn, user_id: str, *, full_name, email) -> bool:
    """Change the name the team sees and the email they sign in with.

    The email is the sign-in name, so it stays unique: somebody already using
    it is refused with a message the owner can act on. Changing it does not
    sign the person out — their browser holds the account id, not the address.
    """
    full_name = " ".join(str(full_name or "").split())
    email = clean_email(email)
    problem = name_problem(full_name)
    if problem:
        raise TeamError(problem)
    problem = email_problem(email)
    if problem:
        raise TeamError(problem)
    taken = by_email(conn, email)
    if taken is not None and str(taken["id"]) != str(user_id or "").strip():
        raise TeamError("Somebody already signs in with that email.")
    cursor = conn.execute(
        "UPDATE team_user SET full_name = %s, email = %s WHERE id = %s::uuid",
        (full_name, email, (user_id or "").strip()),
    )
    return cursor.rowcount > 0


def set_password(conn, user_id: str, password: str) -> bool:
    """Give an account a new password. Raises ``TeamError`` if it is too short.

    A new password also lifts any guess lockout, so somebody who was shut out
    can sign in again straight away instead of waiting for the timer.
    """
    problem = password_problem(password)
    if problem:
        raise TeamError(problem)
    user_id = (user_id or "").strip()
    if password_taken(conn, password, except_id=user_id):
        raise TeamError(DUPLICATE_PASSWORD)
    if password_reserved(password):
        raise TeamError(RESERVED_PASSWORD)
    cursor = conn.execute(
        "UPDATE team_user SET password_hash = %s WHERE id = %s::uuid",
        (generate_password_hash(password), user_id),
    )
    if cursor.rowcount:
        conn.execute(
            "DELETE FROM team_login_attempt WHERE email = "
            "(SELECT email FROM team_user WHERE id = %s::uuid)",
            (user_id,),
        )
    return cursor.rowcount > 0


def delete(conn, user_id: str) -> bool:
    cursor = conn.execute(
        "DELETE FROM team_user WHERE id = %s::uuid", ((user_id or "").strip(),)
    )
    return cursor.rowcount > 0
