"""Content for the XpressTours booking site.

Prices are *from* rates per person sharing.
KES = Kenyan resident / citizen rate, USD = international visitor rate.
"""

import os

PACKAGES = [
    {
        "slug": "maasai-mara",
        "variant": "MARA-3D2N-ROAD-4X4",
        "nights": 2,
        "name": "Maasai Mara National Reserve",
        "region": "Narok, Rift Valley",
        "tagline": "The Greatest Show on Earth — and you have a front-row seat.",
        "duration": "3 days / 2 nights",
        "image": "mara-balloon.jpg",
        "kes": 43500,
        "usd": 1000,
        "alt": "Hot-air balloon drifting over the Maasai Mara at sunrise, with game scattered across the plains below",
        "summary": "Big Five game drives, the Great Migration and balloon safaris on Kenya's most famous plains.",
        "meta": "Three days in the Mara: Big Five game drives, Great Migration river crossings in season and an optional balloon safari.",
        "blurb": (
            "Between July and October the Mara becomes the stage for the Great Migration: more "
            "than a million wildebeest and zebra thundering across the plains, with lions, cheetahs "
            "and leopards never far behind. But the Mara is extraordinary in every month — big cat "
            "density that borders on unfair, balloon flights over a sea of gold at dawn, and Maasai "
            "communities whose hospitality is as much a part of the trip as the wildlife."
        ),
        "highlights": [
            "Big Five game drives with resident Maasai guide-trackers",
            "Great Migration river crossings (Jul–Oct) at the Mara River",
            "Sunrise hot-air balloon safari with bush breakfast",
            "Optional Maasai village visit and cultural exchange",
            "3, 4 and 5-day road or fly-in options",
        ],
        "best_time": "Jul–Oct for the migration · Jan–Mar for big cats and calving",
        "badge": "Most booked",
        # The price above is a lodge inside the reserve. Kicheche Bush Olare sits
        # in the conservancy next door and costs more, so it is offered as an
        # alternative we quote rather than folded into the published figure.
        "upgrade": {
            "title": "Prefer a conservancy camp?",
            "text": (
                "The price on this page is built on a full-board lodge inside the reserve. "
                "Kicheche Bush Olare, in the Olare Motorogi Conservancy on the reserve's "
                "western border, is the premium alternative we can book instead: six tents, "
                "its own game-viewing vehicles, off-road driving and no day-visitor traffic. "
                "It costs more than the lodge, so we quote it to your dates — ask us and we "
                "will price both for you."
            ),
        },
    },
    {
        "slug": "maasai-mara-budget",
        "variant": "MARA-BUDGET-3D2N",
        "nights": 2,
        "name": "Maasai Mara — Budget Camp",
        "region": "Narok, Rift Valley",
        "tagline": "The same reserve and the same gate, in a simple tent and a shared 4x4.",
        "duration": "3 days / 2 nights",
        "image": "mara.jpg",
        "kes": 34500,
        "usd": 654,
        "alt": "Tented camp on the edge of the Maasai Mara plains",
        "summary": "Three days in the Mara on a budget: a full-board tent outside the reserve, park fees included, and a seat in a shared safari vehicle.",
        "meta": "A budget Maasai Mara safari: full-board tented camp outside the reserve, park entry included, and a shared 4x4 from Nairobi.",
        "blurb": (
            "This is the Mara on a budget, so here is what that means before you book. "
            "You sleep outside the reserve, in a simple en-suite tent about two kilometres from "
            "Ololaimutia Gate, with hot water and three full-board meals a day. It is a camp, not "
            "a lodge: if you want a pool, a spa and a room you could spend an afternoon in, this "
            "is not that trip. "
            "You travel from Nairobi by road, five to six hours each way, and you do not have your "
            "own vehicle. You take a seat in a shared 4x4 with other guests and a driver-guide, "
            "which means the day belongs to the group: you leave when the vehicle leaves, you wait "
            "while someone else finishes a photograph, and you cannot decide at noon to stay with "
            "the lions for another hour. "
            "The trip also runs on fixed departure days — a shared vehicle has to fill before it goes "
            "— so your dates come with the trip rather than you picking them freely. "
            "What you do not give up is the reserve itself: the same plains, the same cats and the "
            "same river crossings, with park entry already inside the price. "
            "If you would rather have Ol Moran Tented Camp, the next camp along the same river, "
            "ask us — same price, a slightly bigger tent and a busier bar."
        ),
        "highlights": [
            "Full-board tented camp two kilometres from Ololaimutia Gate",
            "Maasai Mara park entry included in the price",
            "Shared 4x4 from Nairobi — no single-vehicle surcharge",
            "The same reserve, gates and game viewing as the lodge trips",
            "Ol Moran Tented Camp available on request at the same price",
        ],
        "best_time": "Jul–Oct for the migration · fixed departure days, so ask before booking",
        "badge": "Budget",
    },
    {
        "slug": "diani-mombasa",
        "variant": "DIANI-4D3N-SGR",
        "nights": 3,
        "name": "Diani Beach & Mombasa",
        "region": "Kwale & Mombasa, Coast",
        "tagline": "Thirty kilometres of white sand — and the Swahili old town where the coast's history began.",
        "duration": "4 days / 3 nights",
        "image": "diani.jpg",
        "kes": 27900,
        "usd": 470,
        "alt": "Aerial view of Diani Beach with a sailing dhow",
        "summary": "White sand and a reef lagoon on Diani, then Fort Jesus, the old town and a dhow sunset in Mombasa.",
        "meta": "Three nights on Diani's white sand, then Fort Jesus, the old town and a dhow sunset in Mombasa.",
        "blurb": (
            "Two trips in one, and we keep both halves in it. Diani is regularly voted Africa's "
            "leading beach destination — powder-white sand, turquoise water, and a reef that keeps "
            "the lagoon calm enough to swim in at any age. Then Mombasa, half an hour up the coast "
            "and four centuries back: Fort Jesus, built by the Portuguese in 1593 and fought over "
            "ever since, the carved doors and shaded balconies of the old town, the spice market, "
            "and a harbour where dhows still work the water. Three nights on the sand, and a full "
            "guided day in Mombasa — fort, lanes, market and a dhow sunset. It's an easy run from "
            "Nairobi on the SGR, or a one-hour flight if you'd rather save the day for the beach."
        ),
        "highlights": [
            "Three nights on Diani's sand and a full guided day in old Mombasa",
            "Fort Jesus and the old town heritage walk, carved doors and the spice market",
            "Dhow sunset cruise on Mombasa harbour, with a seafood grill",
            "Snorkelling, kitesurfing, deep-sea fishing and dhow cruises off Diani",
            "Wasini Island & Kisite-Mpunguti marine park day trip",
            "SGR or direct flight packages with all transfers included",
        ],
        "best_time": "Dec–Mar and Jul–Oct for calm seas and clear water",
        "badge": "Beach & heritage",
    },
    {
        "slug": "mombasa",
        "variant": "MOMBASA-3D2N-SGR",
        "nights": 2,
        "name": "Mombasa Island & North Coast",
        "region": "Mombasa, Coast",
        "tagline": "Fort Jesus, carved doors and a dhow sunset — the coast's oldest city, with the beach next door.",
        "duration": "3 days / 2 nights",
        "image": "mombasa.jpg",
        "alt": "Portuguese cannons in the courtyard of Fort Jesus, Mombasa",
        "credit": "Photo: Bahnfrend / Wikimedia Commons (CC BY-SA 4.0)",
        "summary": "Fort Jesus and the old town, a dhow sunset on the harbour and a slow day on the north coast beach.",
        "meta": "Two nights in old Mombasa: Fort Jesus, the spice market, a dhow sunset and a slow beach day at Bamburi.",
        "blurb": (
            "Mombasa is the coast's oldest city and a short break in its own right: Fort Jesus, built "
            "by the Portuguese in 1593 and fought over for four centuries, the carved doors and shaded "
            "balconies of the old town, the spice market, and a harbour where dhows still work the "
            "water. Two nights is enough for the fort and the lanes, a sunset sail and a seafood grill, "
            "plus a slow day on the north coast sand at Bamburi. The SGR lands you from Nairobi in the "
            "morning, or take the one-hour flight — either way, no car needed once you're there."
        ),
        "highlights": [
            "Fort Jesus and the old town heritage walk with a local guide",
            "Dhow sunset cruise on the harbour, with a seafood grill",
            "North coast beach day at Bamburi, and Haller Park if you want the animals",
            "Spice market, carved doors and the old town's coffee houses",
            "SGR or one-hour flight from Nairobi, with transfers at both ends",
        ],
        "best_time": "Jun–Oct and Dec–Mar for dry old-town mornings and calm seas",
        "badge": "City & beach",
        # Flat all year (db/seed_staycation_rates_flat.sql), so the card can
        # publish a from-price instead of "quote on request".
        "kes": 21900,
        "usd": 370,
    },
    {
        "slug": "amboseli",
        "variant": "AMBOSELI-3D2N-ROAD",
        "nights": 2,
        "name": "Amboseli National Park",
        "region": "Kajiado, Southern Kenya",
        "tagline": "Elephants the size of the sky, with Kilimanjaro as the backdrop.",
        "duration": "3 days / 2 nights",
        "image": "amboseli.jpg",
        "kes": 24900,
        "usd": 520,
        "alt": "Elephant herd beneath Mount Kilimanjaro in Amboseli National Park",
        "summary": "Big-tusker elephant families in open country, with Africa's highest mountain on the horizon.",
        "meta": "Elephant herds under Kilimanjaro: two nights of game drives with Africa's highest mountain on the horizon.",
        "blurb": (
            "Amboseli is where Kenya's postcards come from. Nowhere else do you get this close to "
            "big-tusker elephant families in open country with Africa's highest mountain filling the "
            "horizon. The park's swamps, fed by snowmelt from Kilimanjaro, pull in hippo, buffalo and "
            "predators — and the light at dawn and dusk here is the reason photographers keep coming back."
        ),
        "highlights": [
            "Iconic elephant families including some of Africa's last great tuskers",
            "Kilimanjaro views at sunrise and sunset",
            "Observation Hill panoramas and Maasai community visits",
            "Over 400 recorded bird species",
            "2 and 3-night road or fly-in packages from Nairobi",
        ],
        "best_time": "Jun–Oct and Jan–Feb for the clearest mountain views",
        "badge": None,
    },
    {
        "slug": "nakuru-naivasha",
        "variant": "NAKURU-3D2N-ROAD",
        "nights": 2,
        "name": "Lake Nakuru & Lake Naivasha",
        "region": "Rift Valley",
        "tagline": "Rift Valley lakes, pink horizons, and Hell's Gate on two wheels.",
        "duration": "3 days / 2 nights",
        "image": "nakuru.jpg",
        "kes": 21500,
        "usd": 430,
        "alt": "Flamingos in flight over Lake Nakuru with the Rift Valley escarpment behind",
        "summary": "Rhino country, flamingo lakes and a cycling safari through Hell's Gate gorge.",
        "meta": "Rhino in Lake Nakuru, a boat safari on Naivasha and a bicycle ride through Hell's Gate gorge.",
        "blurb": (
            "Two lakes, two completely different moods. Nakuru is a rhino stronghold — black and "
            "white rhino, Rothschild's giraffe and tree-climbing lions inside a compact park that's "
            "perfect for a short escape. Naivasha is the relaxed one: boat rides past hippo and fish "
            "eagles, Crescent Island walks among grazing wildlife, and Hell's Gate, where you can "
            "cycle between cliffs and hike the gorge that inspired The Lion King."
        ),
        "highlights": [
            "Rhino tracking in Lake Nakuru National Park",
            "Flamingo and birdlife along the Rift Valley soda lakes",
            "Boat safari and Crescent Island walking safari on Naivasha",
            "Hell's Gate cycling safari and Ol Njorowa gorge walk",
            "Weekend-friendly, 2.5 hours from Nairobi",
        ],
        "best_time": "Year-round · best birdlife Nov–Mar",
        "badge": "Best weekend",
    },
    {
        "slug": "samburu",
        "variant": "SAMBURU-4D3N-ROAD",
        "nights": 3,
        "name": "Samburu National Reserve",
        "region": "Samburu, Northern Kenya",
        "tagline": "The north, where the animals are as unusual as the landscape.",
        "duration": "4 days / 3 nights",
        "image": "samburu.jpg",
        "kes": 37500,
        "usd": 780,
        "alt": "Reticulated giraffe in Samburu National Reserve",
        "summary": "The Samburu Special Five, riverine elephant herds and a culture unlike anywhere else.",
        "meta": "Three nights up north for the Samburu Special Five, river elephants and Samburu culture.",
        "blurb": (
            "Cross the Equator and Kenya changes. Samburu is dry, dramatic and quietly wild — doum "
            "palms along the Ewaso Ng'iro river, red dust, and the Samburu Special Five: Grevy's "
            "zebra, reticulated giraffe, gerenuk, Beisa oryx and Somali ostrich, found almost nowhere "
            "else in the country. Elephant herds here are famously relaxed, lions follow the river, "
            "and the Samburu people remain among the most striking cultures in East Africa."
        ),
        "highlights": [
            "Samburu Special Five and big cat tracking along the river",
            "Cultural visits with Samburu communities and the singing wells",
            "Combine with Ol Pejeta for rhino and chimpanzee sanctuaries",
            "Small, intimate camps with excellent guides",
            "3-night packages, road or fly-in via Nairobi",
        ],
        "best_time": "Jun–Oct and Dec–Mar · dry season game viewing",
        "badge": None,
    },
    {
        "slug": "mount-kenya-laikipia",
        "variant": "MK-LAIKIPIA-4D3N-ROAD",
        "nights": 3,
        "name": "Mount Kenya & Laikipia",
        "region": "Central Highlands",
        "tagline": "Summit the second-highest mountain in Africa. Or just admire it from a very good chair.",
        "duration": "4 days / 3 nights",
        "image": "mount-kenya.jpg",
        "kes": 44000,
        "usd": 940,
        "alt": "Mount Kenya peaks at sunrise above the moorland",
        "summary": "Point Lenana summit treks and private conservancies with rhino, horse and camel safaris.",
        "meta": "Point Lenana summit treks on Mount Kenya, and Laikipia conservancies with rhino and camel safaris.",
        "blurb": (
            "Point Lenana sits at 4,985 metres — a non-technical summit that rewards hikers with a "
            "sunrise above the clouds and a story they'll tell for years. Below the peaks, Laikipia is "
            "Kenya's conservation heartland: vast private conservancies where rhino, elephant and wild "
            "dog are protected, and where you can track wildlife on foot, on horseback or from a camel. "
            "This is safari for people who'd rather do than drive."
        ),
        "highlights": [
            "4–5 day Sirimon or Chogoria summit treks with guides and porters",
            "Day hikes, forest walks and high-altitude acclimatisation",
            "Laikipia conservancy safaris: rhino tracking, horse and camel safaris",
            "Luxury lodges and eco-camps on private conservancies",
            "Community and conservation experiences",
        ],
        "best_time": "Jan–Feb and Jun–Oct for trekking conditions",
        "badge": "For adventurers",
    },
    {
        "slug": "lamu",
        "variant": "LAMU-4D3N-FLY",
        "nights": 3,
        "name": "Lamu Island",
        "region": "Lamu, North Coast",
        "tagline": "Seven hundred years of Swahili history, and no cars to interrupt it.",
        "duration": "4 days / 3 nights",
        "image": "lamu.jpg",
        "kes": 29500,
        "usd": 560,
        "alt": "Dhow sailing past Shela beach on Lamu Island at sunset",
        "summary": "A UNESCO stone town, dhow cruises and the kind of quiet you can't book anywhere else.",
        "meta": "Three nights in Lamu's UNESCO stone town: dhow cruises, Shela beach and quiet, car-free streets.",
        "blurb": (
            "Lamu is Kenya's slowest place, and that is the entire point. Donkeys and dhows do the "
            "moving here. Lamu Old Town is a UNESCO World Heritage Site of coral-stone houses, carved "
            "doors and shaded courtyards, backed by the endless white sand of Shela beach. Days go: "
            "swim, sail, eat seafood, repeat. Add a sunset dhow cruise and you'll understand why people "
            "arrive for three nights and stay for ten."
        ),
        "highlights": [
            "Lamu Old Town heritage walk and Swahili architecture",
            "Sunset and full-day dhow cruises with snorkelling",
            "Shela beach and Takwa ruins excursion",
            "Boutique guesthouses and private Swahili house rentals",
            "Flights from Nairobi Wilson via Manda, with boat transfers",
        ],
        "best_time": "Jun–Oct and Dec–Mar · avoid the long rains in April–May",
        "badge": "Honeymoon favourite",
    },
    {
        "slug": "nairobi",
        "variant": "NAIROBI-1D-DAY",
        "nights": 0,
        "name": "Nairobi",
        "region": "Nairobi County",
        "tagline": "The only capital city with a national park in its backyard.",
        "duration": "1 day",
        "image": "nairobi.jpg",
        "kes": 6900,
        "usd": 115,
        "alt": "Rothschild's giraffe at the Giraffe Centre with Nairobi in the background",
        "summary": "Rhino against a skyline, hand-fed giraffe, Karen Blixen and a bike ride through Karura Forest.",
        "meta": "One day in Nairobi: rhino against the skyline, hand-fed giraffe and a bike ride through Karura Forest.",
        "blurb": (
            "Give Nairobi a day and it gives you rhino against a skyline of towers. Nairobi National "
            "Park sits minutes from the city centre — lions, giraffe and black rhino with office blocks "
            "on the horizon. Pair it with the Giraffe Centre, where you hand-feed Rothschild's giraffe "
            "at eye level, and the Karen Blixen Museum, the farmhouse where Out of Africa was written. "
            "Then swap the vehicle for a bike: Karura Forest is a thousand hectares of indigenous "
            "forest on Limuru Road, with singletrack trails under the canopy, a waterfall, the Mau Mau "
            "caves and a river you can hear before you see it. Hire a bike at the gate and ride for an "
            "hour or the whole afternoon — it is the calmest way to end a day in this city. "
            "It's the perfect first or last day in Kenya, and it works beautifully as a layover."
        ),
        "highlights": [
            "Half or full-day Nairobi National Park game drive",
            "Giraffe Centre, Sheldrick elephant orphanage and Karen Blixen Museum",
            "Bike ride through Karura Forest: singletrack trails, the waterfall and the Mau Mau caves "
            "(bikes hired at the gate)",
            "Nairobi city tour: KICC, Maasai Market, Kazuri beads",
            "Layover and transit packages with airport transfers",
            "Private vehicle and guide with flexible start times",
        ],
        "best_time": "Year-round · book ahead for the elephant orphanage",
        "badge": "Layover friendly",
    },
    {
        "slug": "naivasha",
        "variant": "NAIVASHA-2D1N-ROAD",
        "nights": 1,
        "name": "Lake Naivasha",
        "region": "Nakuru County, Rift Valley",
        "tagline": "Hippos at breakfast, Hell's Gate on two wheels, and 90 minutes from Nairobi.",
        "duration": "2 days / 1 night",
        "image": "naivasha.jpg",
        "kes": 13900,
        "usd": 255,
        "alt": "A zebra grazing beneath yellow-barked acacia trees on Crescent Island, Lake Naivasha",
        "credit": "Photo: Nina R / Wikimedia Commons (CC BY 2.0)",
        "summary": "A proper weekend away without a flight: boat safari, a walking safari on Crescent Island and a bicycle ride through Hell's Gate.",
        "meta": "A weekend at Lake Naivasha: hippos by boat, Crescent Island on foot and Hell's Gate by bicycle.",
        "blurb": (
            "Naivasha is the easiest escape in Kenya — far enough that the city lets go, close enough "
            "that you are at the lodge before lunch. You come for the water: a boat safari past "
            "hippo pods and fish eagles, then a guided walk on Crescent Island where giraffe, zebra "
            "and wildebeest wander with no predators at all. Next door, Hell's Gate can be done on a "
            "bicycle between cliffs and steam vents, with the Ol Njorowa gorge cut through the middle "
            "of it. Sleep on the lake edge, wake up to hippos honking, and be back in Nairobi for "
            "Sunday evening."
        ),
        "highlights": [
            "Boat safari past hippo pods and fish eagles on Lake Naivasha",
            "Crescent Island walking safari — giraffe and zebra on the waterline",
            "Hell's Gate cycling safari and the Ol Njorowa gorge walk",
            "Lake-edge lodge with dinner, breakfast and a late checkout",
            "Door-to-door road transfer from Nairobi, about 90 minutes each way",
        ],
        "best_time": "Year-round · best birdlife Nov–Mar; the lake is greenest Jun–Aug",
        "badge": "Staycation",
    },
    {
        "slug": "nanyuki",
        "variant": "NANYUKI-3D2N-ROAD",
        "nights": 2,
        "name": "Nanyuki & Mount Kenya",
        "region": "Laikipia County, Mount Kenya",
        "tagline": "Mount Kenya out of one window, rhino out of the other — and the Equator at your feet.",
        "duration": "3 days / 2 nights",
        "image": "nanyuki.jpg",
        "kes": 26500,
        "usd": 480,
        "alt": "Mount Kenya rising behind forest above Nanyuki town",
        "credit": "Photo: Don Elvis Muraya / Wikimedia Commons (CC BY-SA 4.0)",
        "summary": "Mount Kenya views, Ol Pejeta's rhino conservancy and chimpanzee sanctuary, and the Ngare Ndare forest canopy walk.",
        "meta": "Two nights in Nanyuki: Ol Pejeta's rhino, the Sweetwaters chimps and the Ngare Ndare forest canopy walk.",
        "blurb": (
            "Nanyuki sits where the highlands start climbing towards Africa's second-highest mountain, "
            "and it is the best base in Kenya for a short conservation safari. Ol Pejeta Conservancy "
            "next door holds the largest black rhino population in East Africa, a boma of rescued "
            "chimpanzees at Sweetwaters, and lions on the open plains. Add the Ngare Ndare forest, "
            "where a canopy walkway crosses old cedar trees and blue pools form under the waterfalls, "
            "and you have a weekend that feels like three holidays. On a clear morning Mount Kenya "
            "fills the sky from the middle of town."
        ),
        "highlights": [
            "Ol Pejeta Conservancy: black and white rhino, lion and a day with the rangers",
            "Sweetwaters chimpanzee sanctuary and the resident orphaned chimpanzee troop",
            "Ngare Ndare forest canopy walk and waterfall swims",
            "Mount Kenya views and a photo at the Equator crossing",
            "Farm-to-table lunches and a Nanyuki town morning at the market",
        ],
        "best_time": "Jan–Feb and Jun–Oct for the clearest mountain views and dry tracks",
        "badge": "Staycation",
    },
    {
        "slug": "nanyuki-kicheche",
        "variant": "NANYUKI-KICHECHE-3D2N",
        "nights": 2,
        "name": "Nanyuki — Kicheche Laikipia",
        "region": "Ol Pejeta Conservancy, Laikipia",
        "tagline": "Six tents inside Ol Pejeta's wilderness zone, the mountain behind you and a waterhole in front.",
        "duration": "3 days / 2 nights",
        "image": "kicheche-laikipia-exterior.jpg",
        "kes": 258600,
        "usd": 2000,
        "alt": "Kicheche Laikipia's canvas tents under acacia trees at dusk",
        "credit": "Photo: Kicheche Laikipia",
        "summary": "A small, quiet camp inside Ol Pejeta: full board, a private guide, night drives and canoeing, with the conservancy fee in the price.",
        "meta": "Two nights at Kicheche Laikipia in Ol Pejeta: six tents, a private guide, night drives and the last two northern white rhinos.",
        "blurb": (
            "Kicheche Laikipia is six tents beside a dam in the wilderness zone of Ol Pejeta, where "
            "fewer vehicles are allowed and the guiding is the point rather than the chandeliers. "
            "Full board, drinks, shared and night drives, escorted walks, canoeing and mountain biking "
            "are all inside the rate, and the conservancy fee is inside ours. It sits at the foot of "
            "Mount Kenya, twenty minutes from Nanyuki town, and close enough that a third day is worth "
            "arguing for. The camp is at 6,000 feet (1,829 m) inside the 90,000-acre conservancy — "
            "mornings are cool and clear rather than hot — and half an hour from Nanyuki airstrip. "
            "Lunch is served al fresco under the acacias, with elephants often at the waterhole in front."
        ),
        "highlights": [
            "Six tents only, in Ol Pejeta's quieter wilderness zone",
            "Five standard tents and one family suite, all facing the camp waterhole",
            "Night drives, escorted walks, canoeing and mountain biking included",
            "The last two northern white rhinos and East Africa's largest black rhino population",
            "Sweetwaters chimpanzee sanctuary a short drive away",
            "24-hour solar power, WiFi and charging points in every tent",
            "Add-ons to ask for: meeting the two northern white rhinos, Ol Pejeta's K9 dog-tracking, a Mount Kenya day hike or the Ngare Ndare forest",
            "Full board with drinks, and the conservancy fee already in the price",
        ],
        "best_time": "Regular Mar–Jun and Nov–mid Dec · peak Jul–Oct and the festive fortnight · closed 10 Apr–22 May",
        "badge": "Premium",
        "closed_ranges": [("2026-04-10", "2026-05-22"), ("2027-04-10", "2027-05-22")],
    },
    {
        "slug": "ngong-hills",
        "variant": "NGONG-1D-HIKE",
        "nights": 0,
        "name": "Ngong Hills",
        "region": "Kajiado County, Rift Valley",
        "tagline": "Four summits above Nairobi, wind turbines on the skyline and a picnic with a view to Kilimanjaro.",
        "duration": "1 day",
        "image": "ngong.jpg",
        "kes": 6900,
        "usd": 130,
        "alt": "Wind turbines along the green ridge of the Ngong Hills under a blue sky",
        "credit": "Photo: Singularity Preparation / Wikimedia Commons (CC BY-SA 4.0)",
        "summary": "A guided ridge hike an hour from the city: four peaks, Kajiado views and a sundowner on the last one.",
        "meta": "A guided ridge hike an hour from Nairobi: four Ngong summits, Rift Valley views and a picnic on top.",
        "blurb": (
            "The Ngong Hills are the ridge you see on every Nairobi postcard — four green summits "
            "running south towards Kajiado, with the wind farm standing along the spine and the Rift "
            "Valley falling away on the far side. You climb early, before the heat, walk the crest from "
            "peak to peak, and stop where the whole of Nairobi sits in the haze behind you and "
            "Kilimanjaro shows on a clear morning ahead. It is a real walk rather than a stroll — "
            "about four to five hours on the ridge — but the pace is yours, the guide carries the "
            "flask, and the day ends with a late lunch on the way back. No flight, no packing, home "
            "for dinner."
        ),
        "highlights": [
            "Guided ridge walk over the four Ngong summits with a local guide",
            "Wind farm, Kajiado plains and Rift Valley views on both sides of the ridge",
            "Early start so the climb happens before the midday heat",
            "Picnic and flask at the high point, with Kilimanjaro on a clear day",
            "Door-to-door transfer from Nairobi, about an hour each way",
        ],
        "best_time": "Jun–Oct and Jan–Mar · start by 07:00, the ridge bakes by midday",
        "badge": "Day trip",
    },
    {
        "slug": "machakos",
        "variant": "MACHAKOS-2D1N-ROAD",
        "nights": 1,
        "name": "Machakos & Mua Hills",
        "region": "Machakos County, Eastern Kenya",
        "tagline": "Green hills an hour down Mombasa Road, and a town that was a capital before Nairobi was.",
        "duration": "2 days / 1 night",
        "image": "machakos.jpg",
        "kes": 12900,
        "usd": 240,
        "alt": "Green hills and farmland around Machakos seen from the air",
        "credit": "Photo: Phillip Muema / Wikimedia Commons (CC BY-SA 4.0)",
        "summary": "People's Park, the Mua Hills viewpoint, an Iveti forest walk and a proper market morning.",
        "meta": "A night in Machakos: People's Park, the Mua Hills viewpoint, an Iveti forest walk and a market morning.",
        "blurb": (
            "Machakos is the easy escape nobody in Nairobi remembers. An hour down Mombasa Road and "
            "the land lifts into green hills, cooler than the city and far quieter. The town itself is "
            "one of Kenya's oldest administrative centres, with a wide market, old colonial buildings "
            "and People's Park — a landscaped garden with a fountain, an arch and lawns that children "
            "can actually run on. Above it, Mua Hills gives you the view back over the whole valley, "
            "and a walk into the Iveti forest gets you under old trees and past small farms. Sleep "
            "one night, wake to a market morning, and be home before Sunday lunch."
        ),
        "highlights": [
            "People's Park: gardens, fountain and space for the children to run",
            "Mua Hills viewpoint over the Machakos valley and the Iveti hills",
            "Guided walk in the Iveti forest with a local guide",
            "Saturday market morning — fruit, vegetables and craft stalls",
            "One-hour road transfer from Nairobi on Mombasa Road",
        ],
        "best_time": "Year-round · clearest views Jun–Sep and Jan–Feb",
        "badge": "Staycation",
    },
    {
        "slug": "limuru",
        "variant": "LIMURU-2D1N-ROAD",
        "nights": 1,
        "name": "Limuru & Tigoni",
        "region": "Kiambu County, Central Highlands",
        "tagline": "Tea fields, cold mornings and a lake the city forgets about — 45 minutes from Nairobi.",
        "duration": "2 days / 1 night",
        "image": "limuru.jpg",
        "kes": 13500,
        "usd": 250,
        "alt": "A road winding through green tea fields and tall trees in Limuru",
        "credit": "Photo: Faith Mwanyolo / Wikimedia Commons (CC BY-SA 4.0)",
        "summary": "A tea-estate walk and tasting, Lake Tigoni, Brackenhurst forest and a farm lunch in the highlands.",
        "meta": "A highlands weekend in Limuru: a tea-estate walk and tasting, Lake Tigoni, forest trails and a farm lunch.",
        "blurb": (
            "Limuru sits high enough that the mornings are cold and the tea grows in neat green rows "
            "all the way to the skyline. This is a gentle weekend: a walk through a working tea estate "
            "with someone who can tell you what happens between the bush and the cup, a tasting at "
            "the end of it, and lunch from a farm kitchen. Lake Tigoni is a short drive away, quiet "
            "and ringed with trees, and the Brackenhurst forest trails suit anyone who wants an hour "
            "under canopy. It is close enough for a Friday-night dash and different enough that you "
            "forget Nairobi is 30 kilometres behind you."
        ),
        "highlights": [
            "Guided tea-estate walk and a tasting at a Tigoni tea farm",
            "Lake Tigoni — a quiet shoreline walk and birdlife",
            "Brackenhurst forest trails and the old colonial gardens",
            "Farm-to-table lunch and a highlands dinner at the guesthouse",
            "45-minute road transfer from Nairobi, no flight needed",
        ],
        "best_time": "Year-round · misty mornings Jun–Aug, greenest after the long rains",
        "badge": "Staycation",
    },
]

PACKAGE_BY_SLUG = {p["slug"]: p for p in PACKAGES}

# The staycation shortlist: a day out or a single night, no flight needed.
# Derived from the packages themselves so it can never drift out of date.
SHORT_ESCAPES = sorted(
    (p for p in PACKAGES if p["nights"] <= 1),
    key=lambda p: (p["nights"], PACKAGES.index(p)),
)

SERVICES = [
    {"slug": "package", "label": "A safari package", "note": "One of the trips below"},
    {"slug": "flight", "label": "Domestic flight", "note": "Wilson to the Mara, Diani, Lamu & more"},
    {"slug": "international", "label": "International flight", "note": "Into Nairobi or Mombasa"},
    {"slug": "sgr", "label": "SGR train ticket", "note": "Nairobi–Mombasa, or the weekend Suswa train"},
    {"slug": "transfer", "label": "Airport transfer", "note": "Private, meet-and-greet at JKIA"},
    {"slug": "custom", "label": "Custom itinerary", "note": "Honeymoon, group or multi-stop"},
]

SERVICE_BY_SLUG = {s["slug"]: s for s in SERVICES}

INCLUDED = [
    "Accommodation in the lodges or camps described",
    "Meals as specified on your itinerary",
    "Park and conservancy fees at your resident or non-resident rate",
    "Professional driver-guide and safari vehicle with a window seat",
    "Bottled water on all game drives",
    "24/7 support from our team in Kenya",
]

NOT_INCLUDED = [
    "International flights, visas and travel insurance",
    "Drinks, tips and items of a personal nature",
    "Optional extras such as the balloon safari",
    "Single supplements and peak-season surcharges",
]

FAQS = [
    (
        "Do I pay a deposit to book?",
        "No payment is taken on this form. We reply with a full quote and itinerary first, then "
        "confirm your booking with a 30% deposit and the balance due 30 days before travel.",
    ),
    (
        "Can Kenyan residents pay in shillings?",
        "Yes. Resident rates are quoted in KES and use citizen/resident park fees — bring your ID or "
        "work permit to the gate. International visitors are quoted in USD with non-resident fees included.",
    ),
    (
        "How early should I book the SGR or a flight?",
        "SGR seats and Mara airstrip flights sell out weeks ahead in peak season. Book 4–6 weeks out "
        "for the best choice of departure, and 3 months ahead for July to October.",
    ),
    (
        "Are the prices per person?",
        "Yes — all prices shown are from-rates per person sharing a room. Children under 12 travel at "
        "60% of the adult rate on most packages.",
    ),
    (
        "What if my dates change?",
        "Tell us as early as you can. Flights and SGR tickets follow airline and Kenya Railways rules; "
        "safari lodges are usually flexible up to 45 days before travel.",
    ),
]

WHY_US = [
    ("Local expertise", "Kenyan guides and destination specialists — we've slept in the camps we sell."),
    ("Transparent pricing", "Park fees included, no surprises at the gate, resident and visitor rates shown side by side."),
    ("One team, one invoice", "Flights, SGR, transfers and safari booked together so nothing falls between the gaps."),
    ("Real 24/7 support", "A human on WhatsApp from the moment you land until the moment you fly home."),
]

STEPS = [
    ("01", "Tell us your dates", "Pick a package or just send us the shape of your trip. It takes two minutes."),
    ("02", "Get a real itinerary", "A specialist replies within 24 hours with a day-by-day plan and a fixed quote."),
    ("03", "Pay and travel", "Confirm with a 30% deposit. We ticket everything and meet you at the airport."),
]


# Three photographs per destination: the existing hero image plus two scenes
# that show something different about the place.
GALLERY = {
    "maasai-mara": [
        # The balloon is the package hero, so it is not repeated here.
        {"image": "mara-2.jpg", "alt": "Wildebeest crossing the Mara River",
         "caption": "River crossings, July to October"},
        # Kicheche Bush Olare — the conservancy camp offered as the upgrade. Its
        # own camp photography, credited; the frames with guests or staff serving
        # were left out.
        {"image": "kicheche-bush-olare-lounge-exterior.jpg",
         "alt": "Kicheche Bush Olare's lounge deck lit at dusk, looking out over the Olare Motorogi plains",
         "caption": "Kicheche Bush Olare at dusk — the conservancy camp we can book instead of the lodge",
         "credit": "Photo: Kicheche Bush Olare"},
        {"image": "kicheche-bush-olare-lounge.jpg",
         "alt": "Armchairs, rugs and a drinks table inside Kicheche Bush Olare's lounge and dining tent",
         "caption": "Bush Olare's lounge and dining tent, open to the plains",
         "credit": "Photo: Kicheche Bush Olare"},
        {"image": "kicheche-bush-olare-tent.jpg",
         "alt": "A double bed in a Kicheche Bush Olare tent, with the conservancy framed by the canvas",
         "caption": "A Bush Olare tent: canvas on three sides, the conservancy on the fourth",
         "credit": "Photo: Kicheche Bush Olare"},
        {"image": "kicheche-bush-olare-twin-tent.jpg",
         "alt": "Twin beds, woven rugs and a wardrobe in one of Kicheche Bush Olare's tents",
         "caption": "The twin tent, for two friends or children on their own beds",
         "credit": "Photo: Kicheche Bush Olare"},
        {"image": "kicheche-bush-olare-family-suite.jpg",
         "alt": "The family suite at Kicheche Bush Olare with a double bed and a seating corner",
         "caption": "The family suite: two bedrooms joined by their own lounge",
         "credit": "Photo: Kicheche Bush Olare"},
        {"image": "kicheche-bush-olare-bathroom.jpg",
         "alt": "The en-suite bathroom behind canvas in a Kicheche Bush Olare tent",
         "caption": "En-suite bathrooms, hot water and a shower that looks out over the bush",
         "credit": "Photo: Kicheche Bush Olare"},
    ],
    "diani-mombasa": [
        {"image": "diani-1.jpg", "alt": "Palm trees and loungers on Diani Beach",
         "caption": "Barefoot afternoons on Diani"},
        {"image": "diani-2.jpg", "alt": "Kitesurfer on turquoise water off Diani",
         "caption": "Kitesurfing, snorkelling, dhow cruises"},
        {"image": "mombasa.jpg",
         "alt": "Portuguese cannons in the courtyard of Fort Jesus, Mombasa",
         "caption": "Fort Jesus, and the cannons that guarded the harbour",
         "credit": "Photo: Bahnfrend / Wikimedia Commons (CC BY-SA 4.0)"},
        {"image": "mombasa-1.jpg",
         "alt": "A sunny street of yellow shopfronts and balconies in Mombasa old town",
         "caption": "Old town lanes, five minutes from the fort",
         "credit": "Photo: Evans Omondi Otieno / Wikimedia Commons (CC BY-SA 4.0)"},
        {"image": "mombasa-2.jpg",
         "alt": "Fishing boats on the water beside Mombasa island, with the city behind",
         "caption": "The harbour, from the old town",
         "credit": "Photo: Martin Chomba / Wikimedia Commons (CC BY-SA 4.0)"},
    ],
    "mombasa": [
        {"image": "mombasa-1.jpg",
         "alt": "A sunny street of yellow shopfronts and balconies in Mombasa old town",
         "caption": "Old town lanes, five minutes from the fort",
         "credit": "Photo: Evans Omondi Otieno / Wikimedia Commons (CC BY-SA 4.0)"},
        {"image": "mombasa-2.jpg",
         "alt": "Fishing boats on the water beside Mombasa island, with the city behind",
         "caption": "The harbour, from the old town",
         "credit": "Photo: Martin Chomba / Wikimedia Commons (CC BY-SA 4.0)"},
    ],
    "amboseli": [
        {"image": "amboseli-1.jpg", "alt": "Elephant mother and calf in Amboseli",
         "caption": "Families with calves, up close"},
        {"image": "amboseli-2.jpg", "alt": "Maasai guide beside a safari vehicle below Kilimanjaro",
         "caption": "Guide-trackers who read the plains"},
    ],
    "nakuru-naivasha": [
        {"image": "nakuru-1.jpg", "alt": "White rhino grazing in Lake Nakuru National Park",
         "caption": "Rhino country"},
        {"image": "nakuru-2.jpg", "alt": "Cyclists in the gorge at Hell's Gate",
         "caption": "Hell's Gate by bicycle"},
    ],
    "samburu": [
        {"image": "samburu-1.jpg", "alt": "Grevy's zebra in Samburu",
         "caption": "Grevy's zebra, one of the Special Five"},
        {"image": "samburu-2.jpg", "alt": "Samburu community at a singing well",
         "caption": "Singing wells and Samburu hospitality"},
    ],
    "mount-kenya-laikipia": [
        {"image": "mount-kenya-1.jpg", "alt": "Hikers on the Mount Kenya summit ridge at sunrise",
         "caption": "Point Lenana, 4,985 m"},
        {"image": "mount-kenya-2.jpg", "alt": "Horseback safari on the Laikipia plateau",
         "caption": "Laikipia on horseback"},
    ],
    "lamu": [
        {"image": "lamu-1.jpg", "alt": "Carved doors and alley in Lamu Old Town",
         "caption": "Seven centuries of Swahili stone town"},
        {"image": "lamu-2.jpg", "alt": "White sand and palms at Shela beach, Lamu",
         "caption": "Shela beach, no cars, no hurry"},
    ],
    "nairobi": [
        {"image": "nairobi-1.jpg",
         "alt": "The Kenyatta International Convention Centre tower above its plaza in Nairobi city centre",
         "caption": "KICC and the city centre",
         "credit": "Photo: Francis Akuka / Wikimedia Commons (CC0)"},
        {"image": "nairobi-2.jpg", "alt": "Baby elephants at the Sheldrick Wildlife Trust",
         "caption": "Elephant orphanage, 11am daily"},
        {"image": "nairobi-3.jpg",
         "alt": "A mountain bike left across a red dirt trail in the pine plantation at Karura Forest",
         "caption": "Bikes on the singletrack in Karura's pine plantation",
         "credit": "Photo: Jaykwe / Wikimedia Commons (CC BY-SA 4.0)"},
        {"image": "nairobi-4.jpg",
         "alt": "The Karura River running brown between forest banks, with a footbridge and wooden steps",
         "caption": "The Karura River, a few pedal strokes from the waterfall",
         "credit": "Photo: Kaethe17 / Wikimedia Commons (CC BY 4.0)"},
        {"image": "nairobi-5.jpg",
         "alt": "The sandy floor and rock roof inside one of the Mau Mau caves in Karura Forest",
         "caption": "Inside the Mau Mau caves — leave the bikes at the entrance",
         "credit": "Photo: Omar David Sandoval Sida / Wikimedia Commons (CC BY-SA 4.0)"},
    ],
    "naivasha": [
        {"image": "naivasha-1.jpg",
         "alt": "Hippos standing in the shallow water at Lake Naivasha",
         "caption": "Hippo pods along the shoreline, seen from the boat",
         "credit": "Photo: Daniel Case / Wikimedia Commons (CC BY-SA 4.0)"},
        {"image": "naivasha-2.jpg",
         "alt": "Cliffs and rock towers in Hell's Gate National Park",
         "caption": "Hell's Gate — cycle the gorge, walk the canyon",
         "credit": "Photo: Superchilum / Wikimedia Commons (CC BY-SA 4.0)"},
    ],
    "ngong-hills": [
        {"image": "ngong-1.jpg",
         "alt": "Wind turbines on the ridge of the Ngong Hills with walkers and parked cars below",
         "caption": "The ridge walk, with the wind farm along the spine",
         "credit": "Photo: safaritravelplus / Wikimedia Commons (CC0)"},
        {"image": "ngong-2.jpg",
         "alt": "The sun setting behind the Ngong Hills seen from the Nairobi side",
         "caption": "Sundown over the ridge, the view from the Nairobi side",
         "credit": "Photo: Stefan Magdalinski / Wikimedia Commons (CC BY 2.0)"},
    ],
    "machakos": [
        {"image": "machakos-1.jpg",
         "alt": "The flower-covered arch and fountain at the entrance to Machakos People's Park",
         "caption": "People's Park — lawns, fountain and the arch",
         "credit": "Photo: Nairobi123 / Wikimedia Commons (CC BY-SA 4.0)"},
        {"image": "machakos-2.jpg",
         "alt": "Green farmland and hills seen from the Mua Hills above Machakos",
         "caption": "The view back over the valley from Mua Hills",
         "credit": "Photo: Mugambeeh / Wikimedia Commons (CC BY-SA 4.0)"},
    ],
    "limuru": [
        {"image": "limuru-1.jpg",
         "alt": "Close-up of bright green tea bushes on a Limuru tea farm",
         "caption": "A working tea estate — walk it, then taste it",
         "credit": "Photo: SeanTwice / Wikimedia Commons (CC0)"},
        {"image": "limuru-2.jpg",
         "alt": "Still water and trees reflected in Lake Tigoni near Limuru",
         "caption": "Lake Tigoni, quiet and ringed with trees",
         "credit": "Photo: Ronsenseii / Wikimedia Commons (CC BY-SA 4.0)"},
        {"image": "limuru-3.jpg",
         "alt": "A road curving through tea fields and tall trees in Limuru",
         "caption": "The drive between the tea farms, 45 minutes from Nairobi",
         "credit": "Photo: Antony Trivet / Wikimedia Commons (CC BY-SA 4.0)"},
    ],
    "nanyuki": [
        {"image": "nanyuki-1.jpg",
         "alt": "A herd of impala grazing on the grassland at Ol Pejeta Conservancy",
         "caption": "Ol Pejeta, a rhino conservancy that also runs a chimpanzee sanctuary",
         "credit": "Photo: Ray in Manila / Wikimedia Commons (CC BY 2.0)"},
        {"image": "nanyuki-2.jpg",
         "alt": "Zebra grazing on green grass at Ol Pejeta Conservancy near Nanyuki",
         "caption": "Game drives a short drive from Nanyuki town",
         "credit": "Photo: Kibengado / Wikimedia Commons (CC0)"},
        {"image": "kicheche-laikipia-mt-kenya.jpg",
         "alt": "Mount Kenya in silhouette at sunset with giraffe on the plain below",
         "caption": "Mount Kenya from the Laikipia plains at last light",
         "credit": "Photo: Paul Goldstein / Kicheche Laikipia"},
        {"image": "ol-pejeta-rhinos.jpg",
         "alt": "Two white rhino grazing among whistling thorn on the Ol Pejeta plains",
         "caption": "White rhino on Ol Pejeta, a short drive from Nanyuki town",
         "credit": "Photo: Kicheche Laikipia"},
    ],
    "nanyuki-kicheche": [
        {"image": "kicheche-laikipia-exterior.jpg",
         "alt": "Kicheche Laikipia's canvas tents under old trees at dusk, with lanterns lit",
         "caption": "The camp at dusk: six canvas tents under the trees, fires lit",
         "credit": "Photo: Kicheche Laikipia"},
        {"image": "kicheche-laikipia-tent.jpg",
         "alt": "Inside a Kicheche Laikipia family tent with made-up beds and canvas walls",
         "caption": "Inside the family tent, with the forest right outside the canvas",
         "credit": "Photo: Kicheche Laikipia"},
        {"image": "kicheche-laikipia-lounge.jpg",
         "alt": "The open-sided lounge and dining tent at Kicheche Laikipia",
         "caption": "Lounge and dining under one canvas roof, open to the waterhole",
         "credit": "Photo: Kicheche Laikipia"},
        {"image": "kicheche-laikipia-bathroom.jpg",
         "alt": "En-suite tented bathroom with twin stone basins and a mirror",
         "caption": "En-suite bathrooms: hot showers, twin basins, running water",
         "credit": "Photo: Kicheche Laikipia"},
        {"image": "kicheche-laikipia-dining-exterior.jpg",
         "alt": "The main mess tent at Kicheche Laikipia seen through acacia trees at dusk",
         "caption": "Dinner under the acacias, twenty minutes from Nanyuki town",
         "credit": "Photo: Kicheche Laikipia"},
        {"image": "kicheche-laikipia-mt-kenya.jpg",
         "alt": "Mount Kenya in silhouette at sunset with giraffe on the plain below",
         "caption": "Mount Kenya at sunset, seen from the conservancy",
         "credit": "Photo: Paul Goldstein / Kicheche Laikipia"},
        {"image": "ol-pejeta-rhinos.jpg",
         "alt": "Two white rhino grazing among whistling thorn on the Ol Pejeta plains",
         "caption": "Rhino on the conservancy — East Africa's largest black rhino population",
         "credit": "Photo: Kicheche Laikipia"},
    ],
}

_IMG_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static", "img")
for _pkg in PACKAGES:
    # Only offer photos that are actually on disk, so a missing file never
    # shows a broken tile.
    _pkg["gallery"] = [
        photo
        for photo in GALLERY.get(_pkg["slug"], [])
        if os.path.exists(os.path.join(_IMG_DIR, photo["image"]))
    ]


# ---------------------------------------------------------------------------
# Booking form choices — kept here so the form, the stored record and the
# team's emails all speak the same language.
PICKUP_POINTS = [
    "JKIA — Nairobi airport (arrivals)",
    "Wilson Airport — Nairobi",
    "Nairobi hotel or residence",
    "SGR Nairobi Terminus",
    "Moi International Airport — Mombasa",
    "Ukunda / Diani airstrip",
    "Namanga border post",
    "Not sure yet — advise me",
]

# Where each pickup point actually is, so the driver and the guest both get a
# pin instead of a description. These are the landmarks as Google Maps knows
# them; correct one by pasting a fresh "lat,lng" from Maps. An empty value
# means "no fixed point" — the office agrees the exact spot with the guest.
PICKUP_COORDS = {
    "JKIA — Nairobi airport (arrivals)": "-1.319200,36.927800",
    "Wilson Airport — Nairobi": "-1.321700,36.814800",
    "Nairobi hotel or residence": "",
    "SGR Nairobi Terminus": "-1.413300,36.951500",
    "Moi International Airport — Mombasa": "-4.034800,39.594200",
    "Ukunda / Diani airstrip": "-4.293200,39.571000",
    "Namanga border post": "-2.551500,36.784300",
    "Not sure yet — advise me": "",
}

# The cabins an airline sells on a jet. We hold a fare for economy only, so the
# other two are a request: the airline quotes that cabin for the date, and we
# never put a number on it ourselves.
CABINS = [
    {"name": "Economy", "note": "The main cabin — the fare we can price today."},
    {"name": "Business", "note": "Wider seat, earlier boarding, more luggage. Quoted for your dates."},
    {"name": "First", "note": "Only on some aircraft — we check what's flying the route."},
]
CABIN_NAMES = [cabin["name"] for cabin in CABINS]

ROOM_TYPES = [
    "No preference",
    "Single room",
    "Double — one big bed",
    "Twin — two beds",
    "Triple room",
    "Family room (2 adults + children)",
    "Suite",
]


# ---------------------------------------------------------------------------
# Occasions — the reason somebody is travelling, matched to the trips that
# actually suit it. Every occasion points at packages we already sell, so a
# guest can go from "it's our anniversary" to a real itinerary in two clicks.
OCCASIONS = [
    {
        "slug": "staycation",
        "label": "Staycation",
        "blurb": "A day or two close to home: Ngong Hills, Limuru tea country, Machakos, "
                 "Lake Naivasha and Nanyuki — no flights and no packing drama.",
        "packages": ["ngong-hills", "limuru", "machakos", "naivasha", "nanyuki", "nairobi", "nakuru-naivasha"],
        "tip": "Best Friday to Sunday · book a week or two ahead, longer in December.",
    },
    {
        "slug": "honeymoon",
        "label": "Honeymoon",
        "blurb": "Quiet coast, private dhow sunsets and a safari that earns its place in the album.",
        "packages": ["lamu", "diani-mombasa", "maasai-mara"],
        "tip": "Dec–Mar and Jul–Oct for calm seas; tell us it's a honeymoon when you book.",
    },
    {
        "slug": "weekend",
        "label": "Weekend escape",
        "blurb": "Leave Nairobi on Friday evening, be back at your desk on Monday morning.",
        "packages": ["limuru", "machakos", "naivasha", "nanyuki", "nakuru-naivasha"],
        "tip": "Two nights is the sweet spot; Naivasha works even in the long rains.",
    },
    {
        "slug": "family",
        "label": "Family trip",
        "blurb": "Short drives, calm water for small swimmers, and a guide who is good with children.",
        "packages": ["machakos", "limuru", "naivasha", "nakuru-naivasha", "nairobi"],
        "tip": "Children under 12 travel at 60% of the adult rate on most packages.",
    },
    {
        "slug": "birthday",
        "label": "Birthday or anniversary",
        "blurb": "A cake on a beach, a balloon at dawn, a toast on a dhow — the small things done properly.",
        "packages": ["diani-mombasa", "lamu", "maasai-mara"],
        "tip": "Send the date and the surprise; we brief the camp or the crew, not the guest.",
    },
    {
        "slug": "wildlife",
        "label": "Wildlife & photography",
        "blurb": "Big cats, big tuskers and the light photographers plan a year around.",
        "packages": ["maasai-mara", "amboseli", "samburu"],
        "tip": "Jul–Oct for the migration · Jan–Mar for big cats and clear mountain views.",
    },
    {
        "slug": "adventure",
        "label": "Adventure & hiking",
        "blurb": "Summit a mountain, cycle a gorge, track rhino on foot in a private conservancy.",
        "packages": ["ngong-hills", "mount-kenya-laikipia", "samburu", "nakuru-naivasha"],
        "tip": "Jan–Feb and Jun–Oct for trekking conditions on Mount Kenya.",
    },
    {
        "slug": "culture",
        "label": "Culture & coast",
        "blurb": "Seven centuries of Swahili stone town, carved doors, dhow sails and seafood.",
        "packages": ["lamu", "mombasa", "diani-mombasa", "nairobi"],
        "tip": "Avoid April–May long rains on the coast; the old towns are best early morning.",
    },
    {
        "slug": "corporate",
        "label": "Team retreat & corporate",
        "blurb": "A Rift Valley lodge for the offsite, a Nairobi day for visiting colleagues, one invoice.",
        "packages": ["nakuru-naivasha", "nairobi", "amboseli"],
        "tip": "Weekdays are cheaper and quieter; we can hold rooms while your dates settle.",
    },
    {
        "slug": "solo",
        "label": "Solo travel",
        "blurb": "A city day, a beach week or a shared safari vehicle — no single supplement surprises.",
        "packages": ["nairobi", "lamu", "amboseli"],
        "tip": "Ask us about sharing a vehicle; it is usually the cheapest way to safari alone.",
    },
]

OCCASION_BY_SLUG = {o["slug"]: o for o in OCCASIONS}


def occasion_cards():
    """Occasions with their destinations resolved, ready for a template."""
    cards = []
    for occasion in OCCASIONS:
        cards.append(
            {
                **occasion,
                "destinations": [
                    PACKAGE_BY_SLUG[slug]
                    for slug in occasion["packages"]
                    if slug in PACKAGE_BY_SLUG
                ],
            }
        )
    return cards


# ---------------------------------------------------------------------------
# International flights out of Nairobi (JKIA). Times are the airlines' current
# published schedules, local time at each airport, and they are re-checked with
# the airline before we ticket — carriers move them by a few minutes between
# seasons. "+1" means the next day.
INTERNATIONAL_FLIGHTS = [
    # Middle East & Asia
    {"region": "Middle East & Asia", "airline": "Emirates", "flight": "EK 718", "city": "Dubai", "airport": "DXB", "country": "UAE", "dep": "07:15", "arr": "13:15", "duration": "5h 00m", "days": "Daily"},
    {"region": "Middle East & Asia", "airline": "Emirates", "flight": "EK 720", "city": "Dubai", "airport": "DXB", "country": "UAE", "dep": "16:45", "arr": "22:45", "duration": "5h 00m", "days": "Daily"},
    {"region": "Middle East & Asia", "airline": "Emirates", "flight": "EK 722", "city": "Dubai", "airport": "DXB", "country": "UAE", "dep": "22:45", "arr": "04:45 +1", "duration": "5h 00m", "days": "Daily"},
    {"region": "Middle East & Asia", "airline": "Kenya Airways", "flight": "KQ 310", "city": "Dubai", "airport": "DXB", "country": "UAE", "dep": "18:15", "arr": "00:30 +1", "duration": "5h 15m", "days": "Daily"},
    {"region": "Middle East & Asia", "airline": "Qatar Airways", "flight": "QR 1336", "city": "Doha", "airport": "DOH", "country": "Qatar", "dep": "17:00", "arr": "22:00", "duration": "5h 00m", "days": "Daily"},
    {"region": "Middle East & Asia", "airline": "Turkish Airlines", "flight": "TK 608", "city": "Istanbul", "airport": "IST", "country": "Türkiye", "dep": "01:10", "arr": "08:05", "duration": "6h 55m", "days": "Most days"},
    {"region": "Middle East & Asia", "airline": "Kenya Airways", "flight": "KQ 202", "city": "Mumbai", "airport": "BOM", "country": "India", "dep": "16:45", "arr": "01:45 +1", "duration": "6h 30m", "days": "Daily"},
    # Europe
    {"region": "Europe", "airline": "Kenya Airways", "flight": "KQ 100", "city": "London", "airport": "LHR", "country": "United Kingdom", "dep": "09:10", "arr": "15:30", "duration": "9h 20m", "days": "Daily"},
    {"region": "Europe", "airline": "British Airways", "flight": "BA 64", "city": "London", "airport": "LHR", "country": "United Kingdom", "dep": "23:50", "arr": "06:35 +1", "duration": "9h 45m", "days": "Daily"},
    {"region": "Europe", "airline": "Kenya Airways", "flight": "KQ 116", "city": "Amsterdam", "airport": "AMS", "country": "Netherlands", "dep": "08:35", "arr": "15:35", "duration": "9h 00m", "days": "Daily"},
    # Africa & the Indian Ocean
    {"region": "Africa & the islands", "airline": "Kenya Airways", "flight": "KQ 760", "city": "Johannesburg", "airport": "JNB", "country": "South Africa", "dep": "07:45", "arr": "11:05", "duration": "4h 20m", "days": "Daily"},
    {"region": "Africa & the islands", "airline": "Kenya Airways", "flight": "KQ 762", "city": "Johannesburg", "airport": "JNB", "country": "South Africa", "dep": "12:35", "arr": "15:55", "duration": "4h 20m", "days": "Daily"},
    {"region": "Africa & the islands", "airline": "Kenya Airways", "flight": "KQ 470", "city": "Kigali", "airport": "KGL", "country": "Rwanda", "dep": "07:30", "arr": "09:00", "duration": "1h 30m", "days": "Daily"},
    {"region": "Africa & the islands", "airline": "Kenya Airways", "flight": "KQ 482", "city": "Dar es Salaam", "airport": "DAR", "country": "Tanzania", "dep": "07:40", "arr": "09:10", "duration": "1h 30m", "days": "Daily"},
    {"region": "Africa & the islands", "airline": "Kenya Airways", "flight": "KQ 490", "city": "Zanzibar", "airport": "ZNZ", "country": "Tanzania", "dep": "07:40", "arr": "09:15", "duration": "1h 35m", "days": "Daily"},
    {"region": "Africa & the islands", "airline": "Kenya Airways", "flight": "KQ 400", "city": "Addis Ababa", "airport": "ADD", "country": "Ethiopia", "dep": "07:25", "arr": "09:25", "duration": "2h 00m", "days": "Daily"},
]

FLIGHT_NOTE = (
    "Times are the airlines' published schedules for this season, in local time at each airport "
    "(+1 means the next day). Carriers move them by a few minutes between seasons and on some "
    "days of the week, so we re-check the exact time with the airline when we ticket."
)


# ---------------------------------------------------------------------------
# SGR — the Madaraka Express as Kenya Railways currently runs it. Three trains
# a day in each direction leave both termini at the same time, so a guest can
# read either table and know what is moving. Intermediate times are the station
# times published by Kenya Railways.
SGR_TERMINI = [
    {
        "name": "Nairobi Terminus",
        "place": "Syokimau, Machakos County",
        "note": "About 40 minutes from the city centre and 25 from JKIA. Be at the station an hour before departure; the gates close 10 minutes before the train leaves.",
    },
    {
        "name": "Mombasa Terminus",
        "place": "Miritini, Mombasa County",
        "note": "About 20 minutes from Mombasa island and 45 from Diani. Taxis and our transfers wait at the exit; agree the fare before you get in.",
    },
]

SGR_SERVICES = [
    {
        "direction": "Nairobi → Mombasa",
        "train": "N2",
        "name": "Inter-County",
        "dep": "08:00",
        "arr": "14:00",
        "stops": [
            ("Athi River", "08:19"), ("Emali", "09:27"), ("Kibwezi", "10:14"),
            ("Mtito Andei", "10:50"), ("Voi", "12:02"), ("Miasenyi", "12:41"),
            ("Mariakani", "13:27"),
        ],
    },
    {
        "direction": "Nairobi → Mombasa",
        "train": "E2",
        "name": "Afternoon Express",
        "dep": "15:00",
        "arr": "20:08",
        "stops": [("Voi", "18:48")],
    },
    {
        "direction": "Nairobi → Mombasa",
        "train": "E4",
        "name": "Night Express",
        "dep": "22:00",
        "arr": "03:55 +1",
        "stops": [("Voi", "02:05")],
    },
    {
        "direction": "Mombasa → Nairobi",
        "train": "N1",
        "name": "Inter-County",
        "dep": "08:00",
        "arr": "14:10",
        "stops": [
            ("Mariakani", "08:26"), ("Miasenyi", "09:12"), ("Voi", "09:49"),
            ("Mtito Andei", "11:18"), ("Kibwezi", "11:51"), ("Emali", "12:36"),
            ("Athi River", "13:45"),
        ],
    },
    {
        "direction": "Mombasa → Nairobi",
        "train": "E1",
        "name": "Afternoon Express",
        "dep": "15:00",
        "arr": "20:08",
        "stops": [("Voi", "16:38")],
    },
    {
        "direction": "Mombasa → Nairobi",
        "train": "E3",
        "name": "Night Express",
        "dep": "22:00",
        "arr": "03:55 +1",
        "stops": [("Voi", "23:45")],
    },
]

SGR_SUSWA = {
    "name": "Suswa Leisure Train",
    "days": "Friday, Saturday and Sunday",
    "out": "Departs Nairobi Terminus 08:50, arrives Suswa 11:10 (Ongata Rongai, Ngong and Maai Mahiu on the way).",
    "back": "Leaves Suswa 16:05 and reaches Nairobi Terminus at 17:37.",
    "note": "Suswa is Rift Valley escarpment country — a day trip rather than a beach run. Pair it with a Naivasha night.",
}

SGR_NOTES = [
    "Three trains a day each way, leaving Nairobi Terminus and Mombasa Terminus at 08:00, 15:00 and 22:00. All are seated services — the 22:00 is overnight, not a sleeper.",
    "The 08:00 Inter-County calls at Athi River, Emali, Kibwezi, Mtito Andei, Voi, Miasenyi and Mariakani. The 15:00 and 22:00 stop at Voi only.",
    "Nairobi–Kisumu passenger trains have been suspended since July 2025 after rain damage on the line. We book flights or a private road transfer to Kisumu instead, and we will say so before you pay.",
    "Tickets open 60 days ahead and sell out first for December, Easter and long weekends. Kenya Railways sometimes adds a 09:40 Nairobi departure over the festive season — ask us to check your dates.",
    "Fares are per seat, one way: book early for first class, and carry the ID or passport the ticket was bought with — it is checked at the gate.",
]
