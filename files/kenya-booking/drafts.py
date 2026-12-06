"""The draft of an agreement or a contract, written from its record.

The Agreements & contracts page keeps what has already been signed. This writes
the draft that comes before the signature: the same parties, role and dates,
laid out as a document that can be printed, sent to a hotel or handed over to
be signed.

The wording is kept plain and short on purpose. It is a starting draft, not
legal advice, and the document says so on the page — a Kenyan lawyer should
read it before anybody signs.
"""

from __future__ import annotations

import re
from datetime import date

import staff_records
import team

COMPANY = "XpressTours"
COMPANY_LINE = "Langata Carnivore, Nairobi · +254 793 847 917 · calitoshots@gmail.com"

MONTHS = (
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
)

DRAFT_NOTE = (
    "This is a draft written from the record on the agreements page, not a "
    "signed document. Have a Kenyan lawyer read it before anybody signs."
)


def _long(day) -> str:
    """2027-02-17 as 17 February 2027, or '' when the date is not recorded."""
    text = (day or "").strip()
    if not text:
        return ""
    try:
        when = date.fromisoformat(text)
    except ValueError:
        return text
    return f"{when.day} {MONTHS[when.month - 1]} {when.year}"


def _or(value, fallback="to be agreed") -> str:
    return (value or "").strip() or fallback


def _term(doc) -> list[str]:
    """The start and end of the arrangement, in sentences both sides can read."""
    starts = _long(doc.get("starts_on"))
    ends = _long(doc.get("ends_on"))
    if starts and ends:
        return [
            f"It starts on {starts} and runs until {ends}.",
            "After that date it ends unless both sides agree a renewal in "
            "writing before it runs out.",
        ]
    if starts:
        return [
            f"It starts on {starts}. No end date has been recorded, so it "
            "continues until either side ends it in the way set out below."
        ]
    if ends:
        return [
            f"No start date has been recorded. It runs until {ends} and ends "
            "on that date unless a renewal is agreed in writing."
        ]
    return [
        "No dates have been recorded yet. Fill in the start and end dates from "
        "the signed copy before this draft is sent out."
    ]


def _contract(doc) -> list[dict]:
    person = _or(doc.get("owner_name"), "the Employee")
    role = doc.get("person_role_label") or "the role agreed"
    note = team.JOB_NOTES.get(doc.get("person_role") or "", "")
    return [
        {
            "heading": "The parties",
            "paras": [
                f"{COMPANY}, of {COMPANY_LINE} (the Company), and {person} "
                "(the Employee).",
            ],
        },
        {
            "heading": "The job",
            "paras": [
                f"The Employee's job is {role}.",
                note,
            ],
        },
        {"heading": "Term", "paras": _term(doc)},
        {
            "heading": "Place of work and hours",
            "paras": [
                "The base is the office in Nairobi. The work also happens "
                "wherever the trips the Company runs take the Employee, "
                "including early starts, weekends and public holidays when a "
                "trip needs it.",
            ],
        },
        {
            "heading": "Pay",
            "paras": [
                "Pay is the figure in the offer letter, paid at the end of each "
                "month by M-Pesa or bank transfer.",
                "The Company makes the statutory deductions Kenyan law requires "
                "— PAYE, NSSF and the national health insurance contribution — "
                "and shows them on the payslip.",
            ],
        },
        {
            "heading": "Leave",
            "paras": [
                "Annual, sick and parental leave follow the Employment Act, "
                "2007 and the Company's leave policy.",
            ],
        },
        {
            "heading": "Confidentiality",
            "paras": [
                "Guest details, supplier rates and the Company's prices are "
                "confidential. The Employee uses them for the job and nothing "
                "else, while employed and after the employment ends.",
            ],
        },
        {
            "heading": "Ending this contract",
            "paras": [
                "Either side may end it by notice in writing, at the length the "
                "Employment Act sets for the time served.",
                "The Company may end it without notice for gross misconduct, "
                "after a fair hearing.",
                "Company property, guest records and keys are handed back on "
                "the last day.",
            ],
        },
        {
            "heading": "Law",
            "paras": [
                "This contract is governed by the laws of Kenya. A dispute is "
                "raised with the office first. If it is not settled there, "
                "either side may take it to a labour officer or the Employment "
                "and Labour Relations Court.",
            ],
        },
    ]


def _agreement(doc) -> list[dict]:
    person = _or(doc.get("owner_name"), "the other party")
    title = _or(doc.get("title"), "the work agreed")
    return [
        {
            "heading": "The parties",
            "paras": [f"{COMPANY}, of {COMPANY_LINE} (the Company), and {person}."],
        },
        {
            "heading": "What this agreement covers",
            "paras": [
                f"{title}.",
                _or(doc.get("note"), ""),
            ],
        },
        {"heading": "Term", "paras": _term(doc)},
        {
            "heading": "What each side agrees",
            "paras": [],
            "bullets": [
                "The Company provides the work, the equipment and the "
                "information the job needs.",
                f"{person} does the work described in the job description, to "
                "the standard the Company sets.",
                "Any change to what is agreed here is put in writing before it "
                "takes effect.",
            ],
        },
        {
            "heading": "Confidentiality",
            "paras": [
                "Guest details, supplier rates and the Company's prices are "
                "confidential and are used for the job only.",
            ],
        },
        {
            "heading": "Ending it",
            "paras": [
                "Either side may end this agreement by notice in writing.",
                "Ending this agreement does not, by itself, end a separate "
                "employment contract.",
            ],
        },
        {
            "heading": "Law",
            "paras": ["This agreement is governed by the laws of Kenya."],
        },
    ]


def _confidentiality(doc) -> list[dict]:
    person = _or(doc.get("owner_name"), "the person signing")
    return [
        {
            "heading": "The parties",
            "paras": [f"{COMPANY}, of {COMPANY_LINE} (the Company), and {person}."],
        },
        {
            "heading": "What is confidential",
            "paras": [],
            "bullets": [
                "Guest names, phone numbers, email addresses and payment details.",
                "The net rates the Company is charged by hotels, airlines, "
                "suppliers and drivers.",
                "The Company's prices, margins and the way it quotes a trip.",
                "Itineraries and offers before they are sold.",
                "Staff, payroll and sign-in details.",
            ],
        },
        {
            "heading": "What the person will do",
            "paras": [],
            "bullets": [
                "Keep this information private and use it only for the job.",
                "Not copy it onto a personal phone, a personal email address or "
                "a personal cloud account.",
                "Tell the office at once if any of it is lost, seen by somebody "
                "else or sent to the wrong address.",
                "Not use it for another business, while working here or after "
                "leaving.",
            ],
        },
        {
            "heading": "What is not confidential",
            "paras": [
                "Information that is already public, and anything a court or the "
                "law requires to be disclosed — in which case the office is told "
                "first, where the law allows it.",
            ],
        },
        {
            "heading": "How long it lasts",
            "paras": [
                f"While {person} works with the Company, and for as long "
                "afterwards as the information stays private."
            ],
        },
        {
            "heading": "Returning it",
            "paras": [
                "On the last day, or whenever asked, every copy is handed back "
                "— paper, phone, laptop and cloud — and personal copies are "
                "deleted.",
            ],
        },
        {"heading": "Law", "paras": ["This undertaking is governed by the laws of Kenya."]},
    ]


def _job_description(doc) -> list[dict]:
    person = _or(doc.get("owner_name"), "the job holder")
    role = doc.get("person_role_label") or "the role"
    role_slug = doc.get("person_role") or ""
    briefing = staff_records.BRIEFINGS.get(team.JOB_BRIEFINGS.get(role_slug), "")
    return [
        {
            "heading": "The role",
            "paras": [
                f"{role}, held by {person}.",
                f"Level: {_or(doc.get('person_level_label'), 'staff')}.",
            ],
        },
        {
            "heading": "Why the job exists",
            "paras": [_or(team.JOB_NOTES.get(role_slug, ""), "Set out the purpose of the role here.")],
        },
        {
            "heading": "What the job covers",
            "paras": [
                _or(
                    team.JOB_ACCESS.get(role_slug, ""),
                    "Set out what the role is responsible for here.",
                )
            ],
        },
        {
            "heading": "Bookings and briefings",
            "paras": [
                briefing or "No crew briefing is sent for this job.",
                "The briefings are read before the day they cover, and anything "
                "that does not match the booking is raised with the office.",
            ],
        },
        {
            "heading": "Reporting",
            "paras": [
                "The role reports to the office in Nairobi, and to the owner on "
                "anything that changes a guest's trip or its price.",
            ],
        },
        {
            "heading": "Review",
            "paras": [
                "This description is reviewed when the job changes on the "
                "Accounts page, and at least once a year.",
            ],
        },
    ]


def _supplier(doc) -> list[dict]:
    party = _or(doc.get("owner_name"), "the hotel or supplier")
    where = (doc.get("supplier_area") or "").title()
    of = f"{party}, of {where}" if where else party
    return [
        {
            "heading": "The parties",
            "paras": [
                f"{COMPANY}, of {COMPANY_LINE} (the Company), and {of} "
                "(the Supplier).",
            ],
        },
        {
            "heading": "Rates",
            "paras": [
                "The rates are the schedule agreed with the Supplier and "
                "attached to the signed copy. They are in Kenyan shillings "
                "unless that schedule says otherwise, and are held for the "
                "period it covers.",
            ],
        },
        {
            "heading": "Bookings",
            "paras": [
                "Bookings are made and confirmed in writing — email is enough — "
                "naming the guest, the dates and the room or service. Once a "
                "booking is confirmed the space is held for the Company at the "
                "agreed rate.",
            ],
        },
        {
            "heading": "Payment",
            "paras": [
                "The Company pays against an invoice, on the terms written on "
                "the signed schedule, by M-Pesa or bank transfer.",
            ],
        },
        {
            "heading": "What the guest is told",
            "paras": [
                "Guests are quoted one all-in price by the Company. The net rate "
                "in this agreement is between the two parties and is not passed "
                "on to the guest.",
            ],
        },
        {
            "heading": "Changes and cancellations",
            "paras": [
                "A change or a cancellation is agreed in writing. Where the "
                "signed schedule is silent, the Supplier's published policy "
                "applies, and the Company confirms it in writing before the "
                "booking is taken.",
            ],
        },
        {
            "heading": "Standards",
            "paras": [
                "The room, service and facilities are as described in the "
                "signed schedule. A complaint is raised with the office and "
                "answered within seven days.",
            ],
        },
        {"heading": "Term", "paras": _term(doc)},
        {
            "heading": "Law",
            "paras": ["This agreement is governed by the laws of Kenya."],
        },
    ]


def _other(doc) -> list[dict]:
    party = _or(doc.get("owner_name"), "the other party")
    return [
        {
            "heading": "The parties",
            "paras": [f"{COMPANY}, of {COMPANY_LINE}, and {party}."],
        },
        {
            "heading": "What this covers",
            "paras": [
                f"{_or(doc.get('title'), 'The paperwork')}.",
                _or(doc.get("note"), ""),
            ],
        },
        {"heading": "Term", "paras": _term(doc)},
        {
            "heading": "What each side agrees",
            "paras": [
                "Set out here what each side has agreed to do, and by when. "
                "Anything not written down is not part of this document.",
            ],
        },
        {
            "heading": "Law",
            "paras": ["This document is governed by the laws of Kenya."],
        },
    ]


_BUILDERS = {
    "contract": _contract,
    "agreement": _agreement,
    "confidentiality": _confidentiality,
    "job_description": _job_description,
    "supplier_agreement": _supplier,
    "other": _other,
}


def _filename(title: str) -> str:
    """A file name the office can find again: the title, and nothing odd."""
    name = re.sub(r"[^\w.\- ]+", "-", (title or "draft").strip())
    name = re.sub(r"\s+", " ", name).strip(" .-")
    return f"Draft - {name[:90] or 'document'}.html"


def build(doc: dict, today: date | None = None) -> dict:
    """The draft for one record: sections, dates, signatures and a file name."""
    today = today or date.today()
    kind = doc.get("kind") or "other"
    sections = _BUILDERS.get(kind, _other)(doc)
    # An empty paragraph (a note nobody wrote) is dropped rather than left as a
    # gap somebody has to read past.
    for section in sections:
        section["paras"] = [p for p in section.get("paras", []) if (p or "").strip()]
        section["bullets"] = [b for b in section.get("bullets", []) if (b or "").strip()]
    return {
        "title": _or(doc.get("title"), "Agreement"),
        "kind_label": doc.get("kind_label") or "Document",
        "party": _or(doc.get("owner_name"), "the other party"),
        "party_note": doc.get("owner_note") or "",
        "sections": sections,
        "dates": [
            ("Signed on", _long(doc.get("signed_on")) or "not recorded"),
            ("Starts", _long(doc.get("starts_on")) or "not recorded"),
            ("Ends", _long(doc.get("ends_on")) or "not recorded"),
        ],
        "draft_on": _long(today.isoformat()),
        "note": DRAFT_NOTE,
        "filename": _filename(doc.get("title") or "draft"),
        "sign_company": "For XpressTours",
        # A hotel signs as a business, a person signs as themselves, so the
        # second line is worded for whoever the record is with.
        "sign_party": (
            f"For {doc.get('owner_name') or 'the other party'}"
            if doc.get("owner_is_supplier")
            else (doc.get("owner_name") or "The person signing")
        ),
    }
