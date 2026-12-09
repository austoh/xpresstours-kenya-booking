"""Where a guest can be travelling from, for the booking form.

The form used to offer only Kenyan towns, because the first version of it was
built for the ticket desk. A guest flying in from London or Dubai had nothing to
pick, so the box was free text and the answer arrived spelled a different way
every time. This is the whole world, grouped the way a guest thinks of it, so
the desk can read a country at a glance and count visitors by country.

Names are the common English ones, not the formal ISO titles: a guest looks for
"Vietnam", not "Viet Nam". The list is deliberately flat — no cities — because
the question is where the trip starts, and a country is what the desk needs to
know for visas, arrival times and the park fee tier.
"""

from __future__ import annotations

COUNTRIES = [
    ("Africa", [
        "Algeria", "Angola", "Benin", "Botswana", "Burkina Faso", "Burundi",
        "Cabo Verde", "Cameroon", "Central African Republic", "Chad", "Comoros",
        "Congo (Brazzaville)", "Congo (DRC)", "Côte d'Ivoire", "Djibouti",
        "Egypt", "Equatorial Guinea", "Eritrea", "Eswatini", "Ethiopia",
        "Gabon", "Gambia", "Ghana", "Guinea", "Guinea-Bissau", "Kenya",
        "Lesotho", "Liberia", "Libya", "Madagascar", "Malawi", "Mali",
        "Mauritania", "Mauritius", "Morocco", "Mozambique", "Namibia", "Niger",
        "Nigeria", "Rwanda", "São Tomé and Príncipe", "Senegal", "Seychelles",
        "Sierra Leone", "Somalia", "South Africa", "South Sudan", "Sudan",
        "Tanzania", "Togo", "Tunisia", "Uganda", "Zambia", "Zimbabwe",
    ]),
    ("Asia", [
        "Afghanistan", "Armenia", "Azerbaijan", "Bangladesh", "Bhutan",
        "Brunei", "Cambodia", "China", "Georgia", "India", "Indonesia",
        "Japan", "Kazakhstan", "Kyrgyzstan", "Laos", "Malaysia", "Maldives",
        "Mongolia", "Myanmar", "Nepal", "North Korea", "Pakistan",
        "Philippines", "Singapore", "South Korea", "Sri Lanka", "Taiwan",
        "Tajikistan", "Thailand", "Timor-Leste", "Turkmenistan", "Uzbekistan",
        "Vietnam",
    ]),
    ("Middle East", [
        "Bahrain", "Iran", "Iraq", "Israel", "Jordan", "Kuwait", "Lebanon",
        "Oman", "Palestine", "Qatar", "Saudi Arabia", "Syria", "Turkey",
        "United Arab Emirates", "Yemen",
    ]),
    ("Europe", [
        "Albania", "Andorra", "Austria", "Belarus", "Belgium",
        "Bosnia and Herzegovina", "Bulgaria", "Croatia", "Cyprus", "Czechia",
        "Denmark", "Estonia", "Finland", "France", "Germany", "Greece",
        "Hungary", "Iceland", "Ireland", "Italy", "Kosovo", "Latvia",
        "Liechtenstein", "Lithuania", "Luxembourg", "Malta", "Moldova",
        "Monaco", "Montenegro", "Netherlands", "North Macedonia", "Norway",
        "Poland", "Portugal", "Romania", "Russia", "San Marino", "Serbia",
        "Slovakia", "Slovenia", "Spain", "Sweden", "Switzerland", "Ukraine",
        "United Kingdom", "Vatican City",
    ]),
    ("North America", [
        "Canada", "Mexico", "United States",
    ]),
    ("Central America and the Caribbean", [
        "Antigua and Barbuda", "Bahamas", "Barbados", "Belize", "Costa Rica",
        "Cuba", "Dominica", "Dominican Republic", "El Salvador", "Grenada",
        "Guatemala", "Haiti", "Honduras", "Jamaica", "Nicaragua", "Panama",
        "Saint Kitts and Nevis", "Saint Lucia",
        "Saint Vincent and the Grenadines", "Trinidad and Tobago",
    ]),
    ("South America", [
        "Argentina", "Bolivia", "Brazil", "Chile", "Colombia", "Ecuador",
        "Guyana", "Paraguay", "Peru", "Suriname", "Uruguay", "Venezuela",
    ]),
    ("Oceania", [
        "Australia", "Fiji", "Kiribati", "Marshall Islands", "Micronesia",
        "Nauru", "New Zealand", "Palau", "Papua New Guinea", "Samoa",
        "Solomon Islands", "Tonga", "Tuvalu", "Vanuatu",
    ]),
]

# Every name once, for the form to check a value it was given against.
NAMES = [name for _, names in COUNTRIES for name in names]
