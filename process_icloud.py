import calendar
from datetime import datetime, date
from io import BytesIO
from pathlib import Path

from PIL import Image
from pyicloud import PyiCloudService
from pyicloud.exceptions import PyiCloudFailedLoginException

from process_folder import unique_destination, OUTPUT_PREFIX

try:  # lets Pillow read iPhone HEIC photos
    from pillow_heif import register_heif_opener
    register_heif_opener()
except ImportError:
    pass

EXIF_IFD = 0x8769
DATETIME_ORIGINAL = 36867
DATETIME = 306


def get_desktop():
    """Desktop folder, including Windows setups where it's redirected to OneDrive."""
    home = Path.home()
    for candidate in (home / "Desktop", home / "OneDrive" / "Desktop"):
        if candidate.is_dir():
            return candidate
    return home


def date_from_bytes(data, fallback):
    """Date taken from EXIF, falling back to iCloud's own date if unreadable."""
    try:
        exif = Image.open(BytesIO(data)).getexif()
        raw = exif.get_ifd(EXIF_IFD).get(DATETIME_ORIGINAL) or exif.get(DATETIME)
        if raw:
            return datetime.strptime(raw.strip("\x00 "), "%Y:%m:%d %H:%M:%S").date()
    except Exception:
        pass
    return fallback


def process_icloud(apple_id, password, date_val, get_2fa_code, on_progress):
    try:
        api = PyiCloudService(apple_id, password)
    except PyiCloudFailedLoginException:
        raise RuntimeError("Login failed: incorrect iCloud ID or password.")
    except Exception as e:
        raise RuntimeError(f"Login failed: {type(e).__name__}: {e}")

    if api.requires_2fa:
        code = get_2fa_code()
        if not code or not api.validate_2fa_code(code):
            raise RuntimeError("2FA code was wrong or cancelled")
        if not api.is_trusted_session:
            api.trust_session()

    output_root = get_desktop() / f"{OUTPUT_PREFIX}{date.today().isoformat()}"

    album = api.photos.all
    total = len(album)
    saved = []

    # progress counts every photo, including skipped ones
    for done, photo in enumerate(album, start=1):
        try:
            data = photo.download()
            taken = date_from_bytes(data, photo.created.date())

            if taken >= date_val:
                dest_dir = output_root / str(taken.year) / f"{taken.month:02d}_{calendar.month_name[taken.month]}"
                dest_dir.mkdir(parents=True, exist_ok=True)

                dest = unique_destination(dest_dir, photo.filename)
                dest.write_bytes(data)
                saved.append(dest)
        except Exception as e:
            print(f"Skipped {getattr(photo, 'filename', '?')}: {type(e).__name__}: {e}")

        on_progress(done, total)

    return saved