# Bulk Shopify Tag-Based Image Uploader

A Python tool that bulk uploads product images to Shopify by matching local folder names to product tags.

## How It Works

1. Reads product data from your Shopify store via the Admin API
2. Scans a local directory for image folders
3. Matches folder names to Shopify product tags (case-insensitive)
4. Uploads images from each matched folder to the corresponding product
5. Moves successfully uploaded images to an `uploaded/` subfolder

Images are uploaded in order — files starting with `00cropped` are placed first (as the product thumbnail), followed by remaining files sorted alphabetically.

## Setup

### 1. Install dependencies

```bash
pip install -r requirements.txt
```

### 2. Create a Shopify Custom App

1. In Shopify Admin, go to **Settings > Apps and sales channels > Develop apps**
2. Create a new app and configure the **Admin API scopes**:
   - `write_products`
   - `read_products`
3. Install the app and copy the **Admin API access token**

### 3. Configure credentials

Copy the example env file and fill in your values:

```bash
cp .env.example .env
```

```env
SHOPIFY_STORE_NAME=your-store-name
SHOPIFY_ACCESS_TOKEN=shpat_your_token_here
```

## Usage

### Upload all folders

Uploads images from all product folders (matching your configured prefixes) in the project directory:

```bash
python upload_all_folders.py
```

To specify a different image directory:

```bash
UPLOAD_BASE_DIR=/path/to/images python upload_all_folders.py
```

### Interactive mode

Prompts for configuration and opens a folder picker:

```bash
python shopify_bulk_image_uploader.py
```

### Test with a single folder

Runs in dry-run mode to preview what would be uploaded:

```bash
python test_single_folder.py
```

## Folder Structure

```
your-image-directory/
├── XX1234/           # Folder name matches a product tag
│   ├── 00cropped.jpg # Uploaded first (thumbnail)
│   ├── 01.jpg
│   ├── 02.jpg
│   └── uploaded/     # Created automatically for processed images
├── XY5678/
│   ├── 00cropped.png
│   ├── 01.png
│   └── 02.png
└── ...
```

## Supported Image Formats

- JPEG (`.jpg`, `.jpeg`)
- PNG (`.png`)

## Logs

Each upload session generates a timestamped CSV log file with details on every operation.
