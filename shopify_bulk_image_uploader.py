#!/usr/bin/env python3
"""
Shopify Bulk Image Uploader
Uploads product images from local folders to Shopify products based on tag matching.
Each folder name should match a product tag (case-insensitive).
"""

import os
import sys
import base64
import time
import csv
import shutil
from datetime import datetime
from typing import List, Dict, Optional, Tuple
import tkinter as tk
from tkinter import filedialog

try:
    import requests
except ImportError:
    print("Error: 'requests' library not found. Install it with: pip install requests")
    sys.exit(1)

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass  # dotenv is optional if env vars are set directly


class ShopifyBulkUploader:
    """Main class for bulk uploading images to Shopify products."""

    # Shopify API rate limit: 2 calls per second (with burst allowance)
    API_RATE_LIMIT_DELAY = 0.5  # 500ms between calls

    def __init__(self, store_name: str, access_token: str, api_version: str = "2025-10"):
        """
        Initialize the uploader.

        Args:
            store_name: Your Shopify store name (e.g., 'myshop' for myshop.myshopify.com)
            access_token: Admin API access token from custom app
            api_version: Shopify API version (default: 2025-10)
        """
        self.store_name = store_name
        self.access_token = access_token
        self.api_version = api_version
        self.base_url = f"https://{store_name}.myshopify.com/admin/api/{api_version}"
        self.headers = {
            "X-Shopify-Access-Token": access_token,
            "Content-Type": "application/json"
        }

        # Statistics
        self.stats = {
            "products_processed": 0,
            "images_uploaded": 0,
            "images_failed": 0,
            "products_skipped": 0,
            "folders_matched": 0,
            "folders_unmatched": 0
        }

        # Logging
        self.log_entries = []

    def log(self, message: str, level: str = "INFO"):
        """Log a message with timestamp."""
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        log_entry = {
            "timestamp": timestamp,
            "level": level,
            "message": message
        }
        self.log_entries.append(log_entry)
        print(f"[{timestamp}] {level}: {message}")

    def make_request(self, method: str, endpoint: str, **kwargs) -> requests.Response:
        """
        Make an API request with rate limiting.

        Args:
            method: HTTP method (GET, POST, etc.)
            endpoint: API endpoint (without base URL)
            **kwargs: Additional arguments for requests

        Returns:
            Response object
        """
        url = f"{self.base_url}/{endpoint}"

        # Rate limiting delay
        time.sleep(self.API_RATE_LIMIT_DELAY)

        try:
            response = requests.request(method, url, headers=self.headers, **kwargs)
            return response
        except requests.exceptions.RequestException as e:
            self.log(f"Request failed: {e}", "ERROR")
            raise

    def fetch_all_products(self) -> List[Dict]:
        """
        Fetch all products from Shopify with pagination.

        Returns:
            List of product dictionaries
        """
        self.log("Fetching all products from Shopify...")
        all_products = []
        page_count = 0

        # Initial request
        endpoint = "products.json?limit=250&fields=id,title,tags"

        while endpoint:
            page_count += 1
            self.log(f"Fetching page {page_count}...")

            response = self.make_request("GET", endpoint)

            if response.status_code != 200:
                self.log(f"Failed to fetch products: {response.status_code} - {response.text}", "ERROR")
                break

            data = response.json()
            products = data.get("products", [])
            all_products.extend(products)

            self.log(f"Page {page_count}: Retrieved {len(products)} products (Total: {len(all_products)})")

            # Check for next page link in headers
            link_header = response.headers.get("Link", "")
            endpoint = self._parse_next_page_link(link_header)

        self.log(f"Total products fetched: {len(all_products)}")
        return all_products

    def _parse_next_page_link(self, link_header: str) -> Optional[str]:
        """
        Parse the Link header to find the next page URL.

        Args:
            link_header: The Link header from response

        Returns:
            Next page endpoint or None if no more pages
        """
        if not link_header:
            return None

        # Link header format: <url>; rel="next"
        links = link_header.split(",")
        for link in links:
            if 'rel="next"' in link:
                # Extract URL between < and >
                url = link.split(";")[0].strip().strip("<>")
                # Return only the endpoint part (after /admin/api/version/)
                parts = url.split(f"/admin/api/{self.api_version}/")
                if len(parts) > 1:
                    return parts[1]

        return None

    def select_image_directory(self) -> str:
        """
        Prompt user to select the root directory containing product image folders.

        Returns:
            Path to selected directory
        """
        root = tk.Tk()
        root.withdraw()
        root.attributes('-topmost', True)

        directory = filedialog.askdirectory(
            title="Select Folder Containing Product Image Folders",
            mustexist=True
        )

        root.destroy()

        if not directory:
            self.log("No directory selected. Exiting.", "ERROR")
            sys.exit(1)

        self.log(f"Selected directory: {directory}")
        return directory

    def get_folder_names(self, base_dir: str) -> List[str]:
        """
        Get all subfolder names in the base directory.

        Args:
            base_dir: Base directory path

        Returns:
            List of folder names
        """
        try:
            items = os.listdir(base_dir)
            folders = [
                item for item in items
                if os.path.isdir(os.path.join(base_dir, item))
                and not item.startswith('.')  # Skip hidden folders
            ]
            self.log(f"Found {len(folders)} folders in base directory")
            return folders
        except Exception as e:
            self.log(f"Error reading directory: {e}", "ERROR")
            return []

    def match_products_to_folders(
        self,
        products: List[Dict],
        folder_names: List[str]
    ) -> Tuple[Dict[str, Dict], List[str], List[Dict]]:
        """
        Match products to folders based on tags (case-insensitive exact match).

        Args:
            products: List of product dictionaries
            folder_names: List of folder names

        Returns:
            Tuple of (matched dict, unmatched folders, unmatched products)
        """
        self.log("Matching products to folders...")

        # Normalize folder names for matching (keep original for file access)
        folder_lookup = {name.lower(): name for name in folder_names}

        matched = {}  # folder_name -> product
        unmatched_folders = []
        unmatched_products = []

        for product in products:
            product_id = product.get("id")
            product_title = product.get("title", "Untitled")
            tags_str = product.get("tags", "")

            # Split tags and normalize
            tags = [tag.strip().lower() for tag in tags_str.split(",") if tag.strip()]

            # Try to find a matching folder
            matched_folder = None
            for tag in tags:
                if tag in folder_lookup:
                    matched_folder = folder_lookup[tag]
                    break

            if matched_folder:
                matched[matched_folder] = product
                self.log(f"Matched: '{matched_folder}' -> Product '{product_title}' (ID: {product_id})")
            else:
                unmatched_products.append(product)

        # Find unmatched folders
        for folder_name in folder_names:
            if folder_name not in matched:
                unmatched_folders.append(folder_name)

        self.stats["folders_matched"] = len(matched)
        self.stats["folders_unmatched"] = len(unmatched_folders)

        self.log(f"Matching complete: {len(matched)} matches, {len(unmatched_folders)} unmatched folders, {len(unmatched_products)} unmatched products")

        return matched, unmatched_folders, unmatched_products

    def get_image_files(self, folder_path: str) -> List[str]:
        """
        Get all image files (JPEG/PNG) from a folder.

        Args:
            folder_path: Path to folder

        Returns:
            List of image file paths (sorted with 00cropped first, then numerical order)
        """
        valid_extensions = ('.jpg', '.jpeg', '.png')

        try:
            files = os.listdir(folder_path)
            image_files = [
                f for f in files
                if f.lower().endswith(valid_extensions)
                and os.path.isfile(os.path.join(folder_path, f))
            ]

            # Custom sort: 00cropped first (thumbnail), then numerical order
            def sort_key(filename):
                lower_name = filename.lower()
                # 00cropped should be first (thumbnail)
                if lower_name.startswith('00cropped'):
                    return (0, filename)
                # Then sort by filename (01, 02, etc.)
                else:
                    return (1, filename)

            image_files.sort(key=sort_key)

            return image_files
        except Exception as e:
            self.log(f"Error reading folder '{folder_path}': {e}", "ERROR")
            return []

    def upload_image(
        self,
        product_id: int,
        image_path: str,
        filename: str,
        position: int,
        dry_run: bool = False
    ) -> bool:
        """
        Upload a single image to a product.

        Args:
            product_id: Shopify product ID
            image_path: Full path to image file
            filename: Image filename
            position: Position in the product image list (1-based)
            dry_run: If True, don't actually upload

        Returns:
            True if successful, False otherwise
        """
        try:
            # Read and encode image
            with open(image_path, "rb") as img_file:
                img_bytes = img_file.read()
                encoded_str = base64.b64encode(img_bytes).decode('utf-8')

            file_size_mb = len(img_bytes) / (1024 * 1024)

            if dry_run:
                self.log(f"[DRY RUN] Would upload '{filename}' ({file_size_mb:.2f} MB) to product {product_id} at position {position}", "INFO")
                return True

            # Prepare payload with specified position
            payload = {
                "image": {
                    "attachment": encoded_str,
                    "filename": filename,
                    "position": position
                }
            }

            # Upload image
            endpoint = f"products/{product_id}/images.json"
            response = self.make_request("POST", endpoint, json=payload)

            if response.status_code in [200, 201]:
                self.log(f"Uploaded '{filename}' ({file_size_mb:.2f} MB) to product {product_id} at position {position}", "SUCCESS")
                return True
            else:
                error_msg = response.json().get("errors", response.text)
                self.log(f"Failed to upload '{filename}': {response.status_code} - {error_msg}", "ERROR")
                return False

        except Exception as e:
            self.log(f"Exception uploading '{filename}': {e}", "ERROR")
            return False

    def move_uploaded_image(
        self,
        image_path: str,
        folder_path: str,
        filename: str,
        dry_run: bool = False
    ) -> bool:
        """
        Move successfully uploaded image to 'uploaded' subfolder.

        Args:
            image_path: Full path to the image file
            folder_path: Path to the product folder
            filename: Image filename
            dry_run: If True, don't actually move

        Returns:
            True if successful, False otherwise
        """
        try:
            uploaded_dir = os.path.join(folder_path, "uploaded")

            if dry_run:
                self.log(f"[DRY RUN] Would move '{filename}' to 'uploaded' subfolder", "INFO")
                return True

            # Create 'uploaded' directory if it doesn't exist
            if not os.path.exists(uploaded_dir):
                os.makedirs(uploaded_dir)
                self.log(f"Created 'uploaded' subfolder in '{os.path.basename(folder_path)}'", "INFO")

            # Move the file
            destination = os.path.join(uploaded_dir, filename)
            shutil.move(image_path, destination)
            self.log(f"Moved '{filename}' to 'uploaded' subfolder", "INFO")
            return True

        except Exception as e:
            self.log(f"Failed to move '{filename}': {e}", "WARNING")
            return False

    def process_uploads(
        self,
        base_dir: str,
        matched: Dict[str, Dict],
        dry_run: bool = False
    ):
        """
        Process all image uploads for matched products.

        Args:
            base_dir: Base directory containing image folders
            matched: Dictionary of folder_name -> product
            dry_run: If True, preview without uploading
        """
        total_folders = len(matched)

        if dry_run:
            self.log("=" * 60, "INFO")
            self.log("DRY RUN MODE - No images will be uploaded", "INFO")
            self.log("=" * 60, "INFO")

        self.log(f"Processing {total_folders} product folders...")

        for idx, (folder_name, product) in enumerate(matched.items(), 1):
            product_id = product.get("id")
            product_title = product.get("title", "Untitled")

            self.log(f"\n[{idx}/{total_folders}] Processing folder '{folder_name}' -> Product '{product_title}'")

            folder_path = os.path.join(base_dir, folder_name)
            image_files = self.get_image_files(folder_path)

            if not image_files:
                self.log(f"No images found in folder '{folder_name}'", "WARNING")
                self.stats["products_skipped"] += 1
                continue

            self.log(f"Found {len(image_files)} images to upload")

            uploaded_count = 0
            failed_count = 0

            for img_idx, filename in enumerate(image_files, 1):
                image_path = os.path.join(folder_path, filename)

                self.log(f"  [{img_idx}/{len(image_files)}] Uploading '{filename}'...")

                success = self.upload_image(product_id, image_path, filename, img_idx, dry_run)

                if success:
                    uploaded_count += 1
                    if not dry_run:
                        self.stats["images_uploaded"] += 1
                        # Move the uploaded image to 'uploaded' subfolder
                        self.move_uploaded_image(image_path, folder_path, filename, dry_run)
                else:
                    failed_count += 1
                    if not dry_run:
                        self.stats["images_failed"] += 1

            self.stats["products_processed"] += 1

            self.log(f"Folder '{folder_name}' complete: {uploaded_count} uploaded, {failed_count} failed")

    def save_csv_log(self, output_path: str):
        """
        Save detailed log to CSV file.

        Args:
            output_path: Path to output CSV file
        """
        try:
            with open(output_path, 'w', newline='', encoding='utf-8') as csvfile:
                fieldnames = ['timestamp', 'level', 'message']
                writer = csv.DictWriter(csvfile, fieldnames=fieldnames)

                writer.writeheader()
                for entry in self.log_entries:
                    writer.writerow(entry)

            self.log(f"Log saved to: {output_path}")
        except Exception as e:
            self.log(f"Failed to save CSV log: {e}", "ERROR")

    def print_summary(self, unmatched_folders: List[str], unmatched_products: List[Dict]):
        """Print summary statistics."""
        print("\n" + "=" * 60)
        print("UPLOAD SUMMARY")
        print("=" * 60)
        print(f"Products processed:      {self.stats['products_processed']}")
        print(f"Images uploaded:         {self.stats['images_uploaded']}")
        print(f"Images failed:           {self.stats['images_failed']}")
        print(f"Products skipped:        {self.stats['products_skipped']}")
        print(f"Folders matched:         {self.stats['folders_matched']}")
        print(f"Folders unmatched:       {self.stats['folders_unmatched']}")
        print("=" * 60)

        if unmatched_folders:
            print(f"\n⚠️  {len(unmatched_folders)} folders had no matching product tags:")
            for folder in unmatched_folders[:10]:  # Show first 10
                print(f"  - {folder}")
            if len(unmatched_folders) > 10:
                print(f"  ... and {len(unmatched_folders) - 10} more")

        if unmatched_products:
            print(f"\n⚠️  {len(unmatched_products)} products had no matching folders:")
            for product in unmatched_products[:10]:  # Show first 10
                print(f"  - {product.get('title')} (ID: {product.get('id')})")
            if len(unmatched_products) > 10:
                print(f"  ... and {len(unmatched_products) - 10} more")

        print()


def main():
    """Main entry point."""
    print("=" * 60)
    print("Shopify Bulk Image Uploader")
    print("=" * 60)
    print()

    # Get configuration from environment variables or user input
    store_name = os.environ.get("SHOPIFY_STORE_NAME", "")
    access_token = os.environ.get("SHOPIFY_ACCESS_TOKEN", "")

    if not store_name:
        store_name = input("Store name (e.g., 'myshop' for myshop.myshopify.com): ").strip()
    if not access_token:
        access_token = input("Admin API Access Token: ").strip()

    if not store_name or not access_token:
        print("Error: Store name and access token are required.")
        print("Set SHOPIFY_STORE_NAME and SHOPIFY_ACCESS_TOKEN environment variables,")
        print("or create a .env file (see .env.example).")
        sys.exit(1)

    # Dry run option
    dry_run_input = input("\nDry run mode? (y/n, default: n): ").strip().lower()
    dry_run = dry_run_input == 'y'

    print()

    # Initialize uploader
    uploader = ShopifyBulkUploader(store_name, access_token)

    # Fetch all products
    products = uploader.fetch_all_products()

    if not products:
        uploader.log("No products found. Exiting.", "ERROR")
        sys.exit(1)

    # Select image directory
    base_dir = uploader.select_image_directory()

    # Get folder names
    folder_names = uploader.get_folder_names(base_dir)

    if not folder_names:
        uploader.log("No folders found in selected directory. Exiting.", "ERROR")
        sys.exit(1)

    # Match products to folders
    matched, unmatched_folders, unmatched_products = uploader.match_products_to_folders(
        products, folder_names
    )

    if not matched:
        uploader.log("No matches found between product tags and folder names. Exiting.", "ERROR")
        sys.exit(1)

    # Confirm before proceeding
    print(f"\nReady to process {len(matched)} products with matching folders.")
    if dry_run:
        print("(DRY RUN - no actual uploads will occur)")

    confirm = input("Continue? (y/n): ").strip().lower()
    if confirm != 'y':
        print("Operation cancelled.")
        sys.exit(0)

    print()

    # Process uploads
    start_time = time.time()
    uploader.process_uploads(base_dir, matched, dry_run)
    elapsed_time = time.time() - start_time

    # Print summary
    uploader.print_summary(unmatched_folders, unmatched_products)

    print(f"Total time: {elapsed_time:.2f} seconds")

    # Save log
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    log_filename = f"shopify_upload_log_{timestamp}.csv"
    uploader.save_csv_log(log_filename)

    print(f"\nComplete! Detailed log saved to: {log_filename}")


if __name__ == "__main__":
    main()
