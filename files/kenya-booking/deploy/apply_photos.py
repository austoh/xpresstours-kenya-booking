"""Put the room pictures onto the contacts, on a server that already has rows.

The pictures in suppliers.PHOTOS and bnbs.PHOTOS are the ones picked from each
place's own page. A contact that has no picture gets one. A contact whose
picture is one of the old banner, animal or logo pictures is swapped over, so
the cards stop showing wildlife. Any other picture is left alone: that is one
the office chose, and this script does not touch it.

    python deploy/apply_photos.py           # report only
    python deploy/apply_photos.py --write   # save the changes

Run it from the project root, where the site's own .env is.
"""

import sys

sys.path.insert(0, ".")

import bnbs  # noqa: E402
import site_db  # noqa: E402
import suppliers  # noqa: E402

# The pictures these names carried before the room pictures were chosen. A row
# that still holds one of these is safe to move on, because nobody has picked
# it since.
OLD = {
    'Elephant Bedroom Camp': 'https://framerusercontent.com/images/Dd0symAngAsFJp1aUXON8FIp3as.webp?width=2653&height=1770',
    'Elephant Watch Camp': 'https://cdn.prod.website-files.com/696dab655df4787f9f18c87a/69cf4456e171f31a0c0ef712_%20NEW%2017%20%20HERO%20-%20%20CONTACT%20US.jpg',
    'Elewana Tortilis Camp': 'https://www.elewanacollection.com/api/media/file/147a6b8a8eb28b8a8fdf.webp/',
    "Governors' Camp": 'https://governorscamp.com/wp-content/uploads/2026/10/banner.jpg',
    'Lake Elmenteita Serena Camp': 'https://image-tc.galaxy.tf/wijpeg-3bpezgbayov6fgqnjrf2ee58u/experiences-game-drives-1-1.jpg?width=2560',
    'Lewa House': 'https://lewahouse.com/wp-content/uploads/2021/01/facebook-og.jpg',
    'Nomad Beach Resort': 'https://www.nomad-beach-resort.com/wp-content/uploads/2019/06/DJI00014_1600_900.jpg',
    'Ocean Beach Resort & Spa': 'https://www.oceanbeachkenya.com/wp-content/uploads/2024/09/OBRSPA_white-scaled-e1770314818301-1024x432.png',
    'Ol Jogi Home': 'https://ol-jogi.imgix.net/2020/12/wildlife-education-page-scaled.jpg?w=1200&h=630&fit=crop',
    'Sarova Lion Hill Game Lodge': 'https://www.sarovahotels.com/lionhill-nakuru/assets/images/banner/afde020761e930b33059bd96acfcd8b6.jpg',
    'Segera Retreat': 'https://static.wixstatic.com/media/6f183d_95abd51d4c354755bb5b0df058aea91a%7Emv2.jpg/v1/fit/w_2500,h_1330,al_c/6f183d_95abd51d4c354755bb5b0df058aea91a%7Emv2.jpg',
    'The Ritz-Carlton, Masai Mara Safari Camp': 'https://marriott.scene7.com/is/image/marriotts7prod/rz-nbomr-sundowner--36205:Wide-Hor?wid=1336&fit=constrain',
    'Fairview Hotel Nairobi, Vignette Collection': 'https://digital.ihg.com/is/image/ihg/vignette-collection-nairobi-11115811057-2x1',
}


def main() -> int:
    write = "--write" in sys.argv[1:]
    wanted = {}
    wanted.update(suppliers.PHOTOS)
    wanted.update(bnbs.PHOTOS)
    db = site_db.connect()
    changed = kept = missing = 0
    for name, picture in sorted(wanted.items()):
        row = db.execute(
            "SELECT id, photo_url FROM supplier WHERE name = ?", (name,)
        ).fetchone()
        if row is None:
            print(f"no contact called {name}")
            missing += 1
            continue
        stored = (row["photo_url"] or "").strip()
        if stored == picture:
            kept += 1
            continue
        if stored and stored != OLD.get(name):
            print(f"keeping the picture on {name}: somebody chose it")
            kept += 1
            continue
        print(f"{name}: {stored or '(none)'} -> {picture}")
        if write:
            db.execute(
                "UPDATE supplier SET photo_url = ?, updated_at = now() "
                "WHERE id = ?::uuid",
                (picture, str(row["id"])),
            )
        changed += 1
    if write:
        db.commit()
    print(f"\n{changed} to change, {kept} left as they are, {missing} not found.")
    if changed and not write:
        print("Nothing was saved. Run it again with --write to save.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
