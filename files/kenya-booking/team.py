"""Named back-office accounts, a step below the main admin key.

The key in ``ADMIN_KEY`` is the owner: full access, and the only way to create
or change these accounts. Everybody else who needs the booking list gets a
named account here — an email, a password hashed by Werkzeug, and a permission
level that is deliberately narrower than the owner's:

``staff``
    Read the booking list, write status notes and follow-ups, look at photos,
    money differences and outdated images. Cannot change anything on the public
    site, settle money differences, or delete files.

``manager``
    Everything staff can do, plus posting and removing gallery photos and
    deciding what happened to a money difference.

There is a third level, ``owner``, for the business owner's own named sign-in: it
holds everything the main admin key does, including managing accounts and
deleting images for good. Staff and managers cannot do either. Passwords are
hashed with Werkzeug's default (scrypt), never stored or logged in the clear, and
an account that is switched off is refused at the next request even if the
browser still holds a session cookie.
"""

from __future__ import annotations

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

# What each level may do. The owner holds every capability.
CAPABILITIES = {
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
        }
    ),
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
        }
    ),
    "staff": frozenset(
        {
            "bookings.view",
            "bookings.update",
            "money.view",
            "photos.view",
            "images.view",
        }
    ),
}

MIN_PASSWORD = 10

# A run of wrong passwords rests the account for a while, so nobody can sit at
# the sign-in page guessing. Counted in the database (team_login_attempt), not
# in memory, so restarting the site does not hand a guesser a fresh set of tries.
MAX_SIGN_IN_FAILURES = 5
SIGN_IN_LOCK_MINUTES = 15

_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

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
       is_active,
       password_hash
  FROM team_user
"""


class TeamError(ValueError):
    """Something the owner can fix, with a message they can act on."""


def permissions(level: str) -> frozenset:
    """What this level may do; an unknown level gets nothing."""
    return CAPABILITIES.get(level, frozenset())


def role_problem(role) -> str | None:
    """The reason this job title cannot be used, or None if it is one of ours."""
    if role not in JOB_ROLES:
        return "Choose the job: " + ", ".join(JOB_ROLES.values()) + "."
    return None


def clean_email(email) -> str:
    return (email or "").strip().lower()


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

    if not _EMAIL.match(email):
        raise TeamError("That does not look like an email address.")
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


def set_password(conn, user_id: str, password: str) -> bool:
    """Give an account a new password. Raises ``TeamError`` if it is too short.

    A new password also lifts any guess lockout, so somebody who was shut out
    can sign in again straight away instead of waiting for the timer.
    """
    problem = password_problem(password)
    if problem:
        raise TeamError(problem)
    user_id = (user_id or "").strip()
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
