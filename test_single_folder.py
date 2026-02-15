#!/usr/bin/env python3
"""
Test script to upload images from a single folder in dry-run mode
"""

import sys
import os

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from shopify_bulk_image_uploader import ShopifyBulkUploader


def test_single_folder():
    """Test with a single folder in dry-run mode."""

    # Configuration from environment
    store_name = os.environ.get("SHOPIFY_STORE_NAME", "")
    access_token = os.environ.get("SHOPIFY_ACCESS_TOKEN", "")
    test_dir = os.environ.get("UPLOAD_BASE_DIR", os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "test_upload"
    ))

    if not store_name or not access_token:
        print("Error: SHOPIFY_STORE_NAME and SHOPIFY_ACCESS_TOKEN must be set.")
        print("Set them as environment variables or create a .env file (see .env.example).")
        sys.exit(1)

    print("=" * 60)
    print("TEST MODE - Single Folder Upload (Dry Run)")
    print("=" * 60)
    print(f"Test directory: {test_dir}")
    print()

    # Initialize uploader
    uploader = ShopifyBulkUploader(store_name, access_token)

    # Fetch all products
    print("Fetching products from Shopify...")
    products = uploader.fetch_all_products()

    if not products:
        uploader.log("No products found. Exiting.", "ERROR")
        return

    # Get folder names from test directory
    folder_names = uploader.get_folder_names(test_dir)

    if not folder_names:
        uploader.log("No folders found in test directory. Exiting.", "ERROR")
        return

    print(f"\nFound folders: {folder_names}")

    # Match products to folders
    matched, unmatched_folders, unmatched_products = uploader.match_products_to_folders(
        products, folder_names
    )

    if not matched:
        uploader.log("No matches found between product tags and folder names.", "ERROR")
        print("\nAvailable product tags (first 10):")
        for product in products[:10]:
            print(f"  - {product.get('title')}: {product.get('tags')}")
        return

    print(f"\nFound {len(matched)} matching product(s)")
    print()

    # Show what images will be uploaded and in what order
    for folder_name, product in matched.items():
        folder_path = os.path.join(test_dir, folder_name)
        image_files = uploader.get_image_files(folder_path)

        print(f"Folder: {folder_name}")
        print(f"Product: {product.get('title')} (ID: {product.get('id')})")
        print(f"Images to upload (in order):")
        for idx, img in enumerate(image_files, 1):
            print(f"  Position {idx}: {img}")
        print()

    # Process uploads in dry-run mode
    print("=" * 60)
    print("Starting DRY RUN...")
    print("=" * 60)
    print()

    uploader.process_uploads(test_dir, matched, dry_run=True)

    # Print summary
    uploader.print_summary(unmatched_folders, unmatched_products)

if __name__ == "__main__":
    test_single_folder()
