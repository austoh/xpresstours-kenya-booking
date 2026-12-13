"""The hotels and camps the ticketing desk books with, and how to reach them.

Every number here was taken from the property's own website or its group's site
and checked in November 2026 — not from a directory or a booking portal, because
those go stale and sometimes point at somebody else's page entirely. Contacts do
change: when a booking is refused or a number does not answer, correct the entry
here rather than keeping a private list, so the next person gets the fix.

``note`` carries what the desk needs before dialling: whether the address is a
group reservations inbox rather than the lodge, a property that is closed for
renovation, or a hotel that sits outside the park it is sold under.
"""

from __future__ import annotations

import math
import re
from datetime import date, timedelta

# Checked: October 2026 for the airlines, November 2026 for the properties,
# each against its own or its group's website.
CHECKED = "October and November 2026"

# Area order on the suppliers page, and the words shown for each.
AREAS = [
    ("maasai-mara", "Maasai Mara"),
    ("amboseli", "Amboseli"),
    ("tsavo", "Tsavo"),
    ("nakuru-naivasha", "Lake Nakuru & Lake Naivasha"),
    ("samburu", "Samburu"),
    ("mount-kenya-laikipia", "Mount Kenya, Laikipia & the Aberdares"),
    ("diani-mombasa", "Diani & Mombasa"),
    ("lamu", "Lamu"),
    ("nairobi", "Nairobi"),
    ("flights", "Flights and airport tickets"),
    ("bed-and-breakfast", "Bed & breakfast and guest houses"),
]
AREA_LABELS = dict(AREAS)


# The rest of the five-star list the office sent in December 2026. Only the name,
# the area and what the place is are written here: a phone number or an inbox
# nobody has checked is worse than a blank, because the desk would dial it. The
# details are filled in when the first visit is arranged.
FIVE_STAR_LIST = [
    # ------------------------------------------------------------- Nairobi
    ("nairobi", "Villa Rosa Kempinski", "Hotel"),
    ("nairobi", "Sankara Nairobi, Autograph Collection", "Hotel"),
    ("nairobi", "The Sarova Stanley", "Hotel"),
    ("nairobi", "Radisson Blu Hotel, Nairobi Upper Hill", "Hotel"),
    ("nairobi", "dusitD2 Nairobi", "Hotel"),
    ("nairobi", "JW Marriott Hotel Nairobi", "Hotel"),
    ("nairobi", "Nairobi Serena Hotel", "Hotel"),
    ("nairobi", "Hyatt Regency Nairobi Westlands", "Hotel"),
    ("nairobi", "Kwetu Nairobi, Curio Collection by Hilton", "Hotel"),
    ("nairobi", "Mövenpick Hotel & Residences Nairobi", "Hotel"),
    ("nairobi", "Radisson Blu Hotel & Residence, Nairobi Arboretum", "Hotel"),
    ("nairobi", "Gem Forest Hotel Nairobi - MGallery Collection", "Hotel"),
    ("nairobi", "Glee Nairobi", "Hotel"),
    ("nairobi", "Emara Ole-Sereni", "Hotel"),
    ("nairobi", "Crowne Plaza Nairobi Airport", "Hotel"),
    ("nairobi", "Argyle Grand Hotel Nairobi Airport", "Hotel"),
    ("nairobi", "Giraffe Manor", "Hotel"),
    ("nairobi", "Palacina The Residence & The Suites", "Hotel"),
    ("nairobi", "The Social House Nairobi", "Hotel"),
    ("nairobi", "The Boma Nairobi", "Hotel"),
    ("nairobi", "Fairview Hotel Nairobi, Vignette Collection", "Hotel"),
    ("nairobi", "Pullman Nairobi Upper Hill", "Hotel"),
    ("nairobi", "Novotel Nairobi Westlands", "Hotel"),
    # ------------------------------------------------------ Diani & Mombasa
    ("diani-mombasa", "Swahili Beach Resort", "Resort"),
    ("diani-mombasa", "Medina Palms", "Resort"),
    ("diani-mombasa", "The Sands at Nomad", "Resort"),
    ("diani-mombasa", "Nomad Beach Resort", "Resort"),
    ("diani-mombasa", "Diamonds Leisure Beach & Golf Resort", "Resort"),
    ("diani-mombasa", "Serena Beach Resort & Spa", "Resort"),
    ("diani-mombasa", "PrideInn Paradise Beach Resort & Spa", "Resort"),
    ("diani-mombasa", "Hemingways Watamu", "Hotel"),
    ("diani-mombasa", "Diamonds Dream of Africa", "Resort"),
    ("diani-mombasa", "Lion in the Sand", "Resort"),
    ("diani-mombasa", "Kilili Baharini Resort & Spa", "Resort"),
    ("diani-mombasa", "Ocean Beach Resort & Spa", "Resort"),
    # ------------------------------------------------------------ Maasai Mara
    ("maasai-mara", "Olare Mara Kempinski", "Camp"),
    ("maasai-mara", "JW Marriott Masai Mara Lodge", "Lodge"),
    ("maasai-mara", "The Ritz-Carlton, Masai Mara Safari Camp", "Camp"),
    ("maasai-mara", "Angama Mara", "Lodge"),
    ("maasai-mara", "Mahali Mzuri", "Camp"),
    ("maasai-mara", "Fairmont Mara Safari Club", "Camp"),
    ("maasai-mara", "Mara Bushtops", "Camp"),
    ("maasai-mara", "Mara Explorer", "Camp"),
    ("nakuru-naivasha", "Lake Elmenteita Serena Camp", "Camp"),
    # ------------------------------------------ Mount Kenya, Laikipia & Meru
    ("mount-kenya-laikipia", "Segera Retreat", "Lodge"),
    ("mount-kenya-laikipia", "JW Marriott Mount Kenya Rhino Reserve Safari Camp", "Camp"),
    ("mount-kenya-laikipia", "Ol Jogi Home", "Lodge"),
    ("mount-kenya-laikipia", "Lewa Safari Camp", "Camp"),
    ("mount-kenya-laikipia", "Lewa House", "Lodge"),
    ("mount-kenya-laikipia", "Sanctuary Ol Lentille", "Lodge"),
    ("mount-kenya-laikipia", "Elsa's Kopje", "Lodge"),
    ("mount-kenya-laikipia", "Sarara Treehouses", "Lodge"),
    ("samburu", "Elephant Watch Camp", "Camp"),
    # ------------------------------------------------------ Amboseli & Tsavo
    ("amboseli", "Kilima Safari Camp", "Camp"),
    ("tsavo", "Finch Hattons Luxury Tented Camp", "Camp"),
    ("tsavo", "Taita Hills Safari Resort & Spa", "Resort"),
]

FIVE_STAR_NOTE = (
    "On the five-star list from the office. Phone, email and website not checked "
    "yet — fill them in before the first call."
)

# The Nairobi places on that list, with the details taken from each hotel's own
# page or its group's page in December 2026. The note says what the page calls
# the contact, because a group reservations inbox and a front desk are not the
# same thing when a rate has to be agreed. Name: (phone, email, website, note).
FIVE_STAR_DETAILS = {
    "Villa Rosa Kempinski": (
        "+254 703 049 000", "reservations.nairobi@kempinski.com",
        "https://www.kempinski.com/en/hotel-villa-rosa",
        "Hotel reservations inbox, from the Kempinski page.",
    ),
    "Sankara Nairobi, Autograph Collection": (
        "+254 20 420 8000", "stay@sankara.com", "https://sankara.com/",
        "The hotel's own reservations address, printed in its booking terms.",
    ),
    "The Sarova Stanley": (
        "+254 709 111 000", "centralreservations@sarovahotels.com",
        "https://www.sarovahotels.com/stanley-nairobi",
        "Sarova's central reservations inbox, not the hotel's own desk.",
    ),
    "Radisson Blu Hotel, Nairobi Upper Hill": (
        "+254 709 810 000", "reservations.nairobi@radissonblu.com",
        "https://www.radissonhotels.com/en-us/hotels/radisson-blu-nairobi-upper-hill/contact",
        "The phone is the hotel's general line; the email is labelled Reservations.",
    ),
    "dusitD2 Nairobi": (
        "", "customerservice@dusit.com", "https://www.dusit.com/dusitd2-nairobi/",
        "Dusit publishes only this central address and a contact form — no "
        "Nairobi number or inbox. Ask for the lodge's own line on the first call.",
    ),
    "JW Marriott Hotel Nairobi": (
        "+254 719 010 888", "",
        "https://www.marriott.com/en-us/hotels/nbojw-jw-marriott-hotel-nairobi/overview",
        "Marriott prints the hotel's phone; no reservations email is published.",
    ),
    "Nairobi Serena Hotel": (
        "+254 732 124 000", "nairobi@serenahotels.com",
        "https://www.serenahotels.com/nairobi/location-contact",
        "The hotel's own contact page; its second line is +254 727 282 200.",
    ),
    "Hyatt Regency Nairobi Westlands": (
        "+254 20 363 1234", "nairobi.regency@hyatt.com",
        "https://www.hyatt.com/hyatt-regency/en-US/nborn-hyatt-regency-nairobi-westlands",
        "Hyatt prints this address under Catering and Contact Us, not as a "
        "reservations line — ask for reservations when you write.",
    ),
    "Kwetu Nairobi, Curio Collection by Hilton": (
        "+254 709 588 000", "NBOKN_RES@hilton.com",
        "https://www.hilton.com/en/hotels/nboknqq-kwetu-nairobi",
        "Hilton's reservations inbox for this hotel.",
    ),
    "Mövenpick Hotel & Residences Nairobi": (
        "+254 709 548 000", "hotel.nairobi@movenpick.com",
        "https://www.movenpick.com/en/africa/kenya/nairobi/hotel-residences-nairobi.html",
        "The hotel's own reservations inbox.",
    ),
    "Radisson Blu Hotel & Residence, Nairobi Arboretum": (
        "+254 709 031 000", "info.residence.nairobi@radissonblu.com",
        "https://www.radissonhotels.com/en-us/hotels/radisson-blu-nairobi-arboretum/contact",
        "General contact, not labelled reservations.",
    ),
    "Gem Forest Hotel Nairobi - MGallery Collection": (
        "+254 111 003 900", "gemforest.reservations@accor.com",
        "https://all.accor.com/hotel/B5W9/index.en.shtml",
        "Hotel reservations inbox on Accor's page.",
    ),
    "Glee Nairobi": (
        "+254 709 785 100", "reservations@gleenairobi.com",
        "https://www.gleenairobi.com/contact",
        "The hotel's own reservations inbox, checked on its contact page.",
    ),
    "Emara Ole-Sereni": (
        "+254 732 191 000", "info@ole-serenihotel.com",
        "https://emara.ole-sereni.com/contact/",
        "General hotel inbox, not labelled reservations.",
    ),
    "Crowne Plaza Nairobi Airport": (
        "+254 719 017 000", "info@crowneplazanairobiairport.com",
        "https://www.ihg.com/crowneplaza/hotels/gb/en/nairobi/nboir/hoteldetail",
        "Front desk. IHG's reservations line is 1 800 227 6963, printed without "
        "a country code.",
    ),
    "Argyle Grand Hotel Nairobi Airport": (
        "+254 797 555 888", "reservations@argylehotelkenya.ke",
        "https://argylehotelkenya.ke/contact/",
        "The hotel's own reservations inbox; it also lists sales@ and a WhatsApp "
        "line on +254 799 613 929.",
    ),
    "Giraffe Manor": (
        "+254 111 033 900", "stay@thesafaricollection.com",
        "https://thesafaricollection.com/contact/",
        "The Safari Collection's reservations inbox; the group also lists "
        "+254 725 675 830.",
    ),
    "Palacina The Residence & The Suites": (
        "+254 733 777 173", "info@palacina.com",
        "https://www.palacina.com/contact-us",
        "The hotel's own inbox, not labelled reservations.",
    ),
    "The Social House Nairobi": (
        "+254 709 216 000", "reservations@thesocialhouse.ke",
        "https://thesocialhouse.ke/getting-to-the-house",
        "The hotel's own reservations inbox.",
    ),
    "The Boma Nairobi": (
        "+254 719 050 000", "reservations@theboma.co.ke",
        "https://www.theboma.co.ke/the-boma-nairobi/contact-us/contact-us.html",
        "The hotel's own reservations inbox.",
    ),
    "Fairview Hotel Nairobi, Vignette Collection": (
        "+254 20 288 1419", "reservations@fairviewkenya.com",
        "https://www.ihg.com/vignettecollection/hotels/us/en/nairobi/nbofn/hoteldetail",
        "Front desk number; the email is the hotel's reservations inbox.",
    ),
    "Pullman Nairobi Upper Hill": (
        "+254 719 096 000", "pullman.nairobi@accor.com",
        "https://pullman.accor.com/en/hotels/nairobi/C0D4.html",
        "The hotel's own reservations inbox.",
    ),
    "Novotel Nairobi Westlands": (
        "+254 709 027 100", "novotelnairobi.reservations@accor.com",
        "https://all.accor.com/hotel/9332/index.en.shtml",
        "The hotel's own reservations inbox.",
    ),
    # ----------------------------------------------------- Diani and the coast
    "Swahili Beach Resort": (
        "+254 111 050 140", "stay@swahilibeach.com",
        "https://swahilibeach.com/contact-us",
        "The hotel's own contact, checked on its page.",
    ),
    "Medina Palms": (
        "+254 710 571 515", "reservations@medinapalms.com",
        "https://www.medinapalms.com/about-us",
        "Labelled reservations; the hotel also lists +254 718 152 999.",
    ),
    "The Sands at Nomad": (
        "+254 709 538 888", "reservation-nomad@thesandskenya.com",
        "https://www.nomad-beach-resort.com/contact",
        "The Sands group's reservations desk. Nomad Beach Resort next door "
        "uses the same line and inbox.",
    ),
    "Nomad Beach Resort": (
        "+254 709 538 888", "reservation-nomad@thesandskenya.com",
        "https://www.nomad-beach-resort.com/contact",
        "Same desk as The Sands at Nomad — one line and one inbox for both.",
    ),
    "Diamonds Leisure Beach & Golf Resort": (
        "+254 716 430 670", "info.diamondsleisure@planhotel.com",
        "https://leisurebeachgolfresort.diamondsresorts.com/contact-us",
        "General hotel inbox on the group's contact page.",
    ),
    "Serena Beach Resort & Spa": (
        "+254 732 125 000", "mombasa@serenahotels.com",
        "https://www.serenahotels.com/serena-beach",
        "Serena's Mombasa inbox; two more lines are +254 733 584 500 and "
        "+254 733 584 501.",
    ),
    "PrideInn Paradise Beach Resort & Spa": (
        "+254 709 532 000", "website@prideinn.co.ke",
        "https://www.prideinnhotels.com/hotels-in-mombasa/prideinn-paradise/contact-us",
        "PrideInn's central inbox for the group, not the hotel's own desk.",
    ),
    "Hemingways Watamu": (
        "+254 20 500 6203", "reservations.watamu@hemingways.co",
        "https://www.hemingways-collection.com/watamu/contact-us",
        "Labelled reservations on the hotel's own page.",
    ),
    "Diamonds Dream of Africa": (
        "+254 720 607 075", "info.doa@diamonds-resorts.com",
        "https://www.diamonds-resorts.com/",
        "From the group's Malindi brochure; a second line is +254 735 955 666.",
    ),
    "Lion in the Sand": (
        "+254 705 437 307", "",
        "https://www.lioninthesunmalindi.com/",
        "The Malindi hotel of that name is Lion in the Sun. Its site gives a "
        "WhatsApp line and a booking form — no email and no landline.",
    ),
    "Kilili Baharini Resort & Spa": (
        "+254 702 999 566", "sales@kililibaharini.com",
        "https://kililibaharini.com/contact",
        "Sales inbox on the hotel's own contact page.",
    ),
    "Ocean Beach Resort & Spa": (
        "+254 705 204 590", "booking@oceanbeachkenya.com",
        "https://www.oceanbeachkenya.com/contact",
        "Reservations inbox; info@oceanbeachkenya.com is for other enquiries.",
    ),
    # ---------------------------------------- the Mara, Mount Kenya and Amboseli
    "Olare Mara Kempinski": (
        "+254 703 049 000", "reservations.olare@kempinski.com",
        "https://www.kempinski.com/en/olare-mara/overview/hotel-information/location",
        "Labelled reservations on the Kempinski page. The number is the same as "
        "Villa Rosa's, so ask for Olare Mara when you call.",
    ),
    "JW Marriott Masai Mara Lodge": (
        "+254 797 222 999", "reservations@jwmarriottmasaimara.com",
        "https://www.marriott.com/en-us/hotels/nbomj-jw-marriott-masai-mara-lodge/overview",
        "Marriott lists the lodge's own reservations line and inbox.",
    ),
    "The Ritz-Carlton, Masai Mara Safari Camp": (
        "+254 758 555 999", "reservations@ritzcarltonsafaricamp.com",
        "https://www.ritzcarlton.com/en/hotels/nbomr-the-ritz-carlton-masai-mara-safari-camp/overview",
        "Labelled reservations on the camp's own page.",
    ),
    "Angama Mara": (
        "+254 730 630 000", "reservations@angama.com",
        "https://partners.angama.com/",
        "Reservations contacts, from Angama's partner rates document.",
    ),
    "Mahali Mzuri": (
        "+254 20 500 2213", "mahalimzurireservations@virginlimitededition.com",
        "https://www.virginlimitededition.com/mahali-mzuri/contact-us",
        "The Kenya office of Virgin Limited Edition, which runs the camp.",
    ),
    "Fairmont Mara Safari Club": (
        "+254 20 226 5555", "mara.reservations@fairmont.com",
        "https://www.fairmont.com/en/hotels/masai-mara/fairmont-mara-safari-club/location-contact.html",
        "The hotel's own number and inbox; Fairmont also lists a US toll-free "
        "line, +1 800 257 7544.",
    ),
    "Mara Bushtops": (
        "+254 728 593 901", "sales@bushtops.com",
        "https://bushtopscamps.com/contact",
        "Bushtops head office, not the camp's own desk — the office is in "
        "Nairobi and handles the bookings. A second line is +254 727 695 452.",
    ),
    "Mara Explorer": (
        "+254 732 411 105", "ecommerce@heritagehotels.co.ke",
        "https://www.heritage-eastafrica.com/maraexplorer/hotel-contacts.html",
        "Heritage Hotels' reservations line. The inbox is the group's online "
        "booking address, not a camp desk.",
    ),
    "Lake Elmenteita Serena Camp": (
        "+254 732 123 400", "elmenteita@serenahotels.com",
        "https://www.serenahotels.com/elmenteita",
        "The camp's own inbox on Serena's site.",
    ),
    "Segera Retreat": (
        "+254 714 488 579", "welcome@segera.com",
        "https://www.segera.com/contact",
        "The phone is labelled reservations; the email is the general inbox.",
    ),
    "JW Marriott Mount Kenya Rhino Reserve Safari Camp": (
        "+254 141 111 999", "",
        "https://www.marriott.com/en-us/hotels/nborj-jw-marriott-mount-kenya-rhino-reserve-safari-camp/overview/",
        "Marriott prints the number as +254 0-141111999 and publishes no email. "
        "Read it back to whoever answers.",
    ),
    "Ol Jogi Home": (
        "+254 722 202 516", "",
        "https://oljogi.org/contact/tourism",
        "The tourism office number on Ol Jogi's own page; no email is published.",
    ),
    "Lewa Safari Camp": (
        "+254 730 127 000", "reservations@elewana.com",
        "https://www.elewanacollection.com/lewa-safari-camp",
        "Elewana runs the camp: the group's reservations line and inbox.",
    ),
    "Lewa House": (
        "+254 710 791 303", "info@lewahouse.com",
        "https://lewahouse.com/",
        "The house's own inbox. It sends bookings and rates through Bush and "
        "Beyond, so expect that name back.",
    ),
    "Sanctuary Ol Lentille": (
        "+254 795 440 411", "reservations@ol-lentille.com",
        "https://www.ol-lentille.com/contact",
        "Labelled for reservations and general enquiries; the number also "
        "takes WhatsApp.",
    ),
    "Elsa's Kopje": (
        "+254 730 127 000", "reservations@elewana.com",
        "https://www.elewanacollection.com/elsa-s-kopje-meru",
        "Elewana runs the lodge: the group's reservations line and inbox.",
    ),
    "Sarara Treehouses": (
        "+254 701 963 335", "safaris@sarara.co",
        "https://sarara.co/contact",
        "Labelled for booking enquiries on Sarara's own contact page.",
    ),
    "Elephant Watch Camp": (
        "+254 713 037 886", "info@elephantwatchsafari.com",
        "https://elephantwatchsafari.com/contact-us",
        "The camp's booking inbox; the phone is marked for urgent calls.",
    ),
    "Kilima Safari Camp": (
        "+254 722 741 161", "sales@madahotels.com",
        "https://madahotels.com/Kilima-safari-camp.html",
        "Mada Hotels runs the camp: the group's sales inbox and number.",
    ),
    "Finch Hattons Luxury Tented Camp": (
        "+254 20 764 0071", "finchhattonsreservations@virginlimitededition.com",
        "https://www.virginlimitededition.com/finch-hattons/contact-us",
        "The camp's reservations team at the Kenya office.",
    ),
    "Taita Hills Safari Resort & Spa": (
        "+254 709 002 100", "reservations@taitahillssafariresort.com",
        "https://taitahillssafariresort.com/contact-us",
        "The resort's own reservations inbox.",
    ),
}

# One picture per property, taken from the property's own website in December
# 2026 — the picture its own page shows when the link is shared. The guest page
# credits the property under it, and drops it quietly if the link stops working.
PHOTOS = {
    'Amboseli Serena Safari Lodge': 'https://image-tc.galaxy.tf/wijpeg-2p60qwqxnfs2zj760u7yxmpso/5-suite-lounge.jpg?rotate=0&crop=189%2C228%2C1203%2C914&width=2560',
    'Ashnil Mara Camp': 'https://ashnilhotels.com/uploads/gallery/DSC00017.jpg',
    'Ashnil Samburu Camp': 'https://ashnilhotels.com/uploads/gallery/distination2.jpg',
    'Baobab Beach Resort & Spa': 'https://www.baobabbeachresort.com/assets/images/photos/updated/resort-reception.webp',
    'Hemingways Watamu': 'https://www.hemingways-collection.com/wp-content/uploads/2025/06/Watamu_R1_penthouse_11-1-2048x1366.jpg',
    'Swahili Beach Resort': 'https://swahilibeach.com/wp-content/uploads/2025/05/SWAHILI-BEACH-Rooms-37-1.png',
    'Fairmont Mara Safari Club': 'https://m.ahstatic.com/is/image/accorhotels/aja_p_6599-88:3by2?fmt=webp&op_usm=1.75',
    'JW Marriott Masai Mara Lodge': 'https://marriott.scene7.com/is/image/marriotts7prod/jw-nbomj-fig-tree-lounge-35706:Classic-Hor?wid=1600&fit=constrain',
    'Mahali Mzuri': 'https://www.virginlimitededition.com/media/gudplboa/mahali-mzuri-tent-exteriors-2.jpg?width=1000&height=1000&quality=70',
    'Fairmont Mount Kenya Safari Club': 'https://m.ahstatic.com/is/image/accorhotels/HCM_P_9705714:3by2?fmt=webp&op_usm=1.75',
    'JW Marriott Mount Kenya Rhino Reserve Safari Camp': 'https://marriott.scene7.com/is/image/marriotts7prod/jw-nborj-signature-tented-suite--82321:Classic-Hor?wid=1600&fit=constrain',
    'Crowne Plaza Nairobi Airport': 'https://digital.ihg.com/is/image/ihg/crowne-plaza-nairobi-5392839191-3x2',
    'Fairmont The Norfolk': 'https://m.ahstatic.com/is/image/accorhotels/HCM_P_6733818:3by2?fmt=webp&op_usm=1.75',
    'Hemingways Nairobi': 'https://www.hemingways-collection.com/wp-content/uploads/2026/05/Hemingways_Nairobi_043-1-2048x1160.jpg',
    'Hyatt Regency Nairobi Westlands': 'https://assets.hyatt.com/content/dam/hyatt/hyattdam/images/2024/03/01/0639/NBORN-P0084-Executive-Suite-Bed-View.jpg/NBORN-P0084-Executive-Suite-Bed-View.16x9.jpg?imwidth=1920',
    'JW Marriott Hotel Nairobi': 'https://marriott.scene7.com/is/image/marriotts7prod/jw-nbojw-standard-king-38788:Classic-Hor?wid=1600&fit=constrain',
    'Kwetu Nairobi, Curio Collection by Hilton': 'https://www.hilton.com/im/en/NBOKNQQ/22824732/3-k1drp1.jpg?impolicy=crop&cw=5000&ch=2812&gravity=NorthWest&xposition=0&yposition=260&rw=2048&rh=1152',
    'Pullman Nairobi Upper Hill': 'https://m.ahstatic.com/is/image/accorhotels/HCM_P_2243018:4by3?$2048_1536$',
    'Samburu Sopa Lodge': '/static/uploads/hotels/samburu-sopa.jpg',
    'Finch Hattons Luxury Tented Camp': 'https://www.virginlimitededition.com/media/edxh5pqe/finchhattons_creditme_-soulfocus_media-286.jpg?width=1000&height=1000&quality=70',
    'Diamonds Dream of Africa': 'https://d1vp8nomjxwyf1.cloudfront.net/wp-content/uploads/sites/108/2017/03/12134024/hotel_diamonds_thudufushi.jpg',
    'Diamonds Leisure Beach & Golf Resort': 'https://d1vp8nomjxwyf1.cloudfront.net/wp-content/uploads/sites/544/2022/11/13093438/untitled-1-5.jpg',
    'Elephant Bedroom Camp': 'https://framerusercontent.com/images/Uyp0f9FVMf8XkpsdVNHsYKRdjnM.jpg?width=1400&height=934',
    'Elephant Watch Camp': 'https://cdn.prod.website-files.com/696dab655df4787f9f18c87a/69a7c77baffcec86c876cca6_1.webp',
    'Elewana Tortilis Camp': 'https://www.elewanacollection.com/api/media/file/0fcfb48edb9e690d3948.webp/',
    "Elsa's Kopje": '/static/uploads/hotels/elsas-kopje.jpg',
    'Emara Ole-Sereni': 'https://emara.ole-sereni.com/wp-content/uploads/2026/04/deluxeroom.webp',
    'Gem Forest Hotel Nairobi - MGallery Collection': 'https://m.ahstatic.com/is/image/accorhotels/HCM_P_8768842:4by3?$1024_768$',
    'Glee Nairobi': 'https://r.profitroom.pl/thegleehotel/images/202403261116050.17047917620938_gleehotelmainlobbyarea.jpg',
    "Governors' Camp": 'https://governorscamp.com/wp-content/uploads/2018/06/Governors-Tent-2.jpg',
    'Kibo Safari Camp': 'https://kibosafaricamp.com/wp-content/uploads/2026/08/KSC-2026-club-dbl07.jpg',
    'Kilili Baharini Resort & Spa': 'https://kililibaharini.com/wp-content/uploads/2025/11/area01-2-scaled-1.jpg',
    'Kilima Safari Camp': 'https://madahotels.com/Deluxetent-mada.jpg',
    'Lake Elmenteita Serena Camp': 'https://image-tc.galaxy.tf/wijpeg-3xmt15v3467w1tir0yqxh0clc/king-deluxe-lake-elmenteita-bedroom_square.jpg?width=1400',
    'Lake Nakuru Lodge': 'https://lakenakurulodge.com/wp-content/uploads/2024/03/Lake-Nakuru-Lodge-5-2-scaled-e1711363815324.jpg',
    'Lewa House': 'https://lewahouse.com/wp-content/uploads/2020/10/Family-Cottage-2_edited_comp.jpg',
    'Lewa Safari Camp': 'https://www.elewanacollection.com/api/media/file/837e9a8a3146a2a1b326.webp/',
    'Mara Bushtops': 'https://bushtopscamps.com/wp-content/uploads/2020/05/Luxury-Rover_Honeymoon-scaled-1.webp',
    'Mara Serena Safari Lodge': 'https://image-tc.galaxy.tf/wijpeg-54hazxm5kn2s58z456yh2b5bt/mssl-twin-room.jpg?width=2560',
    'Medina Palms': 'https://www.medinapalms.com/uploads/files/Inspired-destination/_1200x630_crop_center-center_82_none/WEB_GARDEN_Medina-Palms-0061-_GMP32221920_72.jpg?mtime=1689239924',
    'Muthu Keekorok Lodge': 'https://www.muthuhotelsmgm.com/uploads/image-slider/30a773ba4cf65068572ca95f1337e3a11713170991.jpg',
    'Nomad Beach Resort': 'https://www.nomad-beach-resort.com/wp-content/uploads/2025/11/232A6641-scaled.jpg',
    'Novotel Nairobi Westlands': 'https://m.ahstatic.com/is/image/accorhotels/HCM_P_1346124:4by3?$1024_768$',
    'Ocean Beach Resort & Spa': 'https://www.oceanbeachkenya.com/wp-content/uploads/2025/02/Room-LP.jpg',
    'Ol Jogi Home': 'https://ol-jogi.imgix.net/2026/08/oljogi_accommodation_MbogoCottage_veranda_am_2024-4.jpg9_-scaled.jpg?w=1600&fit=crop&q=75&fm=pjpg',
    'Ol Tukai Lodge': 'https://oltukailodge.com/wp-content/uploads/2025/05/oltukai-lodge-gallery-12.jpg',
    'Sanctuary Ol Lentille': 'https://www.ol-lentille.com/app/uploads/2022/12/pool-scaled.jpg',
    'Sankara Nairobi, Autograph Collection': 'https://sankara.com/wp-content/uploads/2026/09/AK_SANKARA_MEETINGS_BOARDROOM_01-R-1.jpg',
    'Sarara Treehouses': 'http://static1.squarespace.com/static/609d274b1bf1ca3944208968/t/696f75ba38d73e03ea591a43/1768912314211/SararaCamp_Wide_2_LR.jpg?format=1500w',
    'Sarova Lion Hill Game Lodge': 'https://www.sarovahotels.com/lionhill-nakuru/assets/images/lionhill-room-gallery-big1.jpg',
    'Sarova Mara Game Camp': 'https://www.sarovahotels.com/maracamp-masai-mara/assets/images/banner/c7b4503e72e6f92db44888764b4febc5.jpg',
    'Sarova Panafric': 'https://www.sarovahotels.com/panafric-nairobi/assets/images/banner/e7897fd8a4bdc856a665860e2c0d3480.jpg',
    'Sarova Shaba Game Lodge': 'https://www.sarovahotels.com/shabalodge-samburu/assets/images/banner/1da9e7726fe5efad07d1b1f69f23f655.jpg',
    'Sarova Whitesands Beach Resort': 'https://www.sarovahotels.com/whitesands-mombasa/assets/images/banner/4cf29aa2a4250bb2c1d0ac1cf89ac9c4.jpg',
    'Segera Retreat': 'https://static.wixstatic.com/media/6f183d_98e13b9aa27c4dc2956452b55a913915~mv2.jpg/v1/fill/w_1600,h_1200,al_c,q_85/6f183d_98e13b9aa27c4dc2956452b55a913915~mv2.jpg',
    'Serena Beach Resort & Spa': 'https://image-tc.galaxy.tf/wijpeg-5hg6goo4dk0a15s20kma6beyv/property-aerial-view-5.jpg?width=2560',
    'The Majlis Resort': 'https://themajlisresorts.com/assets/img/hero/pool-ocean-1280.jpg',
    'The Ritz-Carlton, Masai Mara Safari Camp': 'https://marriott.scene7.com/is/image/marriotts7prod/rz-nbomr-rc-nbomr-presidential-vil-27096?wid=1600&fit=constrain',
    'The Sands at Nomad': 'https://www.nomad-beach-resort.com/wp-content/uploads/2019/06/DJI00014_1600_900.jpg',
    'The Sarova Stanley': 'https://www.sarovahotels.com/stanley-nairobi/assets/images/banner/28128522e8e5ffc1f2885c3e16591a7b.jpg',
    'The Social House Nairobi': 'https://thesocialhouse.ke/assets/images/contacts/contacts-1.webp',
    'Villa Rosa Kempinski': 'https://storage.kempinski.com/cdn-cgi/image/w=1920,f=auto,fit=scale-down,g=auto/ki-cms-prod/images/2/1/2/5/19445212-1-eng-GB/7b8c4e86a7f3-91038354_4K.jpg',    'Aberdare Country Club': 'https://aberdarecountryclub.com/wp-content/uploads/2023/07/IMG_1431_2-1024x576.jpg',
    'Angama Mara': 'https://angama.com/wp-content/uploads/2024/08/SN-1V1A3742.jpg?size=Medium',
    'Argyle Grand Hotel Nairobi Airport': 'https://argylehotelkenya.ke/wp-content/uploads/2026/08/BYTE5736-scaled.jpg',
    'Diani Reef Beach Resort & Spa': 'https://dianireef.com/wp-content/uploads/2023/05/FIRST-IMAGE-ON-CAROUSEL-DIANI-REEF-STANDARD-ROOMS-ACCOMMODATION-1024x576.jpg?wsr',
    'Fairview Hotel Nairobi, Vignette Collection': 'https://digital.ihg.com/is/image/ihg/vignette-collection-nairobi-10940102436-4x3?wid=1600',
    'Great Rift Valley Lodge & Golf Resort': 'https://static.guestcentric.net/bin/153019f4f24ce8ca/great-rift-valley-lodge-and-golf-resort-imageLinksgrvl-done-15th-hole-final.jpg',
    'Lake Naivasha Sopa Resort': 'https://wa-uploads.profitroom.com/lakenaivashasoparesort/1920x1066/17410102944019_lakenaivashasoparesort40.jpg',
    'Lamu House Hotel': 'https://lamuhouse.com/wp-content/uploads/2025/06/DSCF1387-1920x1285.webp',
    'Leopard Beach Resort & Spa': 'https://www.leopardbeachresort.com/images/banner/837f1808c3d2ea0f6b3860bded48d7ee.jpg',
    'Lion in the Sand': 'https://cdn.blastness.biz/cdn-cgi/image/format=webp,w=1024/storage/1496/gallery/1024-suite2.jpg',
    'Mövenpick Hotel & Residences Nairobi': 'https://m.ahstatic.com/is/image/accorhotels/HCM_P_2234925:3by2',
    'Nairobi Serena Hotel': 'https://image-tc.galaxy.tf/wijpeg-780qh5mt2l4w6xzprlixaqa0/nshlobby-1-1.jpg?width=2560',
    'Olare Mara Kempinski': 'https://storage.kempinski.com/cdn-cgi/image/w=1920,f=jpeg,fit=scale-down,g=auto/ki-cms-prod/images/8/7/5/9/19449578-1-eng-GB/9a0efe7f2c7c-91272579_4K.jpg',
    'Peponi Hotel': 'https://static.wixstatic.com/media/8099ef_200f80b907ad4d70bfcd07001ce3cad3~mv2.jpg',
    'PrideInn Paradise Beach Resort & Spa': 'https://www.prideinnhotels.com/wp-content/uploads/2026/09/PrideInn-Paradise-1.webp',
    'Radisson Blu Hotel & Residence, Nairobi Arboretum': 'https://media.radissonhotels.net/image/radisson-blu-hotel-residence-nairobi-arboretum/exterior/16256-124762-f99623012_4K.jpg?impolicy=HomeHero',
    'Radisson Blu Hotel, Nairobi Upper Hill': 'https://media.radissonhotels.net/image/radisson-blu-hotel-nairobi-upper-hill/exterior/16256-114178-f88564489_4K.jpg?impolicy=HomeHero',
    'Sawela Lodges': 'https://www.sawelalodges.com/assets/img/bg/hero-bg.jpg',
    'Taita Hills Safari Resort & Spa': 'https://taitahillssafariresort.com/wp-content/uploads/2022/09/Taita-Hills-Safari-Resort-Spa-Rooms-1-1024x683.jpg',
    'The Ark': 'https://thearkkenya.wpenginepowered.com/wp-content/uploads/2016/11/01-guest-rooms.jpg',
    'The Boma Nairobi': 'https://assets.simplotel.com/simplotel/image/upload/x_0,y_329,w_4817,h_2710,r_0,c_crop,q_80,fl_progressive/w_1650,c_fit,f_auto/the-boma-hotels/RILEY2025-Aleph-Boma-2424_2116eaed.jpg',
    'Tribe Hotel': 'https://www.tribe-hotel.com/wp-content/uploads/2022/08/tribe-hotel-nairobi-accommodation-2560x1440.jpg',    'Enashipai Resort & Spa': 'https://www.enashipai.com/wp-content/uploads/2026/04/Fountain-Executive-Room-Banner.jpg',
    'Palacina The Residence & The Suites': 'https://www.palacina.com/assets/images/banner/accommodation-banner.webp',
}


def _five(area, name, kind):
    """A place from the office's five-star list, with its details where known."""
    phone, email, website, note = FIVE_STAR_DETAILS.get(name, ("", "", "", ""))
    return _s(area, name, kind, phone, email, website, note or FIVE_STAR_NOTE)


def _s(area, name, kind, phone, email, website, note=""):
    return {
        "area": area,
        "area_label": AREA_LABELS.get(area, area),
        "name": name,
        "kind": kind,
        "phone": phone,
        "email": email,
        "website": website,
        "note": note,
    }


SUPPLIERS = [
    # ---------------------------------------------------------------- Mara
    _s(
        "maasai-mara", "Mara Serena Safari Lodge", "Lodge",
        "+254 736 595 900", "reservation.africa@serenahotels.com",
        "https://www.serenahotels.com/mara",
        "Group reservations inbox; the lodge also lists mara@serenahotels.com.",
    ),
    _s(
        "maasai-mara", "Ashnil Mara Camp", "Camp",
        "+254 730 870 400", "reservations@ashnilhotels.com",
        "https://ashnilhotels.com/destinations/ashnil-mara-camp",
        "Also +254 709 164 400.",
    ),
    _s(
        "maasai-mara", "Sarova Mara Game Camp", "Camp",
        "+254 728 606 583", "centralreservations@sarovahotels.com",
        "https://www.sarovahotels.com/maracamp-masai-mara",
        "Central reservations +254 709 111 000; the camp inbox mara@sarovahotels.com "
        "appears on their fact sheet.",
    ),
    _s(
        "maasai-mara", "Governors' Camp", "Camp",
        "+254 703 097 500", "info@governorscamp.com",
        "https://governorscamp.com",
        "One Nairobi office books all the Governors' camps.",
    ),
    _s(
        "maasai-mara", "Muthu Keekorok Lodge", "Lodge",
        "+254 730 818 000", "reservations@africamuthuhotelsmgm.com",
        "https://www.muthuhotelsmgm.com/muthu-keekorok-lodge-maasai-mara-kenya-hotel.html",
        "Reception +254 730 818 030. The lodge was closed for renovation when "
        "checked — confirm before offering it.",
    ),
    # ------------------------------------------------------------ Amboseli
    _s(
        "amboseli", "Amboseli Serena Safari Lodge", "Lodge",
        "+254 727 622 500", "amboseli@serenahotels.com",
        "https://www.serenahotels.com/amboseli",
        "Group inbox reservation.africa@serenahotels.com replies from Nairobi.",
    ),
    _s(
        "amboseli", "Ol Tukai Lodge", "Lodge",
        "+254 721 363 163", "reservations@oltukailodge.com",
        "https://oltukailodge.com",
        "Lodge desk +254 726 249 697.",
    ),
    _s(
        "amboseli", "Kibo Safari Camp", "Camp",
        "+254 721 380 539", "info@kibosafaricamp.com",
        "https://kibosafaricamp.com",
        "About a kilometre outside Kimana Gate; only an info@ inbox is published.",
    ),
    _s(
        "amboseli", "Elewana Tortilis Camp", "Camp",
        "+254 730 127 000", "reservations@elewana.com",
        "https://www.elewanacollection.com/tortilis-camp-amboseli/at-a-glance",
        "In the Kitirua conservancy bordering the park, not inside it. Group line.",
    ),
    # --------------------------------------------- Lake Nakuru & Naivasha
    _s(
        "nakuru-naivasha", "Sarova Lion Hill Game Lodge", "Lodge",
        "+254 728 606 584", "sarovalionhillreservations@sarovahotels.com",
        "https://www.sarovahotels.com/lionhill-nakuru",
        "Central reservations +254 709 111 000.",
    ),
    _s(
        "nakuru-naivasha", "Lake Nakuru Lodge", "Lodge",
        "+254 720 404 485", "reservations@lakenakurulodge.org",
        "https://lakenakurulodge.com/contact-us",
        "Inside the park. Their /contact-us-2 page is a broken theme demo — do not use it.",
    ),
    _s(
        "nakuru-naivasha", "Enashipai Resort & Spa", "Resort",
        "+254 719 051 000", "sales@enashipai.com",
        "https://www.enashipai.com/contact-us",
        "Naivasha town. No separate reservations inbox — the sales desk books.",
    ),
    _s(
        "nakuru-naivasha", "Lake Naivasha Sopa Resort", "Resort",
        "+254 709 080 080", "reservations@sopalodges.co.ke",
        "https://www.lakenaivasha-soparesort.com/contact",
        "Group reservations; mobile +254 722 206 328.",
    ),
    _s(
        "nakuru-naivasha", "Great Rift Valley Lodge & Golf Resort", "Lodge",
        "+254 735 705 008", "sales@heritagehotels.co.ke",
        "https://www.heritage-eastafrica.com/greatriftvalleylodgeandgolfresort/hotel-contacts.html",
        "Email unconfirmed — their booking inbox is listed as ecommerce@heritagehotels.co.ke.",
    ),
    _s(
        "nakuru-naivasha", "Sawela Lodges", "Lodge",
        "+254 712 215 434", "reservations@sawelalodges.com",
        "https://www.sawelalodges.com/contact-us.html",
        "Booked through their Nairobi sales office.",
    ),
    # ------------------------------------------------------------- Samburu
    _s(
        "samburu", "Samburu Sopa Lodge", "Lodge",
        "+254 20 375 0235", "reservations@sopalodges.co.ke",
        "https://www.sopalodges.com/samburu-sopa-lodge",
        "Also +254 20 361 6000.",
    ),
    _s(
        "samburu", "Elephant Bedroom Camp", "Camp",
        "+254 704 418 651", "reservations@atua-enkop.com",
        "https://www.atua-enkop.com/contact",
        "Also +254 702 692 648.",
    ),
    _s(
        "samburu", "Ashnil Samburu Camp", "Camp",
        "+254 730 870 400", "reservations@ashnilhotels.com",
        "https://ashnilhotels.com/destinations/ashnil-samburu-camp",
        "Across the river in Buffalo Springs reserve, not inside Samburu.",
    ),
    _s(
        "samburu", "Sarova Shaba Game Lodge", "Lodge",
        "+254 709 111 000", "sarovashaba.reservations@sarovahotels.com",
        "https://www.sarovahotels.com/shabalodge-samburu",
        "In Shaba reserve, not Samburu. Open while it refurbishes in phases.",
    ),
    # ------------------------------------------- Mount Kenya & the Aberdares
    _s(
        "mount-kenya-laikipia", "The Ark", "Lodge",
        "+254 20 210 1333", "reservations.kenya@marasa.africa",
        "https://thearkkenya.com/contact",
        "Aberdare National Park. Marasa's Nairobi office books; a legacy "
        "reservations.ke@marasa.net also appears on their pages.",
    ),
    _s(
        "mount-kenya-laikipia", "Aberdare Country Club", "Hotel",
        "+254 20 210 1333", "reservations.kenya@marasa.africa",
        "https://aberdarecountryclub.com/contact",
        "Same Marasa reservations desk as The Ark.",
    ),
    _s(
        "mount-kenya-laikipia", "Fairmont Mount Kenya Safari Club", "Hotel",
        "+254 111 135 666", "mountkenya.reservations@fairmont.com",
        "https://www.fairmont.com/en/hotels/nanyuki/fairmont-mount-kenya-safari-club/location-contact.html",
        "Nanyuki, on the Mount Kenya slopes.",
    ),
    # ------------------------------------------------------ Diani & Mombasa
    _s(
        "diani-mombasa", "Baobab Beach Resort & Spa", "Resort",
        "+254 709 154 000", "reservations@baobabbeachresort.com",
        "https://www.baobabbeachresort.com/contact/",
        "Diani. WhatsApp +254 740 543 247.",
    ),
    _s(
        "diani-mombasa", "Leopard Beach Resort & Spa", "Resort",
        "+254 724 255 280", "reservations@leopardbeachresort.com",
        "https://www.leopardbeachresort.com/contact-us.html",
        "Diani. Nairobi booking office +254 701 772 023.",
    ),
    _s(
        "diani-mombasa", "Diani Reef Beach Resort & Spa", "Resort",
        "+254 709 481 000", "info@dianireef.com",
        "https://dianireef.com/contact-us",
        "Diani. Only a general inbox is published — ask for reservations.",
    ),
    _s(
        "diani-mombasa", "Sarova Whitesands Beach Resort", "Resort",
        "+254 709 111 000", "whitesands@sarovahotels.com",
        "https://www.sarovahotels.com/whitesands-mombasa",
        "Bamburi, Mombasa north coast. Property line +254 719 022 500.",
    ),
    # ---------------------------------------------------------------- Lamu
    _s(
        "lamu", "The Majlis Resort", "Resort",
        "+254 757 327 777", "welcome@themajlisresorts.com",
        "https://themajlisresorts.com/contact/",
        "Manda Island. Hotel line +254 702 690 555; boat transfer from Manda airport.",
    ),
    _s(
        "lamu", "Peponi Hotel", "Hotel",
        "+254 722 203 082", "reservations@peponihotel.com",
        "https://www.peponihotel.com/contact-us",
        "Shela, Lamu Island. WhatsApp +254 742 744 149.",
    ),
    _s(
        "lamu", "Lamu House Hotel", "Hotel",
        "+254 792 469 577", "info@lamuhouse.com",
        "https://lamuhouse.com/reaching-us",
        "Lamu Town. One line for phone and WhatsApp; no separate reservations desk.",
    ),
    # -------------------------------------------------------------- Nairobi
    _s(
        "nairobi", "Sarova Panafric", "Hotel",
        "+254 20 276 7000", "panafric@sarovahotels.com",
        "https://www.sarovahotels.com/panafric-nairobi",
        "Valley Road. Expanding its meeting space through 2026 — check for noise.",
    ),
    _s(
        "nairobi", "Fairmont The Norfolk", "Hotel",
        "+254 20 226 5000", "norfolk.reservations@fairmont.com",
        "https://www.fairmont.com/en/hotels/nairobi/fairmont-the-norfolk/location-contact.html",
        "Harry Thuku Road, city centre.",
    ),
    _s(
        "nairobi", "Hemingways Nairobi", "Hotel",
        "+254 20 500 6200", "central.reservations@hemingways.co",
        "https://www.hemingways-collection.com/nairobi/contact-us",
        "Karen. Their own pages list three different booking addresses — confirm by phone.",
    ),
    _s(
        "nairobi", "Tribe Hotel", "Hotel",
        "+254 20 720 0000", "reservations@tribehotel-kenya.com",
        "https://www.tribe-hotel.com/contact",
        "Gigiri, at The Village Market. Airport transfers: +254 20 720 0304.",
    ),
    # ------------------------------------------- Flights and airport tickets
    # Checked October 2026, on each airline's own contact page.
    _s(
        "flights", "Kenya Airways", "Airline · international and domestic",
        "+254 734 104 747", "",
        "https://www.kenya-airways.com/en-KE/contact/",
        "Customer line is staffed 24 hours; also +254 711 024 747 and WhatsApp "
        "+254 705 474 747. No reservations email is published — book on the site "
        "or by phone.",
    ),
    _s(
        "flights", "Jambojet", "Domestic airline",
        "+254 711 024 545", "customersupport@jambojet.com",
        "https://www.jambojet.com/en-us/support/contact-us",
        "Also +254 734 104 545 and WhatsApp +254 740 555 333. Booking through the "
        "call centre or a sales office adds KES 800 per person each way; a web "
        "booking adds nothing.",
    ),
    _s(
        "flights", "Safarilink", "Domestic airline · Wilson Airport",
        "+254 20 6690 000", "res@flysafarilink.com",
        "https://www.flysafarilink.com/general/contacts",
        "Mobile +254 730 888 000. Station desks: Diani +254 710 772 222, Mombasa "
        "airport +254 769 000 444, Lamu +254 769 600 600, Malindi +254 769 700 700.",
    ),
    _s(
        "flights", "AirKenya Express", "Domestic airline · Wilson Airport",
        "+254 20 391 6000", "resvns@airkenya.com",
        "https://airkenya.com/contact",
        "Also +254 111 643 379. Cancellations have to be in writing to "
        "operations@airkenya.com.",
    ),
    _s(
        "flights", "Skyward Express", "Domestic airline · Wilson Airport",
        "+254 709 786 000", "reservations@skywardairlines.co.ke",
        "https://skywardairlines.com/contact-us",
        "Also +254 740 410 700. The airline rebranded from Skyward Express, so "
        "older papers still show @skywardexpress.co.ke — confirm the inbox before "
        "sending a booking.",
    ),
    # ------------------------------ Bed & breakfast and guest houses, Nairobi
    # Checked November 2026, on each property's own website.
    _s(
        "bed-and-breakfast", "Karen Gables", "Bed & breakfast · Karen",
        "+254 725 443 753", "bookings@karengables.com",
        "https://karengables.com/contact/",
        "Seven rooms on Mbagathi Ridge. That one mobile is the only line they "
        "publish.",
    ),
    _s(
        "bed-and-breakfast", "Venia Place", "Bed & breakfast · Karen",
        "+254 706 745 494", "veniaguest@gmail.com",
        "https://www.veniaplace.com/",
        "Kima Road, next to the Giraffe Centre. Their contact page was under "
        "construction when checked; the number sits on the home page.",
    ),
    _s(
        "bed-and-breakfast", "Manzili House", "Guest house · Karen",
        "+254 718 139 359", "reservations@manzilihouse.com",
        "https://manzilihouse.com/contact-us/",
        "Six bedrooms, owner-run, breakfast included, sold per room or whole "
        "house. A second site lists reservations@manzilicollection.com — confirm "
        "which inbox they read.",
    ),
    _s(
        "bed-and-breakfast", "CHAK Guest House", "Bed & breakfast · New Lavington",
        "+254 733 334 419", "guesthouse@chak.or.ke",
        "https://www.chakguesthouse.org/",
        "Reception also +254 20 815 5978. It is off Waiyaki Way on Musa Gitau "
        "Road, not Lavington proper — do not write \"Lavington\" on guest papers.",
    ),
    _s(
        "bed-and-breakfast", "Adventist LMS Guest House", "Guest house · Kilimani",
        "+254 721 992 288", "info@lmsguesthouse.com",
        "https://lmsguesthouse.com/contact/",
        "Also +254 734 404 297; marketing office +254 722 102 901. Jakaya Kikwete "
        "Road, opposite the Integrity Centre. Mobiles only, no landline.",
    ),
    _s(
        "bed-and-breakfast", "AFRALTI Guest House", "Guest house · Westlands",
        "+254 710 207 061", "info@afralti.org",
        "https://www.afralti.org/hospitality/accomodation",
        "80 rooms on Waiyaki Way with B&B, half-board and full-board rates. "
        "Courses can block the whole house — check dates early.",
    ),
] + [_five(area, name, kind) for area, name, kind in FIVE_STAR_LIST]


def for_package(package_slug, db=None) -> list[dict]:
    """The suppliers that can fill the beds on this trip.

    Given a database handle, the briefing uses the corrected contacts, which is
    the point of the page: a number fixed on a Tuesday has to be the number in
    the email the next morning. Without a handle, or when the table cannot be
    read, it falls back to the list in code so a briefing is never held up.
    """
    slug = (package_slug or "").strip()
    if db is not None:
        try:
            found = [row for row in listing(db) if row["area"] == slug]
        except Exception:  # noqa: BLE001 - a briefing must still go out
            found = []
        if found:
            return found
    return [supplier for supplier in SUPPLIERS if supplier["area"] == slug]


def grouped() -> list[tuple[str, list[dict]]]:
    """Every supplier, area by area, in the order a trip runs."""
    return [
        (label, [s for s in SUPPLIERS if s["area"] == slug])
        for slug, label in AREAS
        if any(s["area"] == slug for s in SUPPLIERS)
    ]


# ------------------------------------------------------------ the live list
# The list above is the seed, not the record. Once the site has a database these
# contacts live in the ``supplier`` table, because a number changes on a Tuesday
# and nobody should have to edit Python and redeploy to fix it. The static list
# still serves two jobs: it fills an empty table the first time the page is
# opened, and the page falls back to it when the database is unreachable.

# The properties the office has named as five-star. They carry the higher
# booking service, so the figure goes on the contact the day the list is seeded
# rather than waiting for somebody to type it on each one.
#
# Only a blank commission is filled in: a figure the desk has since agreed with
# the property is left alone, and a place taken off this list keeps its number.
FIVE_STAR = (
    "Hemingways Nairobi",
    "Fairmont The Norfolk",
    "Tribe Hotel",
    "Fairmont Mount Kenya Safari Club",
    "Mara Serena Safari Lodge",
    "Kibo Safari Camp",
    "Leopard Beach Resort & Spa",
    "Diani Reef Beach Resort & Spa",
    "Sarova Whitesands Beach Resort",
    "The Majlis Resort",
    "Governors' Camp",
) + tuple(name for _, name, _ in FIVE_STAR_LIST)
FIVE_STAR_COMMISSION = 15.0

COLUMNS = ("area", "name", "kind", "phone", "email", "website", "note")

_SELECT = (
    "SELECT id, area, name, kind, phone, email, website, note, checked_on, "
    "sort_order, commission_pct, rate_amount, rate_currency, rate_basis, "
    "photo_url FROM supplier"
)

RATE_CURRENCIES = ("KES", "USD", "EUR")


def _money(amount, currency: str) -> str:
    """A figure in the currency's own shape, rounded up to a round number.

    Same rounding as the B&B page: the tiny subtraction stops a price that is
    already round from being pushed up a step by how decimals are stored.
    """
    if currency == "KES":
        return f"KES {math.ceil(amount / 100.0 - 1e-9) * 100:,.0f}"
    value = math.ceil(amount / 5.0 - 1e-9) * 5
    symbol = {"USD": "US$", "EUR": "€"}.get(currency, currency + " ")
    return f"{symbol}{value:,.0f}"


def guest_price(amount, currency: str, percent) -> str:
    """Their rate plus our commission — what the guest is asked to pay."""
    try:
        figure = float(amount or 0)
        pct = float(percent or 0)
    except (TypeError, ValueError):
        return ""
    if figure <= 0:
        return ""
    return _money(figure * (1 + pct / 100.0), currency or "KES")


def _tidy(value) -> str:
    """One line, no stray spaces — a pasted number often arrives with both."""
    return " ".join(str(value or "").split())


def _percent(value) -> str:
    """12.0 reads as "12"; nothing agreed reads as blank."""
    if value in (None, ""):
        return ""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return ""
    return f"{number:g}"


def _as_row(row) -> dict:
    """A stored contact in the shape the page and the briefing render."""
    area = row["area"] or ""
    return {
        "id": str(row["id"]),
        "area": area,
        "area_label": AREA_LABELS.get(area, area.replace("-", " ").title()),
        "name": row["name"],
        "kind": row["kind"] or "",
        "phone": row["phone"] or "",
        "email": row["email"] or "",
        "website": row["website"] or "",
        "note": row["note"] or "",
        "checked_on": row["checked_on"],
        # Rendered on the page, so it is formatted here rather than in the template.
        "checked_label": (
            row["checked_on"].strftime("%d %b %Y")
            if hasattr(row["checked_on"], "strftime")
            else ""
        ),
        "sort_order": row["sort_order"] or 0,
        # What the property charges, and what the guest pays once our commission
        # is added. Both are worked out here so the page and the templates read
        # the same two figures.
        "rate_amount": float(row["rate_amount"] or 0),
        "rate_currency": row["rate_currency"] or "KES",
        "rate_basis": row["rate_basis"] or "",
        "rate_label": (
            _money(float(row["rate_amount"] or 0), row["rate_currency"] or "KES")
            if float(row["rate_amount"] or 0) > 0
            else ""
        ),
        "guest_price": guest_price(
            row["rate_amount"], row["rate_currency"] or "KES", row["commission_pct"]
        ),
        "photo_url": row["photo_url"] or "",
        # The commission agreed with this contact, as a percentage, written
        # down at a visit or on the form. Blank when nobody has agreed one.
        "commission": _percent(row.get("commission_pct")),
    }


def _rank(area: str) -> int:
    slugs = [slug for slug, _ in AREAS]
    return slugs.index(area) if area in slugs else len(slugs)


def _mark_five_star(db) -> None:
    """Put the five-star commission on any of those contacts that has none yet.

    Safe to run on every visit: a blank is filled in, an agreed figure is not
    touched, so the office can still set its own number on a contact.
    """
    marks = ", ".join("?" for _ in FIVE_STAR)
    db.execute(
        f"UPDATE supplier SET commission_pct = ?, updated_at = now() "
        f"WHERE commission_pct IS NULL AND name IN ({marks})",
        (FIVE_STAR_COMMISSION, *FIVE_STAR),
    )


def seed(db) -> int:
    """Fill an empty table with the starting list. Returns how many were added."""
    found = db.execute("SELECT count(*) AS n FROM supplier").fetchone()
    if found and int(found["n"]) > 0:
        _mark_five_star(db)
        return 0
    for order, supplier in enumerate(SUPPLIERS):
        db.execute(
            "INSERT INTO supplier (area, name, kind, phone, email, website, note, "
            "sort_order) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                supplier["area"], supplier["name"], supplier["kind"],
                supplier["phone"], supplier["email"], supplier["website"],
                supplier["note"], order,
            ),
        )
    _mark_five_star(db)
    return len(SUPPLIERS)


def add_missing(db) -> int:
    """Put any contact from the list that the table does not have yet.

    The list in this file is the seed, but the office also adds contacts by hand
    and corrects the ones already there. This fills the gap when the list grows:
    matching is by name, and an existing row is never touched.
    """
    rows = db.execute("SELECT name FROM supplier").fetchall()
    have = {_tidy(row["name"]).lower() for row in rows}
    added = 0
    for order, supplier in enumerate(SUPPLIERS):
        if _tidy(supplier["name"]).lower() in have:
            continue
        db.execute(
            "INSERT INTO supplier (area, name, kind, phone, email, website, note, "
            "sort_order) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                supplier["area"], supplier["name"], supplier["kind"],
                supplier["phone"], supplier["email"], supplier["website"],
                supplier["note"], order,
            ),
        )
        added += 1
    if added:
        _mark_five_star(db)
    return added


def fill_blanks(db) -> int:
    """Put a phone, email or website on a contact that has none yet.

    The office may have typed its own details, and those win: only empty fields
    are filled, and a row is touched only when the list has something to add.
    """
    rows = db.execute(
        "SELECT id::text AS id, name, phone, email, website, note, photo_url "
        "FROM supplier"
    ).fetchall()
    by_name = {_tidy(row["name"]).lower(): row for row in rows}
    changed = 0
    for supplier in SUPPLIERS:
        row = by_name.get(_tidy(supplier["name"]).lower())
        if row is None:
            continue
        updates = {}
        for field in ("phone", "email", "website"):
            if not (row[field] or "").strip() and (supplier[field] or "").strip():
                updates[field] = supplier[field]
        note = (row["note"] or "").strip()
        if note == FIVE_STAR_NOTE and (supplier["note"] or "").strip() != FIVE_STAR_NOTE:
            updates["note"] = supplier["note"]
        # A picture from the property's own site, when nobody has pasted one.
        photo = PHOTOS.get(supplier["name"], "")
        if photo and not (row["photo_url"] or "").strip():
            updates["photo_url"] = photo
        if not updates:
            continue
        sets = ", ".join(f"{field} = ?" for field in updates)
        db.execute(
            f"UPDATE supplier SET {sets} WHERE id = ?::uuid",
            (*updates.values(), row["id"]),
        )
        changed += 1
    return changed


def listing(db, query: str | None = "") -> list[dict]:
    """Every contact, area by area, narrowed by what the desk typed."""
    rows = [_as_row(row) for row in db.execute(_SELECT).fetchall()]
    rows.sort(key=lambda row: (_rank(row["area"]), row["sort_order"], row["name"]))
    needle = " ".join(str(query or "").split()).lower()
    if not needle:
        return rows
    return [
        row
        for row in rows
        if needle in " ".join(
            [row["name"], row["area_label"], row["kind"], row["phone"],
             row["email"], row["note"]]
        ).lower()
    ]


def grouped_from(rows) -> list[tuple[str, list[dict]]]:
    """Rows grouped into the areas, in the order a trip runs."""
    groups = []
    for slug, label in AREAS:
        matching = [row for row in rows if row["area"] == slug]
        if matching:
            groups.append((label, matching))
    other = [row for row in rows if row["area"] not in AREA_LABELS]
    if other:
        groups.append(("Other places", other))
    return groups


def _values(fields) -> dict:
    values = {name: _tidy(fields.get(name)) for name in COLUMNS}
    if len(values["name"]) < 2:
        raise ValueError("Give the property the name the desk uses.")
    return values


def save(db, supplier_id: str, **fields) -> dict | None:
    """Correct one contact. Returns the saved row, or None if that id has gone."""
    supplier_id = _tidy(supplier_id)
    if not supplier_id:
        raise ValueError("That contact is missing its id — reload the page.")
    values = _values(fields)
    assignments = ", ".join(f"{name} = ?" for name in COLUMNS)
    db.execute(
        f"UPDATE supplier SET {assignments}, checked_on = CURRENT_DATE, "
        "updated_at = now() WHERE id = ?::uuid",
        tuple(values[name] for name in COLUMNS) + (supplier_id,),
    )
    row = db.execute(_SELECT + " WHERE id = ?::uuid", (supplier_id,)).fetchone()
    return _as_row(row) if row else None


def add(db, **fields) -> dict:
    """A property that was missing from the list."""
    values = _values(fields)
    row = db.execute(
        "INSERT INTO supplier (area, name, kind, phone, email, website, note, "
        "sort_order, checked_on) VALUES (?, ?, ?, ?, ?, ?, ?, "
        "COALESCE((SELECT max(sort_order) + 1 FROM supplier), 0), CURRENT_DATE) "
        "RETURNING id",
        tuple(values[name] for name in COLUMNS),
    ).fetchone()
    saved = db.execute(_SELECT + " WHERE id = ?::uuid", (str(row["id"]),)).fetchone()
    return _as_row(saved)


def search(query) -> list[dict]:
    """Everything matching a name, town or email — what the desk types in a hurry."""
    needle = " ".join(str(query or "").split()).lower()
    if not needle:
        return SUPPLIERS
    return [
        supplier
        for supplier in SUPPLIERS
        if needle in " ".join(
            [
                supplier["name"], supplier["area_label"], supplier["kind"],
                supplier["email"], supplier["note"],
            ]
        ).lower()
    ]


# ------------------------------------------------------------- hotel visits
# A visit is a date, what came of it, and the day somebody promised to follow
# up. They hang off the contact, so opening a property shows its history rather
# than a separate diary nobody keeps in step with the phone numbers.

_VISITS = (
    "SELECT id, supplier_id, visited_on, note, follow_up_on, follow_up_note, "
    "created_by FROM supplier_visit ORDER BY visited_on DESC, created_at DESC"
)


def _day(value, what: str) -> date | None:
    """A date the desk typed, or a message they can act on."""
    text = _tidy(value)
    if not text:
        return None
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise ValueError(f"Give the {what} as a date like 2026-12-04.") from None


def _pretty(day) -> str:
    if day is None:
        return ""
    if not hasattr(day, "strftime"):
        day = _day(day, "date")
        if day is None:
            return ""
    return f"{day:%a %d %b %Y}"


def _week_ends(today: date) -> tuple[date, date]:
    """Monday to Sunday around today — what "this week" means to the desk."""
    start = today - timedelta(days=today.weekday())
    return start, start + timedelta(days=6)


def _visit_row(row, today: date) -> dict:
    """One stored visit, with the follow-up already judged against this week."""
    follow = row["follow_up_on"]
    if follow is not None and not hasattr(follow, "strftime"):
        follow = _day(follow, "follow-up date")
    _, week_end = _week_ends(today)
    overdue = follow is not None and follow < today
    this_week = follow is not None and not overdue and follow <= week_end
    when = "overdue" if overdue else ("due this week" if this_week else ("later" if follow else ""))
    return {
        "id": str(row["id"]),
        "visited_on": row["visited_on"].isoformat() if hasattr(row["visited_on"], "isoformat") else "",
        "visited_label": _pretty(row["visited_on"]),
        "note": row["note"] or "",
        "follow_up_on": follow.isoformat() if follow else "",
        "follow_up_label": _pretty(follow),
        "follow_up_note": row["follow_up_note"] or "",
        "when": when,
        "overdue": overdue,
        "due_this_week": this_week,
        "created_by": row["created_by"] or "",
    }


def visits_for(db, supplier_ids, today: date | None = None) -> dict[str, list[dict]]:
    """Every visit logged against these contacts, newest first.

    A contact with no visits still gets an empty list, so the page can say so
    instead of leaving the desk wondering whether it failed to load.
    """
    today = today or date.today()
    wanted = {str(supplier_id) for supplier_id in supplier_ids if supplier_id}
    out: dict[str, list[dict]] = {supplier_id: [] for supplier_id in wanted}
    if not wanted:
        return out
    try:
        rows = db.execute(_VISITS).fetchall()
    except Exception:  # noqa: BLE001 - a page without visits beats no page
        return out
    for row in rows:
        key = str(row["supplier_id"])
        if key in out:
            out[key].append(_visit_row(row, today))
    return out


def log_visit(
    db,
    supplier_id,
    visited_on=None,
    note="",
    follow_up_on=None,
    follow_up_note="",
    by="team",
    commission=None,
) -> dict:
    """Record a visit to a property and the day to chase it again.

    The commission agreed at the visit is kept on the contact rather than on
    the visit alone: it is the figure the agreement is filled in with, and the
    next visit is the only place it would otherwise live.
    """
    supplier_id = _tidy(supplier_id)
    if not supplier_id:
        raise ValueError("That contact is missing its id — reload the page.")
    visited = _day(visited_on, "visit date") or date.today()
    follow = _day(follow_up_on, "follow-up date")
    if follow is not None and follow < visited:
        raise ValueError("A follow-up cannot fall before the visit itself.")
    row = db.execute(
        "INSERT INTO supplier_visit (supplier_id, visited_on, note, follow_up_on, "
        "follow_up_note, created_by) VALUES (?::uuid, ?, ?, ?, ?, ?) RETURNING id",
        (
            supplier_id,
            visited,
            _tidy(note),
            follow,
            _tidy(follow_up_note),
            _tidy(by) or "team",
        ),
    ).fetchone()
    agreed = _percent(commission)
    if agreed:
        db.execute(
            "UPDATE supplier SET commission_pct = ?, updated_at = now() "
            "WHERE id = ?::uuid",
            (float(agreed), supplier_id),
        )
    return {
        "id": str(row["id"]),
        "visited_on": visited.isoformat(),
        "follow_up_on": follow.isoformat() if follow else "",
        "commission": agreed,
    }


def save_photo(db, supplier_id, url) -> str:
    """Put a picture address on a contact, or take it off.

    The office pastes the address of a picture the property publishes. Only an
    http or https address is kept: anything else would not load on the guest
    page. Returns an empty string on success, or a line to show the desk.
    """
    supplier_id = _tidy(supplier_id)
    address = _tidy(url)
    if not supplier_id:
        return "Pick the contact before saving a picture."
    if address and not re.match(r"^https?://\S+$", address, re.I):
        return "That is not a picture address. It has to start with http:// or https://."
    db.execute(
        "UPDATE supplier SET photo_url = ?, updated_at = now() WHERE id = ?::uuid",
        (address, supplier_id),
    )
    return ""


def save_rate(db, supplier_id, form) -> None:
    """Write what the property charges and a picture from its own site.

    The amount is the property's own figure, before our commission. The guest
    page adds the commission and shows the total, so the two are never confused.
    """
    supplier_id = _tidy(supplier_id)
    if not supplier_id:
        return
    try:
        amount = float(str(form.get("rate_amount") or "0").replace(",", "").strip() or 0)
    except (TypeError, ValueError):
        amount = 0.0
    currency = (form.get("rate_currency") or "KES").strip().upper()
    if currency not in RATE_CURRENCIES:
        currency = "KES"
    db.execute(
        "UPDATE supplier SET rate_amount = ?, rate_currency = ?, rate_basis = ?, "
        "photo_url = ?, updated_at = now() WHERE id = ?::uuid",
        (
            max(0.0, amount),
            currency,
            _tidy(form.get("rate_basis")),
            _tidy(form.get("photo_url")),
            supplier_id,
        ),
    )


# --------------------------------------------------------------- room prices
# A property sells more than one kind of room, and a double is not the price of
# a suite. Each room carries the figure the property publishes for it; the guest
# price is that figure plus the commission agreed on the contact.
ROOM_CURRENCIES = ("KES", "USD", "EUR")


def ensure_rooms(db) -> None:
    """Make sure the room table exists on a database built before it did."""
    db.execute(
        "CREATE TABLE IF NOT EXISTS supplier_room ("
        "id uuid PRIMARY KEY DEFAULT gen_random_uuid(), "
        "supplier_id uuid NOT NULL REFERENCES supplier(id) ON DELETE CASCADE, "
        "name text NOT NULL DEFAULT '', "
        "sleeps int NOT NULL DEFAULT 2, "
        "rate_amount numeric(12,2) NOT NULL DEFAULT 0, "
        "rate_currency text NOT NULL DEFAULT 'KES', "
        "rate_basis text NOT NULL DEFAULT '', "
        "source_url text NOT NULL DEFAULT '', "
        "checked_on date, "
        "sort_order int NOT NULL DEFAULT 0, "
        "created_at timestamptz NOT NULL DEFAULT now(), "
        "updated_at timestamptz NOT NULL DEFAULT now())"
    )


def _room(row) -> dict:
    """One stored room, with the rate and the price the guest pays worked out."""
    amount = float(row["rate_amount"] or 0)
    currency = row["rate_currency"] or "KES"
    return {
        "id": str(row["id"]),
        "supplier_id": str(row["supplier_id"]),
        "name": row["name"] or "Room",
        "sleeps": row["sleeps"] or 0,
        "rate_amount": amount,
        "rate_currency": currency,
        "rate_basis": row["rate_basis"] or "",
        "source_url": row["source_url"] or "",
        "checked_label": (
            row["checked_on"].strftime("%d %b %Y")
            if hasattr(row["checked_on"], "strftime")
            else ""
        ),
        "rate_label": _money(amount, currency) if amount > 0 else "",
        "our_price": guest_price(amount, currency, row["commission_pct"]),
        "commission": _percent(row["commission_pct"]),
    }


def rooms_by_hotel(db) -> dict[str, list[dict]]:
    """Every room, grouped by the contact it belongs to, cheapest first."""
    ensure_rooms(db)
    rows = db.execute(
        "SELECT r.id, r.supplier_id, r.name, r.sleeps, r.rate_amount, "
        "r.rate_currency, r.rate_basis, r.source_url, r.checked_on, "
        "s.commission_pct FROM supplier_room r "
        "JOIN supplier s ON s.id = r.supplier_id "
        "ORDER BY r.sort_order, r.rate_amount, r.name"
    ).fetchall()
    out: dict[str, list[dict]] = {}
    for row in rows:
        out.setdefault(str(row["supplier_id"]), []).append(_room(row))
    return out


def save_room(db, supplier_id, form) -> None:
    """Add a room and its published rate to a contact, or correct one.

    The amount is the property's own figure for that room, before our
    commission. Nothing is invented: a room with no figure saves with zero and
    the guest page says the price is on request.
    """
    supplier_id = _tidy(supplier_id)
    if not supplier_id:
        return
    try:
        amount = float(str(form.get("rate_amount") or "0").replace(",", "").strip() or 0)
    except (TypeError, ValueError):
        amount = 0.0
    try:
        sleeps = int(str(form.get("sleeps") or "2").strip() or 2)
    except (TypeError, ValueError):
        sleeps = 2
    currency = (form.get("rate_currency") or "KES").strip().upper()
    if currency not in ROOM_CURRENCIES:
        currency = "KES"
    name = _tidy(form.get("name")) or "Room"
    room_id = _tidy(form.get("room_id"))
    values = (
        name,
        max(1, min(sleeps, 12)),
        max(0.0, amount),
        currency,
        _tidy(form.get("rate_basis")),
        _tidy(form.get("source_url")),
    )
    if room_id:
        db.execute(
            "UPDATE supplier_room SET name = ?, sleeps = ?, rate_amount = ?, "
            "rate_currency = ?, rate_basis = ?, source_url = ?, updated_at = now() "
            "WHERE id = ?::uuid AND supplier_id = ?::uuid",
            values + (room_id, supplier_id),
        )
        return
    db.execute(
        "INSERT INTO supplier_room (name, sleeps, rate_amount, rate_currency, "
        "rate_basis, source_url, supplier_id) VALUES (?, ?, ?, ?, ?, ?, ?::uuid)",
        values + (supplier_id,),
    )


def delete_room(db, supplier_id, room_id) -> None:
    """Take a room off a contact."""
    db.execute(
        "DELETE FROM supplier_room WHERE id = ?::uuid AND supplier_id = ?::uuid",
        (_tidy(room_id), _tidy(supplier_id)),
    )


def public_hotels(db) -> list[dict]:
    """The hotels and camps with a rate, for the guest page.

    Only places that have a figure are listed: a card with no price would make
    the page look unfinished. Contact details stay on the team page — the guest
    sees the picture, the rate and what they pay us, room by room where the
    office has entered the rooms.
    """
    rows = db.execute(
        _SELECT + " WHERE (rate_amount > 0 OR photo_url <> '') AND area NOT IN "
        "('flights', 'bed-and-breakfast') ORDER BY name"
    ).fetchall()
    try:
        by_hotel = rooms_by_hotel(db)
    except Exception:  # noqa: BLE001 - a hotel card without rooms still shows
        by_hotel = {}
    hotels = []
    for row in rows:
        hotel = _as_row(row)
        hotel["rooms"] = by_hotel.get(hotel["id"], [])
        hotels.append(hotel)
    return hotels


def save_commission(db, supplier_id, value) -> None:
    """Write the agreed commission onto a contact.

    Used for a hotel, airline or other contact whose form has no guest-page
    block: the B&B form already carries this field, so the two paths never
    run for the same save.
    """
    supplier_id = _tidy(supplier_id)
    agreed = _percent(value)
    if not supplier_id or not agreed:
        return
    db.execute(
        "UPDATE supplier SET commission_pct = ?, updated_at = now() "
        "WHERE id = ?::uuid",
        (float(agreed), supplier_id),
    )


def follow_ups_due(rows, visits: dict[str, list[dict]]) -> list[dict]:
    """The visits whose follow-up falls this week or has already passed.

    Returned earliest date first, each carrying the contact it belongs to, so
    the page can be read as a list of calls to make rather than a list of files.
    """
    due = []
    for row in rows:
        for visit in visits.get(row.get("id", ""), []):
            if visit["due_this_week"] or visit["overdue"]:
                due.append({**visit, "supplier": row})
    due.sort(key=lambda visit: visit["follow_up_on"] or "")
    return due
