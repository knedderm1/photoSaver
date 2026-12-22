import calendar
import shutil
from datetime import date, datetime
from pathlib import Path
from hashlib import sha256

from PIL import Image

try:  # lets Pillow read iPhone HEIC photos
    from pillow_heif import register_heif_opener
    register_heif_opener()
except ImportError:
    pass

PHOTO_EXTENSIONS = {".jpg", ".jpeg", ".png", ".heic", ".heif", ".tif", ".tiff", ".webp"}
OUTPUT_PREFIX = "generated_photos_"

EXIF_IFD = 0x8769
DATETIME_ORIGINAL = 36867
DATETIME = 306


def get_photo_date(path):
    """Date taken from EXIF, falling back to the file's modified time."""
    try:
        with Image.open(path) as img:
            exif = img.getexif()
            raw = exif.get_ifd(EXIF_IFD).get(DATETIME_ORIGINAL) or exif.get(DATETIME)
        if raw:
            return datetime.strptime(raw.strip("\x00 "), "%Y:%m:%d %H:%M:%S").date()
    except Exception:
        pass
    return datetime.fromtimestamp(path.stat().st_mtime).date()


def file_hash(path):
    h = sha256()
    with open(path, "rb") as f:
        while True:
            chunk = f.read(1024 * 1024)   # read up to 1 MB
            if not chunk:                 # empty bytes means end of file
                break
            h.update(chunk)               # feed this chunk into the hash
    return h.hexdigest()


def unique_destination(dest_dir, filename):
    """Avoid overwriting: photo.jpg -> photo_1.jpg -> photo_2.jpg ..."""
    target = dest_dir / filename
    stem, suffix = target.stem, target.suffix
    n = 1
    while target.exists():
        target = dest_dir / f"{stem}_{n}{suffix}"
        n += 1
    return target


def process_folder(folder_path, on_progress=lambda done, total: None):
    root = Path(folder_path)
    output_root = root / f"{OUTPUT_PREFIX}{date.today().isoformat()}"

    # collect first (gives us a total), skipping any generated_photos_* folder
    # so re-running never re-sorts its own output
    photos = [
        p for p in root.rglob("*")
        if p.is_file()
        and not any(part.startswith(OUTPUT_PREFIX) for part in p.relative_to(root).parts)
        and not any(part.startswith("__duplicates_found__") for part in p.relative_to(root).parts[:-1])
        and not any(part.startswith("__other_files__") for part in p.relative_to(root).parts[:-1])

    ]
    total = len(photos)

    output_root.mkdir(exist_ok=True)

    photo_dict = {}
    for done, photo in enumerate(photos, start=1):
        try:
            if photo.suffix.lower() in PHOTO_EXTENSIONS:
                key = file_hash(photo)
                if photo_dict.get(key) == 1:
                    dest_dir = output_root / "__duplicates_found__"
                    dest_dir.mkdir(parents=True, exist_ok=True)
                else:
                    photo_dict[key] = 1
                    taken = get_photo_date(photo)

                    dest_dir = output_root / str(taken.year) / f"{taken.month:02d}_{calendar.month_name[taken.month]}"
                    dest_dir.mkdir(parents=True, exist_ok=True)

                shutil.move(str(photo), str(unique_destination(dest_dir, photo.name)))
            else:
                dest_dir = output_root / "__other_files__"
                dest_dir.mkdir(parents=True, exist_ok=True)
                shutil.move(str(photo), str(unique_destination(dest_dir, photo.name)))
        except Exception as e:
            print(f"Skipped {photo.name}: {type(e).__name__}: {e}")

        on_progress(done, total)

    return output_root