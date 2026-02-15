#!/usr/bin/env python3
"""
Upload images from all matching prefix folders to Shopify products.
Edit FOLDER_PREFIXES below to match your product tag naming convention.
"""

import sys
import os
import re
import time
from datetime import datetime

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from shopify_bulk_image_uploader import ShopifyBulkUploader

# Folder prefixes to process — customize these to match your product tag prefixes
FOLDER_PREFIXES = ("XX", "XY", "XZ")


def upload_all_folders():
    """Upload images from all folders."""

    # Configuration from environment
    store_name = os.environ.get("SHOPIFY_STORE_NAME", "")
    access_token = os.environ.get("SHOPIFY_ACCESS_TOKEN", "")
    base_dir = os.environ.get("UPLOAD_BASE_DIR", os.path.dirname(os.path.abspath(__file__)))

    if not store_name or not access_token:
        print("Error: SHOPIFY_STORE_NAME and SHOPIFY_ACCESS_TOKEN must be set.")
        print("Set them as environment variables or create a .env file (see .env.example).")
        sys.exit(1)

    print("=" * 60)
    print(f"BULK UPLOAD - All {', '.join(FOLDER_PREFIXES)} Folders")
    print("=" * 60)
    print(f"Base directory: {base_dir}")
    print()

    # Initialize uploader
    uploader = ShopifyBulkUploader(store_name, access_token)

    # Fetch newest products (limit to 500 most recent)
    print("Fetching newest products from Shopify...")

    endpoint = "products.json?limit=250&fields=id,title,tags&order=created_at+desc"
    response = uploader.make_request("GET", endpoint)
    products = response.json().get("products", [])

    # Get second page
    link_header = response.headers.get("Link", "")
    next_endpoint = uploader._parse_next_page_link(link_header)
    if next_endpoint:
        response = uploader.make_request("GET", next_endpoint)
        products.extend(response.json().get("products", []))

    print(f"Fetched {len(products)} newest products")

    if not products:
        uploader.log("No products found. Exiting.", "ERROR")
        return

    # Get target folders
    all_folders = uploader.get_folder_names(base_dir)
    target_folders = [f for f in all_folders if f.startswith(FOLDER_PREFIXES)]

    # Sort by prefix then number
    def sort_key(folder):
        prefix_order = {p: i for i, p in enumerate(FOLDER_PREFIXES)}
        for prefix in FOLDER_PREFIXES:
            if folder.startswith(prefix):
                match = re.search(r'\d+', folder[len(prefix):])
                num = int(match.group()) if match else 0
                return (prefix_order[prefix], num)
        return (len(FOLDER_PREFIXES), folder)

    target_folders.sort(key=sort_key)

    print(f"\nFound {len(target_folders)} folders to process")

    if not target_folders:
        uploader.log("No folders found. Exiting.", "ERROR")
        return

    # Match products to folders
    matched, unmatched_folders, unmatched_products = uploader.match_products_to_folders(
        products, target_folders
    )

    if not matched:
        uploader.log("No matches found between product tags and folder names.", "ERROR")
        return

    print(f"\nMatched {len(matched)} folders to products")
    print(f"{len(unmatched_folders)} folders have no matching products")
    print()

    # Process uploads
    print("=" * 60)
    print("Starting BULK UPLOAD...")
    print("=" * 60)
    print()

    start_time = time.time()
    uploader.process_uploads(base_dir, matched, dry_run=False)
    elapsed_time = time.time() - start_time

    # Print summary
    uploader.print_summary(unmatched_folders, unmatched_products)

    print(f"\nTotal time: {elapsed_time:.2f} seconds")
    print(f"Average time per product: {elapsed_time/len(matched):.2f} seconds")

    # Save log
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    log_filename = f"bulk_upload_log_{timestamp}.csv"
    uploader.save_csv_log(log_filename)

    print(f"\nComplete! Detailed log saved to: {log_filename}")

if __name__ == "__main__":
    upload_all_folders()
