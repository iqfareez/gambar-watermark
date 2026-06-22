# Gambar Watermark

Script I use to add **date & time**, and **location** to my images for printing.

[Nominatim](https://nominatim.org/), an open-source geocoding service, is used to get the location from the GPS coordinates in the image's EXIF data.

_Example output:_

![Example output](output/IMG_20260118_210000769.jpg)

The font, font size, position, color and many more parameters of the text can be customized in the script.

## Getting Started

Create a virtual environment and install dependencies:

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

Put images in the `INPUT_DIRECTORY` folder, or you can specify the folder by updating the `INPUT_DIRECTORY` variable in the script.

Run the script:

```bash
python main.py
```

Output images will be saved in the `OUTPUT_DIRECTORY` folder.
