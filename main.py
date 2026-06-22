import os
import requests
import time

from PIL import ExifTags, Image, ImageDraw, ImageFont

NOMINATIM_REVERSE_URL = "https://nominatim.openstreetmap.org/reverse"
NOMINATIM_USER_AGENT = "Gambar-Watermark/0.0.1"
NOMINATIM_MIN_REQUEST_INTERVAL_SECONDS = 1
INPUT_DIRECTORY = "samples"
OUTPUT_DIRECTORY = "output"
WATERMARK_FONT_SIZE = 120
WATERMARK_REFERENCE_IMAGE_HEIGHT = 4096
WATERMARK_FONT_PATH = os.path.join(
    "fonts", "Google_Sans", "static", "GoogleSans-Regular.ttf"
)

# cache control for nominatim API
_location_name_cache = {}
_last_nominatim_request_at = 0


def main():
    # Check if input directory exists
    if not os.path.exists(INPUT_DIRECTORY):
        print(f"Input directory '{INPUT_DIRECTORY}' does not exist.")
        exit(1)

    # Check if output directory exists, create it if not
    if not os.path.exists(OUTPUT_DIRECTORY):
        os.makedirs(OUTPUT_DIRECTORY)

    image_filenames = [
        filename
        for filename in os.listdir(INPUT_DIRECTORY)
        if filename.lower().endswith((".jpg", ".png"))
    ]
    total_images = len(image_filenames)

    print(f"Found {total_images} image(s) to process.")

    # Read images in the input directory
    for index, filename in enumerate(image_filenames, start=1):
        print(f"[{index}/{total_images}] Processing {filename}...")

        image_path = os.path.join(INPUT_DIRECTORY, filename)
        image = Image.open(image_path)

        print("  Extracting EXIF metadata...")
        date, time = extract_date_time(image)

        print("  Getting location name...")
        location = get_location_name(extract_gps_coordinates(image))

        print(f"  Adding watermark: {location} | {date}")
        watermarked_image = add_watermark(image, location, date)

        output_path = os.path.join(OUTPUT_DIRECTORY, filename)
        watermarked_image.save(output_path)

        print(f"  Completed {filename}")

    print("Watermarking completed!")


def add_watermark(image: Image, location: str, date: str):
    watermarked_image = image.copy()

    if watermarked_image.mode != "RGB":
        watermarked_image = watermarked_image.convert("RGB")

    draw = ImageDraw.Draw(watermarked_image)
    font = _load_watermark_font(watermarked_image.height)
    formatted_date = _format_watermark_date(date)

    # Customization options:
    # - font size with WATERMARK_FONT_SIZE and WATERMARK_REFERENCE_IMAGE_HEIGHT,
    # - fill/stroke colors in the draw.text() calls,

    # Margin scales with image width so larger photos get more padding,
    # while max() keeps a minimum margin for smaller images.
    margin = max(32, watermarked_image.width // 50)

    location_text = str(location)
    date_text = str(formatted_date)
    date_width = draw.textlength(date_text, font=font)
    date_position = (
        watermarked_image.width - margin - date_width,
        watermarked_image.height - margin,
    )
    max_location_width = date_position[0] - (margin * 2)
    location_text = _fit_text_to_width(draw, location_text, font, max_location_width)
    location_position = (margin, watermarked_image.height - margin)

    draw.text(
        location_position,
        location_text,
        fill="white",
        font=font,
        anchor="lb",
        stroke_width=0,
        stroke_fill="black",
    )
    draw.text(
        date_position,
        date_text,
        fill="white",
        font=font,
        anchor="lb",
        stroke_width=0,
        stroke_fill="black",
    )

    return watermarked_image


def extract_date_time(image: Image):
    """
    Extract the date and time from the image's EXIF metadata.
    """
    exif = image.getexif()

    if not exif:
        return "Unknown Date", "Unknown Time"

    date_time = None
    exif_info = exif.get_ifd(ExifTags.IFD.Exif)

    for tag in (ExifTags.Base.DateTimeOriginal, ExifTags.Base.DateTimeDigitized):
        if tag in exif_info:
            date_time = exif_info[tag]
            break

    if date_time is None:
        date_time = exif.get(ExifTags.Base.DateTime)

    if not date_time:
        return "Unknown Date", "Unknown Time"

    date_part, time_part = date_time.split(" ", 1)
    date = date_part.replace(":", "-", 2)

    return date, time_part


def get_location_name(coordinates):
    """
    Get the location by calling Nominatim's reverse geocoding API.
    """
    print(f"    Coordinates: {coordinates}")
    if coordinates == "Unknown Location":
        return "Unknown Location"

    lat, lon = coordinates
    cache_key = (round(lat, 6), round(lon, 6))

    if cache_key in _location_name_cache:
        return _location_name_cache[cache_key]

    _wait_for_nominatim_rate_limit()

    # api documentation: https://nominatim.org/release-docs/develop/api/Reverse/
    # We use zoom=13 to ensure we always get the "suburb" field in the response.
    response = requests.get(
        NOMINATIM_REVERSE_URL,
        params={"lat": lat, "lon": lon, "format": "json", "zoom": 13},
        headers={"User-Agent": NOMINATIM_USER_AGENT},
        timeout=10,
    )
    response.raise_for_status()
    data = response.json()

    address = data.get("address", {})
    location_name = address.get("suburb", "Unknown Location")
    _location_name_cache[cache_key] = location_name

    return location_name


def extract_gps_coordinates(image: Image):
    # GPS metadata is stored in a nested EXIF section using degree/minute/second
    # values plus N/S/E/W references, which we convert to decimal coordinates.
    exif = image.getexif()

    if not exif:
        return "Unknown Location"

    gps_info = exif.get_ifd(ExifTags.IFD.GPSInfo)
    latitude = gps_info.get(2)
    latitude_ref = gps_info.get(1)
    longitude = gps_info.get(4)
    longitude_ref = gps_info.get(3)

    if not latitude or not latitude_ref or not longitude or not longitude_ref:
        return "Unknown Location"

    lat = _convert_gps_coordinate(latitude, latitude_ref)
    lon = _convert_gps_coordinate(longitude, longitude_ref)

    return lat, lon


def _convert_gps_coordinate(coordinate, ref):
    """
    Convert EXIF GPS degree/minute/second values to signed decimal degrees.
    """
    degrees, minutes, seconds = coordinate
    decimal_coordinate = (
        float(degrees) + (float(minutes) / 60) + (float(seconds) / 3600)
    )

    if ref in ("S", "W"):
        decimal_coordinate *= -1

    return decimal_coordinate


def _format_watermark_date(date):
    if date == "Unknown Date":
        return date

    try:
        year, month, day = date.split("-")
    except ValueError:
        return date

    return f"{day}/{month}/{year}"


def _load_watermark_font(image_height):
    # Scale the font against image height so portrait and landscape photos
    # keep a similar visual text size even when their pixel dimensions differ.
    font_size = max(
        24, round(WATERMARK_FONT_SIZE * image_height / WATERMARK_REFERENCE_IMAGE_HEIGHT)
    )

    try:
        return ImageFont.truetype(WATERMARK_FONT_PATH, font_size)
    except OSError:
        return ImageFont.load_default(font_size)


def _fit_text_to_width(draw, text, font, max_width):
    if draw.textlength(text, font=font) <= max_width:
        return text

    suffix = "..."

    while text and draw.textlength(text + suffix, font=font) > max_width:
        text = text[:-1]

    return text + suffix if text else suffix


def _wait_for_nominatim_rate_limit():
    # Nominatim's public API policy asks clients to stay at or below 1 request/second:
    # https://operations.osmfoundation.org/policies/nominatim/
    global _last_nominatim_request_at

    elapsed = time.monotonic() - _last_nominatim_request_at

    if elapsed < NOMINATIM_MIN_REQUEST_INTERVAL_SECONDS:
        time.sleep(NOMINATIM_MIN_REQUEST_INTERVAL_SECONDS - elapsed)

    _last_nominatim_request_at = time.monotonic()


if __name__ == "__main__":
    main()
