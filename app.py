"""Flask web application for Cos Blogs and CosBot (LangChain + OpenRouter)."""

from __future__ import annotations

import os
import hmac
import csv
import hashlib
import io
import re
import secrets
import uuid
from collections import Counter
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

try:
    from PIL import Image
    from PIL import ImageOps
except ImportError:
    Image = None

from dotenv import dotenv_values, load_dotenv
from flask import Flask, abort, jsonify, render_template, request, session
from werkzeug.utils import secure_filename

DOTENV_PATH = Path(__file__).resolve().with_name(".env")
load_dotenv(dotenv_path=DOTENV_PATH)

_configured_openrouter_key = os.getenv("OPENROUTER_API_KEY", "").strip()
if not _configured_openrouter_key or _configured_openrouter_key == "your_openrouter_api_key_here":
    load_dotenv(dotenv_path=DOTENV_PATH, override=True)


def _configured_admin_password() -> str:
    """Resolve the admin password from this project's .env, then process env."""
    project_value = dotenv_values(dotenv_path=DOTENV_PATH).get(
        "COSBLOGS_ADMIN_PASSWORD"
    )
    if isinstance(project_value, str) and project_value.strip():
        return project_value.strip()
    return os.getenv("COSBLOGS_ADMIN_PASSWORD", "").strip()

from chatbot import (
    AVAILABLE_OPENROUTER_MODELS,
    ask_product_chatbot,
    get_openrouter_api_key,
    get_openrouter_model,
)
from database import (
    CATEGORIES,
    HAIR_TYPES,
    PRODUCT_CATEGORIES,
    SKIN_TYPES,
    add_comment,
    authenticate_user,
    create_catalog_brand,
    create_review,
    create_user,
    delete_review,
    get_brand_by_slug,
    get_catalog_product,
    get_catalog_product_by_name,
    get_review,
    get_stats,
    get_user_by_id,
    init_db,
    list_brands,
    list_catalog_products,
    list_reviews_for_product,
    list_reviews,
    save_catalog_product,
    set_catalog_products_audience,
    remove_catalog_product_image,
    create_catalogue_image,
    list_catalogue_images,
    set_catalogue_image_status,
    delete_catalogue_image,
    has_catalogue_image_hash,
    toggle_helpful,
    update_catalog_brand,
    update_review,
)


def create_app(db_path: str | None = None) -> Flask:
    """Create and configure the Cos Blogs Flask application."""
    app = Flask(__name__)
    app.secret_key = os.getenv("FLASK_SECRET_KEY") or secrets.token_hex(32)
    app.config["MAX_CONTENT_LENGTH"] = 64 * 1024 * 1024
    app.config["SESSION_COOKIE_HTTPONLY"] = True
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
    app.config["COS_BLOGS_DB"] = db_path
    upload_dir = Path(app.root_path) / "static" / "uploads"

    init_db(db_path=db_path)

    def _admin_configured() -> bool:
        return bool(_configured_admin_password())

    def _admin_required():
        if not session.get("cosblogs_admin"):
            return jsonify({"error": "Admin sign-in is required."}), 401
        return None

    def _read_product_payload() -> dict[str, Any]:
        if request.is_json:
            return request.get_json(silent=True) or {}
        return request.form.to_dict()

    def _validate_upload_size(image) -> int:
        image.stream.seek(0, os.SEEK_END)
        size = image.stream.tell()
        image.stream.seek(0)
        if size > 5 * 1024 * 1024:
            raise ValueError("Each image file must be 5 MB or smaller.")
        return size

    def _store_product_image() -> str:
        image = request.files.get("image_file")
        if not image or not image.filename:
            return ""
        _validate_upload_size(image)
        if request.form.get("image_rights_confirmed") != "true":
            raise ValueError("Confirm that you have permission to publish this product image.")
        filename = secure_filename(image.filename)
        extension = Path(filename).suffix.lower()
        signatures = {
            ".jpg": ("JPEG", lambda data: data.startswith(b"\xff\xd8\xff")),
            ".jpeg": ("JPEG", lambda data: data.startswith(b"\xff\xd8\xff")),
            ".png": ("PNG", lambda data: data.startswith(b"\x89PNG\r\n\x1a\n")),
            ".webp": (
                "WEBP",
                lambda data: len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP",
            ),
        }
        format_info = signatures.get(extension)
        if not format_info:
            raise ValueError("Upload a JPEG, PNG, or WebP product photo.")
        signature = image.stream.read(12)
        image.stream.seek(0)
        if not format_info[1](signature):
            raise ValueError("The uploaded file does not match its image format.")
        if Image is None:
            raise ValueError("Image processing support is unavailable on this server.")
        try:
            with Image.open(image.stream) as checked:
                detected_format = checked.format
                width, height = checked.size
                checked.verify()
        except Exception as exc:
            raise ValueError("The uploaded image is damaged or invalid.") from exc
        if detected_format != format_info[0]:
            raise ValueError("The uploaded file contents do not match its extension.")
        if width < 300 or height < 300:
            raise ValueError("Upload an image at least 300 x 300 pixels.")
        if width > 6000 or height > 6000:
            raise ValueError("Image dimensions cannot exceed 6000 x 6000 pixels.")
        image.stream.seek(0)
        upload_dir.mkdir(parents=True, exist_ok=True)
        stored_name = f"{uuid.uuid4().hex}{extension}"
        image.save(upload_dir / stored_name)
        return f"uploads/{stored_name}"

    def _store_central_image() -> str:
        image = request.files.get("image_file")
        if not image or not image.filename:
            return ""
        _validate_upload_size(image)
        if request.form.get("rights_confirmed") != "true":
            raise ValueError("Confirm that you have permission to publish this image.")
        filename = secure_filename(image.filename)
        extension = Path(filename).suffix.lower()
        if extension not in {".jpg", ".jpeg", ".png", ".webp"}:
            raise ValueError("Upload a JPEG, PNG, or WebP image.")
        if Image is None:
            raise ValueError("Image processing support is unavailable on this server.")
        expected_format = {
            ".jpg": "JPEG", ".jpeg": "JPEG", ".png": "PNG", ".webp": "WEBP"
        }[extension]
        try:
            with Image.open(image.stream) as source:
                if source.format != expected_format:
                    raise ValueError("The uploaded file contents do not match its extension.")
                source.load()
                width, height = source.size
                if width < 300 or height < 300:
                    raise ValueError("Upload an image at least 300 x 300 pixels.")
                if width > 8000 or height > 8000:
                    raise ValueError("Image dimensions cannot exceed 8000 x 8000 pixels.")
                try:
                    source = ImageOps.exif_transpose(source)
                except Exception:
                    pass
                if source.mode not in {"RGB", "RGBA"}:
                    source = source.convert("RGB")
                if source.width > 2400 or source.height > 2400:
                    source.thumbnail((2400, 2400), Image.Resampling.LANCZOS)
                upload_dir.mkdir(parents=True, exist_ok=True)
                stored_name = f"{uuid.uuid4().hex}.webp"
                source.save(
                    upload_dir / stored_name,
                    "WEBP",
                    quality=82,
                    method=6,
                )
        except ValueError:
            raise
        except Exception as exc:
            raise ValueError("The uploaded image is damaged or invalid.") from exc
        return f"uploads/{stored_name}"

    def _remove_product_image(image_path: str) -> None:
        if not image_path.startswith("uploads/"):
            return
        target = (Path(app.root_path) / "static" / image_path).resolve()
        if target.parent == upload_dir.resolve() and target.is_file():
            target.unlink()

    def _store_brand_logo() -> str:
        image = request.files.get("logo_file")
        if not image or not image.filename:
            return ""
        _validate_upload_size(image)
        if request.form.get("logo_rights_confirmed") != "true":
            raise ValueError("Confirm that you have permission to publish this brand logo.")
        filename = secure_filename(image.filename)
        extension = Path(filename).suffix.lower()
        if extension not in {".jpg", ".jpeg", ".png", ".webp"}:
            raise ValueError("Upload a JPEG, PNG, or WebP brand logo.")
        if Image is None:
            raise ValueError("Image processing support is unavailable on this server.")
        upload_dir.mkdir(parents=True, exist_ok=True)
        stored_name = f"brand-{uuid.uuid4().hex}{extension}"
        expected_format = {
            ".jpg": "JPEG", ".jpeg": "JPEG", ".png": "PNG", ".webp": "WEBP"
        }[extension]
        try:
            with Image.open(image.stream) as checked:
                detected_format = checked.format
                width, height = checked.size
                checked.verify()
        except Exception as exc:
            raise ValueError("The uploaded logo is damaged or invalid.") from exc
        if detected_format != expected_format:
            raise ValueError("The uploaded file contents do not match its extension.")
        if width < 100 or height < 100 or width > 3000 or height > 3000:
            raise ValueError("Logo dimensions must be between 100 and 3000 pixels.")
        image.stream.seek(0)
        image.save(upload_dir / stored_name)
        return f"uploads/{stored_name}"

    def _bulk_image_inventory(uploads):
        if len(uploads) > 30:
            raise ValueError("Upload no more than 30 images per batch.")
        files = []
        filename_counts: Counter[str] = Counter()
        persisted_hashes: set[str] = set()
        if upload_dir.is_dir():
            for existing_file in upload_dir.iterdir():
                if (
                    existing_file.suffix.lower() not in {".jpg", ".jpeg", ".png", ".webp"}
                    or not existing_file.is_file()
                    or existing_file.resolve().parent != upload_dir.resolve()
                    or existing_file.stat().st_size > 5 * 1024 * 1024
                ):
                    continue
                persisted_hashes.add(
                    hashlib.sha256(existing_file.read_bytes()).hexdigest()
                )
        for upload in uploads:
            raw_filename = str(upload.filename or "").replace("\\", "/").rsplit("/", 1)[-1]
            safe_filename = secure_filename(raw_filename)
            if safe_filename:
                filename_counts[safe_filename.casefold()] += 1
            data = upload.stream.read(5 * 1024 * 1024 + 1)
            upload.stream.seek(0)
            record = {
                "filename": safe_filename,
                "original_filename": raw_filename,
                "content": data,
                "sha256": hashlib.sha256(data).hexdigest(),
                "valid": True,
                "error": "",
                "status": "unmatched",
            }
            if not safe_filename:
                record["valid"] = False
                record["error"] = "Filename is empty or invalid after sanitization."
            elif len(data) > 5 * 1024 * 1024:
                record["valid"] = False
                record["error"] = "Each image file must be 5 MB or smaller."
            else:
                extension = Path(safe_filename).suffix.lower()
                signatures = {
                    ".jpg": ("JPEG", lambda item: item.startswith(b"\xff\xd8\xff")),
                    ".jpeg": ("JPEG", lambda item: item.startswith(b"\xff\xd8\xff")),
                    ".png": ("PNG", lambda item: item.startswith(b"\x89PNG\r\n\x1a\n")),
                    ".webp": (
                        "WEBP",
                        lambda item: len(item) >= 12 and item[:4] == b"RIFF" and item[8:12] == b"WEBP",
                    ),
                }
                signature = signatures.get(extension)
                if not signature:
                    record["valid"] = False
                    record["error"] = "Only JPEG, PNG, and WebP files are accepted."
                elif not signature[1](data):
                    record["valid"] = False
                    record["error"] = "File contents do not match the image extension."
                elif Image is None:
                    record["valid"] = False
                    record["error"] = "Image processing support is unavailable."
                else:
                    try:
                        with Image.open(io.BytesIO(data)) as checked:
                            detected_format = checked.format
                            checked.verify()
                        with Image.open(io.BytesIO(data)) as checked:
                            width, height = checked.size
                        if detected_format != signature[0]:
                            raise ValueError(
                                f"File extension {extension} does not match the detected image format."
                            )
                        if width < 300 or height < 300 or width > 8000 or height > 8000:
                            raise ValueError("Image dimensions must be between 300 and 8000 pixels.")
                    except (OSError, ValueError) as exc:
                        record["valid"] = False
                        record["error"] = str(exc) or "The image is damaged or invalid."
            files.append(record)

        hash_counts = Counter(
            item["sha256"] for item in files if item["valid"]
        )
        for item in files:
            if not item["valid"]:
                item["status"] = "invalid"
            elif filename_counts[item["filename"].casefold()] > 1:
                item["status"] = "duplicate"
                item["error"] = "Duplicate uploaded filename; matching is ambiguous."
            elif (
                hash_counts[item["sha256"]] > 1
                or item["sha256"] in persisted_hashes
                or has_catalogue_image_hash(
                    item["sha256"], db_path=app.config["COS_BLOGS_DB"]
                )
            ):
                item["status"] = "duplicate"
                item["error"] = "Duplicate image content already exists."
        return files

    def _parse_import_manifest(upload, mode: str):
        if not upload or not upload.filename:
            raise ValueError("Choose a CSV manifest.")
        raw = upload.stream.read(2 * 1024 * 1024 + 1)
        if len(raw) > 2 * 1024 * 1024:
            raise ValueError("CSV manifests must be 2 MB or smaller.")
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise ValueError("CSV must be encoded as UTF-8.") from exc
        reader = csv.DictReader(io.StringIO(text))
        if not reader.fieldnames:
            raise ValueError("CSV must include a header row.")
        normalize = lambda key: re.sub(r"[^a-z0-9]+", "_", (key or "").strip().lower()).strip("_")
        normalized_headers = [normalize(key) for key in reader.fieldnames]
        if len(normalized_headers) != len(set(normalized_headers)):
            raise ValueError("CSV contains duplicate columns after header normalization.")
        required_header_groups = (
            (
                ("brand_name", "brand"),
                ("product_name", "product"),
                ("category",),
                ("product_description", "description"),
                ("image_filename", "filename", "product_image_filename"),
                ("official_product_page_url", "official_product_url", "official_url", "source_url"),
                ("image_source", "image_source_url", "source_of_image"),
                (
                    "image_licence_permission_details",
                    "image_license_permission_details",
                    "image_licence",
                    "image_license",
                    "licence_permissions",
                    "license_permissions",
                ),
            )
            if mode == "products"
            else (
                ("image_filename", "filename"),
                ("alt_text", "alternative_text"),
                ("image_source", "image_source_url", "source_of_image"),
                (
                    "image_licence_permission_details",
                    "image_license_permission_details",
                    "image_licence",
                    "image_license",
                    "licence_permissions",
                    "license_permissions",
                ),
            )
        )
        missing_headers = [
            aliases[0]
            for aliases in required_header_groups
            if not any(alias in normalized_headers for alias in aliases)
        ]
        if missing_headers:
            raise ValueError(
                "CSV is missing required columns: "
                + ", ".join(missing_headers)
                + ". Download the matching CSV template for the required headers."
            )
        rows = []
        for index, row in enumerate(reader, start=2):
            if len(rows) >= 200:
                raise ValueError("Import no more than 200 CSV rows at once.")
            rows.append(
                {
                    normalize(key): (value or "").strip()
                    for key, value in row.items()
                    if key is not None
                }
            )
        if not rows:
            raise ValueError("CSV contains no data rows.")
        return rows

    def _manifest_value(row: dict[str, str], *names: str) -> str:
        for name in names:
            value = row.get(name, "")
            if value:
                return value
        return ""

    def _plan_bulk_import(mode: str, csv_upload, image_uploads):
        if mode not in {"products", "editorial"}:
            raise ValueError("Choose a product or editorial import.")
        manifest_rows = _parse_import_manifest(csv_upload, mode)
        files = _bulk_image_inventory(image_uploads)
        file_by_name: dict[str, list[dict[str, Any]]] = {}
        for image in files:
            if image["filename"]:
                file_by_name.setdefault(image["filename"].casefold(), []).append(image)
        used_filenames: Counter[str] = Counter()
        seen_products: set[tuple[str, str]] = set()
        brands_by_name = {
            brand["name"].casefold(): brand for brand in list_brands(
                db_path=app.config["COS_BLOGS_DB"]
            )
        }
        rows = []
        for index, raw in enumerate(manifest_rows, start=2):
            if mode == "products":
                brand_name = _manifest_value(raw, "brand_name", "brand")
                product_name = _manifest_value(raw, "product_name", "product")
                category = raw.get("category", "")
                description = _manifest_value(
                    raw, "product_description", "description"
                )
                filename = _manifest_value(
                    raw, "image_filename", "filename", "product_image_filename"
                )
                product_url = _manifest_value(
                    raw, "official_product_page_url", "official_product_url",
                    "official_url", "source_url"
                )
                image_source = _manifest_value(
                    raw, "image_source", "image_source_url", "source_of_image"
                )
                license_note = _manifest_value(
                    raw,
                    "image_licence_permission_details",
                    "image_license_permission_details",
                    "image_licence",
                    "image_license",
                    "licence_permissions",
                    "license_permissions",
                )
                audience = _manifest_value(raw, "audience") or "unspecified"
                alt_text = (
                    f"Product packshot of {product_name} by {brand_name}"
                    if product_name and brand_name
                    else ""
                )
            else:
                brand_name = product_name = category = description = product_url = ""
                filename = _manifest_value(raw, "image_filename", "filename")
                image_source = _manifest_value(
                    raw, "image_source", "image_source_url", "source_of_image"
                )
                license_note = _manifest_value(
                    raw,
                    "image_licence_permission_details",
                    "image_license_permission_details",
                    "image_licence",
                    "image_license",
                    "licence_permissions",
                    "license_permissions",
                )
                alt_text = _manifest_value(raw, "alt_text", "alternative_text")
                audience = "unspecified"
                brand_name = _manifest_value(raw, "brand_name", "brand")
                product_name = _manifest_value(raw, "product_name", "product")
                category = raw.get("category", "")
            attribution = _manifest_value(
                raw, "attribution", "photographer_attribution"
            )

            errors = []
            brand = None
            duplicate_product = False
            if mode == "products":
                if not brand_name or not product_name or not category:
                    errors.append("Brand name, product name and category are required.")
                brand = brands_by_name.get(brand_name.casefold())
                if brand_name and not brand:
                    errors.append("Brand is not in the existing catalogue.")
                if category and category not in PRODUCT_CATEGORIES:
                    errors.append("Category is not supported.")
                if audience not in {"women", "men", "unisex", "unspecified"}:
                    errors.append("Audience must be women, men, unisex or unspecified.")
                if len(product_name) > 200 or len(description) > 10000:
                    errors.append("Product name or description exceeds its allowed length.")
                if product_url and (
                    not product_url.lower().startswith("https://")
                    or urlparse(product_url).hostname is None
                    or urlparse(product_url).username
                    or urlparse(product_url).password
                ):
                    errors.append("Official product page URL must be a valid HTTPS URL.")
                product_key = (brand_name.casefold(), product_name.casefold())
                if brand and product_name:
                    duplicate_product = bool(
                        get_catalog_product_by_name(
                            brand_name,
                            product_name,
                            db_path=app.config["COS_BLOGS_DB"],
                        )
                    ) or product_key in seen_products
                    seen_products.add(product_key)

            safe_reference = secure_filename(
                filename.replace("\\", "/").rsplit("/", 1)[-1]
            )
            matched_files = file_by_name.get(safe_reference.casefold(), []) if safe_reference else []
            image = matched_files[0] if len(matched_files) == 1 else None
            match_status = "matched" if image else "unmatched"
            if len(matched_files) > 1:
                match_status = "duplicate"
            elif image and image["status"] != "unmatched":
                match_status = image["status"]
            elif image:
                used_filenames[image["filename"].casefold()] += 1
            if filename and not safe_reference:
                match_status = "invalid"
            if image and used_filenames[image["filename"].casefold()] > 1:
                match_status = "duplicate"
            if image and match_status == "matched":
                if not image_source:
                    errors.append("Image source is required for a matched photograph.")
                elif (
                    not image_source.lower().startswith("https://")
                    or not urlparse(image_source).hostname
                ):
                    errors.append("Image source must be a valid HTTPS URL.")
                if not license_note:
                    errors.append("Image licence/permission details are required.")
            if mode == "editorial":
                if not filename or not alt_text or not image_source or not license_note:
                    errors.append(
                        "Filename, alt text, image source and licence details are required."
                    )
            warnings = []
            if filename and match_status == "unmatched":
                warnings.append(
                    f"Image '{filename}' was not found. The CSV filename must exactly match an uploaded filename, including its extension."
                )
            elif image and match_status == "invalid":
                warnings.append(
                    f"Image '{filename}' failed validation: {image['error']}"
                )
            elif image and match_status == "duplicate":
                warnings.append(
                    f"Image '{filename}' is duplicated; no ambiguous image will be attached."
                )
            if mode == "editorial" and warnings:
                errors.extend(warnings)

            rows.append(
                {
                    "row": index,
                    "brand_name": brand_name,
                    "product_name": product_name,
                    "category": category,
                    "audience": audience,
                    "image_filename": filename,
                    "image_status": match_status,
                    "duplicate_product": duplicate_product,
                    "errors": errors,
                    "warnings": warnings,
                    "ready": not errors and not duplicate_product and (
                        mode == "products" or match_status == "matched"
                    ),
                    "brand_slug": brand["slug"] if brand else "",
                    "brand_id": brand["id"] if brand else None,
                    "description": description,
                    "product_url": product_url,
                    "image_source": image_source,
                    "license_note": license_note,
                    "alt_text": alt_text,
                    "attribution": attribution,
                    "_image": image,
                }
            )
        reference_counts = Counter(
            secure_filename(
                row["image_filename"].replace("\\", "/").rsplit("/", 1)[-1]
            ).casefold()
            for row in rows
            if row["image_filename"]
        )
        for row in rows:
            referenced_name = secure_filename(
                row["image_filename"].replace("\\", "/").rsplit("/", 1)[-1]
            ).casefold() if row["image_filename"] else ""
            if referenced_name and reference_counts[referenced_name] > 1:
                row["image_status"] = "duplicate"
                row["ready"] = row["ready"] and mode == "products"
                warning = (
                    f"Image '{row['image_filename']}' is referenced by multiple CSV rows; "
                    "it will not be attached to avoid an ambiguous match."
                )
                if warning not in row["warnings"]:
                    row["warnings"].append(warning)
                if mode == "editorial" and warning not in row["errors"]:
                    row["errors"].append(warning)
        referenced = {
            secure_filename(row["image_filename"].replace("\\", "/").rsplit("/", 1)[-1]).casefold()
            for row in rows
            if row["image_filename"]
        }
        for image in files:
            if image["status"] == "unmatched":
                image["status"] = (
                    "matched"
                    if image["filename"].casefold() in referenced
                    else "unmatched"
                )
        safe_rows = [
            {key: value for key, value in row.items() if not key.startswith("_")}
            for row in rows
        ]
        return {
            "rows": rows,
            "files": files,
            "public_rows": safe_rows,
            "summary": {
                "ready": sum(row["ready"] for row in rows),
                "failed": sum(
                    bool(row["errors"])
                    or (mode == "editorial" and row["image_status"] != "matched")
                    for row in rows
                ),
                "duplicates": sum(row["duplicate_product"] or row["image_status"] == "duplicate" for row in rows),
                "unmatched": sum(
                    row["image_status"] in {"unmatched", "invalid"}
                    for row in rows
                    if row["image_filename"]
                ),
                "unmatched_files": sum(
                    item["status"] in {"unmatched", "invalid"} for item in files
                ),
            },
        }

    def _save_bulk_webp(image: dict[str, Any]) -> str:
        if Image is None:
            raise ValueError("Image processing support is unavailable.")
        try:
            with Image.open(io.BytesIO(image["content"])) as source:
                source = ImageOps.exif_transpose(source)
                if source.mode not in {"RGB", "RGBA"}:
                    source = source.convert("RGB")
                source.thumbnail((2400, 2400), Image.Resampling.LANCZOS)
                upload_dir.mkdir(parents=True, exist_ok=True)
                stored_name = f"bulk-{uuid.uuid4().hex}.webp"
                source.save(upload_dir / stored_name, "WEBP", quality=82, method=6)
        except Exception as exc:
            raise ValueError("Could not optimize the uploaded image.") from exc
        return f"uploads/{stored_name}"

    def _current_user() -> dict[str, Any] | None:
        user_id = session.get("user_id")
        if not user_id:
            return None
        user = get_user_by_id(int(user_id), db_path=app.config["COS_BLOGS_DB"])
        if not user:
            session.pop("user_id", None)
        return user

    def _voter_key() -> str:
        user = _current_user()
        if user:
            return f"user:{user['id']}"
        if "guest_voter_id" not in session:
            session["guest_voter_id"] = uuid.uuid4().hex
        return f"guest:{session['guest_voter_id']}"

    @app.get("/")
    def index():
        hero_images = list_catalogue_images(
            image_type="editorial",
            approved_only=True,
            db_path=app.config["COS_BLOGS_DB"],
        )
        hero = next(
            (image for image in hero_images if image["local_path"] or image["approved_url"]),
            None,
        )
        return render_template("index.html", hero_image=hero)

    @app.get("/beauty")
    def womens_beauty():
        return index()

    grooming_categories = {
        "skincare": ("Skincare", "Sunscreen", "Cleanser", "Moisturizer", "Serum"),
        "haircare": ("Haircare",),
        "beard-care": ("Beard Care",),
        "fragrance": ("Fragrance",),
        "body-care": ("Body Care",),
    }
    mens_brand_categories = (
        ("skincare", "Men's Skincare", (
            "CeraVe", "The Ordinary", "Minimalist", "Kiehl's", "Cetaphil",
            "L'Oréal Men Expert",
        )),
        ("haircare", "Haircare", (
            "L'Oréal Men Expert", "Beardo", "Man Matters", "Ustraa",
        )),
        ("beard-care", "Beard & Grooming", (
            "Beardo", "Man Matters", "Ustraa", "Bombay Shaving Company", "Gillette",
        )),
        ("body-care", "Body Care", (
            "Nivea Men", "Beardo", "Ustraa", "Gillette",
        )),
        ("fragrance", "Fragrance", ("Dior", "Davidoff", "Armani")),
    )
    all_grooming_categories = tuple(dict.fromkeys(
        category
        for categories in grooming_categories.values()
        for category in categories
    ))

    @app.get("/men")
    @app.get("/men/<category_slug>")
    def mens_grooming(category_slug: str = ""):
        if category_slug and category_slug not in grooming_categories:
            abort(404)
        category_titles = {
            "skincare": "Men's Skincare",
            "haircare": "Haircare",
            "beard-care": "Beard & Grooming",
            "fragrance": "Fragrance",
            "body-care": "Body Care",
        }
        brands_by_name = {
            brand["name"].casefold(): brand
            for brand in list_brands(
                db_path=app.config["COS_BLOGS_DB"], audience="men"
            )
        }
        directory_categories = [
            {
                "slug": slug,
                "title": title,
                "brands": [
                    brands_by_name[name.casefold()]
                    for name in brand_names
                    if name.casefold() in brands_by_name
                ],
            }
            for slug, title, brand_names in mens_brand_categories
            if not category_slug or category_slug == slug
        ]
        directory_brand_count = sum(
            len(category["brands"]) for category in directory_categories
        )
        return render_template(
            "men.html",
            category_slug=category_slug,
            category_title=category_titles.get(category_slug, "Men's Grooming"),
            category_values=grooming_categories.get(category_slug, all_grooming_categories),
            directory_categories=directory_categories,
            directory_brand_count=directory_brand_count,
        )

    @app.get("/brands")
    def brand_directory():
        return render_template("brands.html")

    @app.get("/brands/<slug>")
    def brand_collection(slug: str):
        audience = request.args.get("audience", "")
        if audience not in {"", "men"}:
            abort(400)
        brand = get_brand_by_slug(
            slug,
            db_path=app.config["COS_BLOGS_DB"],
            audience=audience,
        )
        if not brand:
            abort(404)
        return render_template("brand.html", brand=brand, audience=audience)

    @app.get("/products/<int:product_id>")
    def product_detail(product_id: int):
        product = get_catalog_product(product_id, db_path=app.config["COS_BLOGS_DB"])
        if not product:
            abort(404)
        gallery = list_catalogue_images(
            image_type="product",
            product_id=product_id,
            approved_only=True,
            db_path=app.config["COS_BLOGS_DB"],
        )
        return render_template("product.html", product=product, gallery=gallery)

    @app.get("/admin")
    def admin_page():
        return render_template("admin.html")

    @app.get("/about")
    def about_page():
        return render_template("legal.html", page_title="About Cos Blogs", page_heading="About Cos Blogs", page_content=[
            "Cos Blogs is a beauty discovery and community review platform for skincare, makeup, haircare, sun care, fragrance and body care.",
            "Catalogue product facts are displayed only when an administrator supplies a source. Community reviews are personal experiences, not verified product claims.",
        ])

    @app.get("/privacy")
    def privacy_page():
        return render_template("legal.html", page_title="Privacy Policy", page_heading="Privacy Policy", page_content=[
            "Cos Blogs stores account details, submitted reviews and comments in its SQLite database. Passwords are stored as secure hashes.",
            "Do not submit payment details, medical records or other sensitive personal information.",
            "Chat messages are sent to the configured OpenRouter provider only when CosBot is used.",
        ])

    @app.get("/terms")
    def terms_page():
        return render_template("legal.html", page_title="Terms of Use", page_heading="Terms of Use", page_content=[
            "Reviews and comments must describe a genuine personal experience and must not contain unlawful, abusive or deceptive content.",
            "CosBot provides general educational information and does not diagnose or treat medical conditions.",
            "External shopping links are provided for convenience and are not endorsements or guarantees of price or availability.",
        ])

    @app.get("/affiliate-disclosure")
    def affiliate_disclosure_page():
        return render_template("legal.html", page_title="Affiliate Disclosure", page_heading="Affiliate Disclosure", page_content=[
            "Cos Blogs may add affiliate links in the future. Any product link using affiliate tracking must be clearly disclosed on this page.",
            "At present, no affiliate programme is configured and no affiliate relationship is implied.",
        ])

    @app.get("/contact")
    def contact_page():
        return render_template("legal.html", page_title="Contact", page_heading="Contact Cos Blogs", page_content=[
            "For catalogue corrections, image permission requests or platform questions, contact the site administrator.",
            "No public contact address is currently configured. Do not send passwords or medical records.",
        ])

    @app.get("/api/health")
    def health():
        return jsonify(
            {
                "status": "ok",
                "openrouter_configured": bool(get_openrouter_api_key()),
                "default_model": get_openrouter_model(),
                "models": AVAILABLE_OPENROUTER_MODELS,
                "categories": CATEGORIES,
                "skin_types": SKIN_TYPES,
                "hair_types": HAIR_TYPES,
                "product_categories": PRODUCT_CATEGORIES,
                "stats": get_stats(db_path=app.config["COS_BLOGS_DB"]),
            }
        )

    @app.get("/api/auth/me")
    def auth_me():
        return jsonify({"user": _current_user()})

    @app.post("/api/auth/register")
    def auth_register():
        payload = request.get_json(silent=True) or {}
        try:
            user = create_user(
                username=str(payload.get("username", "")),
                password=str(payload.get("password", "")),
                display_name=str(payload.get("display_name", "")),
                skin_type=str(payload.get("skin_type", "All")),
                db_path=app.config["COS_BLOGS_DB"],
            )
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
        session["user_id"] = user["id"]
        return jsonify({"user": user}), 201

    @app.post("/api/auth/login")
    def auth_login():
        payload = request.get_json(silent=True) or {}
        user = authenticate_user(
            username=str(payload.get("username", "")),
            password=str(payload.get("password", "")),
            db_path=app.config["COS_BLOGS_DB"],
        )
        if not user:
            return jsonify({"error": "Invalid username or password."}), 401
        session["user_id"] = user["id"]
        return jsonify({"user": user})

    @app.post("/api/auth/logout")
    def auth_logout():
        session.pop("user_id", None)
        return jsonify({"ok": True})

    @app.get("/api/images")
    def api_list_public_images():
        image_type = request.args.get("type", "")
        if image_type not in {"", "product", "brand", "editorial", "review"}:
            return jsonify({"error": "Invalid image type."}), 400
        product_id = request.args.get("product_id", "")
        parsed_product_id = int(product_id) if product_id.isdigit() else None
        if product_id and parsed_product_id is None:
            return jsonify({"error": "Product identifier must be a whole number."}), 400
        images = list_catalogue_images(
            image_type=image_type,
            product_id=parsed_product_id,
            approved_only=True,
            db_path=app.config["COS_BLOGS_DB"],
        )
        return jsonify({"images": images})

    @app.get("/api/reviews")
    def api_list_reviews():
        reviews = list_reviews(
            search=request.args.get("search", ""),
            category=request.args.get("category", ""),
            skin_type=request.args.get("skin_type", ""),
            sort=request.args.get("sort", "newest"),
            db_path=app.config["COS_BLOGS_DB"],
        )
        return jsonify(
            {
                "reviews": reviews,
                "stats": get_stats(db_path=app.config["COS_BLOGS_DB"]),
            }
        )

    @app.get("/api/brands")
    def api_list_brands():
        return jsonify({"brands": list_brands(db_path=app.config["COS_BLOGS_DB"])})

    @app.get("/api/brands/<slug>")
    def api_get_brand(slug: str):
        brand = get_brand_by_slug(slug, db_path=app.config["COS_BLOGS_DB"])
        if not brand:
            return jsonify({"error": "Brand not found."}), 404
        return jsonify({"brand": brand})

    @app.get("/api/products")
    def api_list_products():
        audience = request.args.get("audience", "")
        sort_by = request.args.get("sort", "")
        if audience and audience not in {"men", "women"}:
            return jsonify({"error": "Audience must be men or women."}), 400
        if sort_by and sort_by not in {"name_asc", "name_desc", "rating_desc", "newest"}:
            return jsonify({"error": "Unsupported product sort order."}), 400
        categories = [
            item.strip() for item in request.args.get("categories", "").split(",")
            if item.strip()
        ]
        try:
            products, total = list_catalog_products(
                search=request.args.get("search", ""),
                brand_slug=request.args.get("brand", ""),
                category=request.args.get("category", ""),
                skin_type=request.args.get("skin_type", ""),
                hair_type=request.args.get("hair_type", ""),
                ingredients=request.args.get("ingredients", ""),
                limit=int(request.args.get("limit", "48")),
                offset=int(request.args.get("offset", "0")),
                db_path=app.config["COS_BLOGS_DB"],
                audience=audience,
                categories=categories,
                sort_by=sort_by,
            )
        except ValueError:
            return jsonify({"error": "Product page limit and offset must be whole numbers."}), 400
        return jsonify({"products": products, "total": total})

    @app.get("/api/admin/import/templates/<mode>")
    def api_admin_import_template(mode: str):
        denied = _admin_required()
        if denied:
            return denied
        headers = {
            "products": [
                "Brand name", "Product name", "Category", "Product description",
                "Image filename", "Official product page URL", "Image source",
                "Image licence/permission details", "Audience",
            ],
            "editorial": [
                "Image filename", "Alt text", "Image source",
                "Image licence/permission details", "Attribution",
            ],
        }
        if mode not in headers:
            abort(404)
        output = io.StringIO(newline="")
        csv.writer(output).writerow(headers[mode])
        filename = f"cos-blogs-{mode}-import-template.csv"
        return app.response_class(
            output.getvalue(),
            mimetype="text/csv",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    @app.get("/api/products/<int:product_id>")
    def api_get_product(product_id: int):
        product = get_catalog_product(product_id, db_path=app.config["COS_BLOGS_DB"])
        if not product:
            return jsonify({"error": "Product not found."}), 404
        return jsonify({"product": product})

    @app.get("/api/products/<int:product_id>/reviews")
    def api_list_product_reviews(product_id: int):
        product = get_catalog_product(product_id, db_path=app.config["COS_BLOGS_DB"])
        if not product:
            return jsonify({"error": "Product not found."}), 404
        reviews = list_reviews_for_product(
            product["brand"], product["name"], db_path=app.config["COS_BLOGS_DB"]
        )
        return jsonify({"reviews": reviews})

    @app.post("/api/admin/import/preview")
    def api_admin_import_preview():
        denied = _admin_required()
        if denied:
            return denied
        try:
            plan = _plan_bulk_import(
                request.form.get("import_type", ""),
                request.files.get("csv_file"),
                request.files.getlist("images"),
            )
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
        return jsonify(
            {
                "rows": plan["public_rows"],
                "files": [
                    {
                        "filename": item["filename"],
                        "status": item["status"],
                        "error": item["error"],
                    }
                    for item in plan["files"]
                ],
                "summary": plan["summary"],
            }
        )

    @app.post("/api/admin/import/commit")
    def api_admin_import_commit():
        denied = _admin_required()
        if denied:
            return denied
        if request.form.get("permission_confirmed") != "true":
            return jsonify(
                {"error": "Confirm that you have permission to publish the supplied images."}
            ), 400
        try:
            mode = request.form.get("import_type", "")
            plan = _plan_bulk_import(
                mode,
                request.files.get("csv_file"),
                request.files.getlist("images"),
            )
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400

        report = []
        uploaded_by_filename = {}
        for item in plan["files"]:
            if item["valid"] and item["status"] == "matched":
                uploaded_by_filename[item["filename"].casefold()] = item
        for row in plan["rows"]:
            if not row["ready"]:
                status = (
                    "duplicate"
                    if row["duplicate_product"] or row["image_status"] == "duplicate"
                    else "unmatched"
                    if row["image_status"] in {"unmatched", "invalid"}
                    else "failed"
                )
                report.append(
                    {
                        "row": row["row"],
                        "brand": row["brand_name"],
                        "product": row["product_name"],
                        "status": status,
                        "message": "; ".join(row["errors"])
                        or f"Image match status: {row['image_status']}.",
                    }
                )
                continue
            image = row["_image"]
            if image and row["image_status"] == "matched":
                image = uploaded_by_filename.get(image["filename"].casefold())
            else:
                image = None
            local_path = ""
            try:
                if mode == "products":
                    product = save_catalog_product(
                        {
                            "brand_slug": row["brand_slug"],
                            "name": row["product_name"],
                            "category": row["category"],
                            "audience": row["audience"],
                            "description": row["description"],
                            "source_url": row["product_url"],
                            "is_verified": False,
                        },
                        db_path=app.config["COS_BLOGS_DB"],
                    )
                    if image:
                        local_path = _save_bulk_webp(image)
                        create_catalogue_image(
                            {
                                "image_type": "product",
                                "brand_id": row["brand_id"],
                                "product_id": product["id"],
                                "source_url": row["image_source"],
                                "license_note": row["license_note"],
                                "attribution": "",
                                "alt_text": row["alt_text"],
                                "permission_confirmed": True,
                            },
                            local_path=local_path,
                            content_sha256=image["sha256"],
                            db_path=app.config["COS_BLOGS_DB"],
                        )
                        message = "Product imported; image awaits admin approval."
                    else:
                        message = "Product imported without a matched image."
                    if row["warnings"]:
                        message += " " + " ".join(row["warnings"])
                else:
                    local_path = _save_bulk_webp(image)
                    create_catalogue_image(
                        {
                            "image_type": "editorial",
                            "source_url": row["image_source"],
                            "license_note": row["license_note"],
                            "attribution": row["attribution"],
                            "alt_text": row["alt_text"],
                            "permission_confirmed": True,
                        },
                        local_path=local_path,
                        content_sha256=image["sha256"],
                        db_path=app.config["COS_BLOGS_DB"],
                    )
                    message = "Editorial image imported; it awaits admin approval."
                report.append(
                    {
                        "row": row["row"],
                        "brand": row["brand_name"],
                        "product": row["product_name"],
                        "status": "successful",
                        "message": message,
                    }
                )
                if mode == "products" and row["image_filename"]:
                    if row["image_status"] in {"unmatched", "invalid"}:
                        report.append(
                            {
                                "row": row["row"],
                                "brand": row["brand_name"],
                                "product": row["product_name"],
                                "status": "unmatched",
                                "message": (
                                    " ".join(row["warnings"])
                                    or f"Image {row['image_filename']} was not attached ({row['image_status']})."
                                ),
                            }
                        )
                    elif row["image_status"] == "duplicate":
                        report.append(
                            {
                                "row": row["row"],
                                "brand": row["brand_name"],
                                "product": row["product_name"],
                                "status": "duplicate",
                                "message": (
                                    f"Duplicate image {row['image_filename']} was not attached."
                                ),
                            }
                        )
            except (ValueError, LookupError) as exc:
                if local_path:
                    _remove_product_image(local_path)
                report.append(
                    {
                        "row": row["row"],
                        "brand": row["brand_name"],
                        "product": row["product_name"],
                        "status": "failed",
                        "message": str(exc),
                    }
                )
        for image in plan["files"]:
            if image["status"] in {"unmatched", "duplicate", "invalid"}:
                report.append(
                    {
                        "type": "image",
                        "row": None,
                        "brand": "",
                        "product": image["filename"],
                        "status": "failed" if image["status"] == "invalid" else image["status"],
                        "message": image["error"] or "Image file was not matched to a CSV row.",
                    }
                )
        counts = {
            key: sum(1 for entry in report if entry["status"] == key)
            for key in ("successful", "failed", "unmatched", "duplicate")
        }
        return jsonify({"report": report, "summary": counts})

    @app.get("/api/admin/images")
    def api_admin_list_images():
        denied = _admin_required()
        if denied:
            return denied
        images = list_catalogue_images(
            image_type=request.args.get("type", ""),
            approved_only=False,
            db_path=app.config["COS_BLOGS_DB"],
        )
        return jsonify({"images": images})

    @app.post("/api/admin/images")
    def api_admin_create_image():
        denied = _admin_required()
        if denied:
            return denied
        payload = _read_product_payload()
        payload["permission_confirmed"] = (
            request.form.get("rights_confirmed") == "true"
        )
        content_sha256 = ""
        incoming_image = request.files.get("image_file")
        if incoming_image and incoming_image.filename:
            content_sha256 = hashlib.sha256(incoming_image.stream.read()).hexdigest()
            incoming_image.stream.seek(0)
        local_path = ""
        try:
            local_path = _store_central_image()
            image = create_catalogue_image(
                payload,
                local_path=local_path,
                content_sha256=content_sha256,
                db_path=app.config["COS_BLOGS_DB"],
            )
        except (ValueError, LookupError) as exc:
            if local_path:
                _remove_product_image(local_path)
            status = 404 if isinstance(exc, LookupError) else 400
            return jsonify({"error": str(exc)}), status
        return jsonify({"image": image}), 201

    @app.put("/api/admin/images/<int:image_id>")
    def api_admin_update_image_status(image_id: int):
        denied = _admin_required()
        if denied:
            return denied
        payload = request.get_json(silent=True) or {}
        try:
            image = set_catalogue_image_status(
                image_id,
                str(payload.get("approval_status", "")),
                db_path=app.config["COS_BLOGS_DB"],
            )
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
        if not image:
            return jsonify({"error": "Image not found."}), 404
        return jsonify({"image": image})

    @app.delete("/api/admin/images/<int:image_id>")
    def api_admin_delete_image(image_id: int):
        denied = _admin_required()
        if denied:
            return denied
        image = delete_catalogue_image(
            image_id, db_path=app.config["COS_BLOGS_DB"]
        )
        if not image:
            return jsonify({"error": "Image not found."}), 404
        if image["local_path"]:
            _remove_product_image(image["local_path"])
        return jsonify({"ok": True})

    @app.get("/api/admin/session")
    def api_admin_session():
        return jsonify(
            {
                "configured": _admin_configured(),
                "authenticated": bool(session.get("cosblogs_admin")),
            }
        )

    @app.post("/api/admin/login")
    def api_admin_login():
        admin_password = _configured_admin_password()
        if not admin_password.strip():
            return jsonify({"error": "Set COSBLOGS_ADMIN_PASSWORD in the server environment first."}), 503
        payload = request.get_json(silent=True) or {}
        supplied = str(payload.get("password", "")).strip()
        if not hmac.compare_digest(supplied.encode("utf-8"), admin_password.encode("utf-8")):
            return jsonify({"error": "Incorrect admin password."}), 401
        session["cosblogs_admin"] = True
        return jsonify({"authenticated": True})

    @app.post("/api/admin/logout")
    def api_admin_logout():
        session.pop("cosblogs_admin", None)
        return jsonify({"authenticated": False})

    @app.post("/api/admin/brands")
    def api_admin_create_brand():
        denied = _admin_required()
        if denied:
            return denied
        payload = _read_product_payload()
        try:
            brand = create_catalog_brand(
                str(payload.get("name", "")),
                str(payload.get("description", "")),
                category=str(payload.get("category", "")),
                official_url=str(payload.get("official_url", "")),
                db_path=app.config["COS_BLOGS_DB"],
            )
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
        return jsonify({"brand": brand}), 201

    @app.put("/api/admin/brands/<slug>")
    def api_admin_update_brand(slug: str):
        denied = _admin_required()
        if denied:
            return denied
        logo_path = ""
        try:
            logo_path = _store_brand_logo()
            payload = _read_product_payload()
            existing = get_brand_by_slug(slug, db_path=app.config["COS_BLOGS_DB"])
            brand = update_catalog_brand(
                slug,
                str(payload.get("description", "")),
                category=str(payload.get("category", "")),
                official_url=str(payload.get("official_url", "")),
                logo_path=logo_path,
                db_path=app.config["COS_BLOGS_DB"],
            )
        except ValueError as exc:
            if logo_path:
                _remove_product_image(logo_path)
            return jsonify({"error": str(exc)}), 400
        if not brand:
            return jsonify({"error": "Brand not found."}), 404
        if logo_path and existing and existing["logo_path"] != logo_path:
            _remove_product_image(existing["logo_path"])
        return jsonify({"brand": brand})

    @app.post("/api/admin/products")
    def api_admin_create_product():
        denied = _admin_required()
        if denied:
            return denied
        image_path = ""
        try:
            image_path = _store_product_image()
            product = save_catalog_product(
                _read_product_payload(),
                image_path=image_path,
                db_path=app.config["COS_BLOGS_DB"],
            )
        except ValueError as exc:
            if image_path:
                _remove_product_image(image_path)
            return jsonify({"error": str(exc)}), 400
        return jsonify({"product": product}), 201

    @app.post("/api/admin/products/audience")
    def api_admin_set_products_audience():
        denied = _admin_required()
        if denied:
            return denied
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            return jsonify({"error": "A JSON request body is required."}), 400
        try:
            updated_count = set_catalog_products_audience(
                payload.get("product_ids"),
                payload.get("audience"),
                db_path=app.config["COS_BLOGS_DB"],
            )
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
        except LookupError as exc:
            return jsonify({"error": str(exc)}), 404
        return jsonify({"updated_count": updated_count})

    @app.put("/api/admin/products/<int:product_id>")
    def api_admin_update_product(product_id: int):
        denied = _admin_required()
        if denied:
            return denied
        existing = get_catalog_product(product_id, db_path=app.config["COS_BLOGS_DB"])
        if not existing:
            return jsonify({"error": "Product not found."}), 404
        new_image_path = ""
        try:
            new_image_path = _store_product_image()
            product = save_catalog_product(
                _read_product_payload(),
                image_path=new_image_path,
                product_id=product_id,
                db_path=app.config["COS_BLOGS_DB"],
            )
        except (ValueError, LookupError) as exc:
            if new_image_path:
                _remove_product_image(new_image_path)
            status = 404 if isinstance(exc, LookupError) else 400
            return jsonify({"error": str(exc)}), status
        if new_image_path and existing["image_path"] != new_image_path:
            _remove_product_image(existing["image_path"])
        return jsonify({"product": product})

    @app.delete("/api/admin/products/<int:product_id>/image")
    def api_admin_remove_product_image(product_id: int):
        denied = _admin_required()
        if denied:
            return denied
        existing = get_catalog_product(product_id, db_path=app.config["COS_BLOGS_DB"])
        if not existing:
            return jsonify({"error": "Product not found."}), 404
        product = remove_catalog_product_image(
            product_id, db_path=app.config["COS_BLOGS_DB"]
        )
        if existing["image_path"]:
            _remove_product_image(existing["image_path"])
        return jsonify({"product": product})

    @app.get("/api/reviews/<int:review_id>")
    def api_get_review(review_id: int):
        review = get_review(review_id, db_path=app.config["COS_BLOGS_DB"])
        if not review:
            return jsonify({"error": "Review not found."}), 404
        return jsonify({"review": review})

    @app.post("/api/reviews")
    def api_create_review():
        payload = request.get_json(silent=True) or {}
        user = _current_user()
        try:
            review = create_review(
                payload, user=user, db_path=app.config["COS_BLOGS_DB"]
            )
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
        return jsonify(
            {
                "review": review,
                "stats": get_stats(db_path=app.config["COS_BLOGS_DB"]),
            }
        ), 201

    @app.put("/api/reviews/<int:review_id>")
    def api_update_review(review_id: int):
        user = _current_user()
        if not user:
            return jsonify({"error": "Please sign in to edit your review."}), 401
        payload = request.get_json(silent=True) or {}
        try:
            review = update_review(
                review_id,
                payload,
                user_id=user["id"],
                db_path=app.config["COS_BLOGS_DB"],
            )
        except LookupError as exc:
            return jsonify({"error": str(exc)}), 404
        except PermissionError as exc:
            return jsonify({"error": str(exc)}), 403
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
        return jsonify(
            {
                "review": review,
                "stats": get_stats(db_path=app.config["COS_BLOGS_DB"]),
            }
        )

    @app.delete("/api/reviews/<int:review_id>")
    def api_delete_review(review_id: int):
        user = _current_user()
        if not user:
            return jsonify({"error": "Please sign in to delete your review."}), 401
        try:
            delete_review(
                review_id, user_id=user["id"], db_path=app.config["COS_BLOGS_DB"]
            )
        except LookupError as exc:
            return jsonify({"error": str(exc)}), 404
        except PermissionError as exc:
            return jsonify({"error": str(exc)}), 403
        return jsonify(
            {
                "ok": True,
                "stats": get_stats(db_path=app.config["COS_BLOGS_DB"]),
            }
        )

    @app.post("/api/reviews/<int:review_id>/helpful")
    def api_toggle_helpful(review_id: int):
        try:
            result = toggle_helpful(
                review_id,
                voter_key=_voter_key(),
                db_path=app.config["COS_BLOGS_DB"],
            )
        except LookupError as exc:
            return jsonify({"error": str(exc)}), 404
        return jsonify(result)

    @app.post("/api/reviews/<int:review_id>/comments")
    def api_add_comment(review_id: int):
        payload = request.get_json(silent=True) or {}
        user = _current_user()
        author_name = (
            user["display_name"]
            if user
            else str(payload.get("author_name", "")).strip() or "Beauty Reader"
        )
        try:
            comment = add_comment(
                review_id=review_id,
                author_name=author_name,
                body=str(payload.get("body", "")),
                user_id=user["id"] if user else None,
                db_path=app.config["COS_BLOGS_DB"],
            )
        except LookupError as exc:
            return jsonify({"error": str(exc)}), 404
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
        return jsonify({"comment": comment}), 201

    @app.post("/api/chat")
    def api_chat():
        payload = request.get_json(silent=True) or {}
        question = str(payload.get("question", ""))
        history = payload.get("history") or []
        product_hint = str(payload.get("product_hint", ""))
        model_override = str(payload.get("model", "")).strip() or None

        try:
            result = ask_product_chatbot(
                question=question,
                history=history,
                product_hint=product_hint,
                model_override=model_override,
                db_path=app.config["COS_BLOGS_DB"],
            )
            return jsonify(result)
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
        except Exception as exc:
            return (
                jsonify(
                    {
                        "error": (
                            "OpenRouter request failed. Please check your OPENROUTER_API_KEY "
                            f"and selected model. Details: {exc}"
                        )
                    }
                ),
                502,
            )

    return app


app = create_app()

if __name__ == "__main__":
    port = int(os.getenv("PORT", "5000"))
    app.run(host="127.0.0.1", port=port, debug=True)
