"""Integration tests for Cos Blogs Flask app, SQLite DB, and LangChain OpenRouter chatbot."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from io import BytesIO
from unittest.mock import patch

from langchain_core.runnables import RunnableLambda
from PIL import Image

from app import create_app
from chatbot import (
    OPENROUTER_BASE_URL,
    ask_product_chatbot,
    build_openrouter_llm,
    get_openrouter_api_key,
)
from database import save_catalog_product, search_reviews_for_chatbot


class CosBlogsTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.tmp.close()
        self.app = create_app(db_path=self.tmp.name)
        self.client = self.app.test_client()

    def tearDown(self) -> None:
        if os.path.exists(self.tmp.name):
            os.unlink(self.tmp.name)

    def login_admin(self) -> None:
        with patch.dict(os.environ, {"COSBLOGS_ADMIN_PASSWORD": "secure-admin-test"}):
            with patch(
                "app.dotenv_values",
                return_value={"COSBLOGS_ADMIN_PASSWORD": "secure-admin-test"},
            ):
                response = self.client.post(
                    "/api/admin/login",
                    json={"password": "secure-admin-test"},
                )
        self.assertEqual(response.status_code, 200)

    def test_home_and_health_endpoints(self) -> None:
        home_res = self.client.get("/")
        self.assertEqual(home_res.status_code, 200)
        self.assertIn(b"Cos Blogs", home_res.data)
        self.assertNotIn(b"chatApiKeyInput", home_res.data)
        self.assertNotIn(b"sk-or-v1-", home_res.data)

        health_res = self.client.get("/api/health")
        self.assertEqual(health_res.status_code, 200)
        data = health_res.get_json()
        self.assertEqual(data["status"], "ok")
        self.assertGreaterEqual(data["stats"]["total_reviews"], 8)

    def test_central_image_library_upload_preview_status_and_public_filtering(self) -> None:
        with patch.dict(
            os.environ, {"COSBLOGS_ADMIN_PASSWORD": "secure-admin-test"}
        ), patch(
            "app.dotenv_values",
            return_value={"COSBLOGS_ADMIN_PASSWORD": "secure-admin-test"},
        ):
            login = self.client.post(
                "/api/admin/login",
                json={"password": "secure-admin-test"},
            )
            self.assertEqual(login.status_code, 200)

            png = BytesIO()
            Image.new("RGBA", (300, 300), (194, 145, 160, 255)).save(png, "PNG")
            png.seek(0)
            upload = self.client.post(
                "/api/admin/images",
                data={
                    "image_type": "editorial",
                    "alt_text": "A woman applying face serum",
                    "source_url": "https://example.test/licensing",
                    "license_note": "Test approved permission",
                    "attribution": "Test licensed source",
                    "rights_confirmed": "true",
                    "image_file": (png, "beauty-editorial.png"),
                },
                content_type="multipart/form-data",
            )
            self.assertEqual(upload.status_code, 201)
            image = upload.get_json()["image"]
            image_id = image["id"]
            self.assertEqual(image["approval_status"], "pending")
            self.assertFalse(
                any(
                    item["id"] == image_id
                    for item in self.client.get(
                        "/api/images?type=editorial"
                    ).get_json()["images"]
                )
            )

            approved = self.client.put(
                f"/api/admin/images/{image_id}",
                json={"approval_status": "approved"},
            )
            self.assertEqual(approved.status_code, 200)
            public_images = self.client.get(
                "/api/images?type=editorial"
            ).get_json()["images"]
            self.assertTrue(any(item["id"] == image_id for item in public_images))

            delete = self.client.delete(f"/api/admin/images/{image_id}")
            self.assertEqual(delete.status_code, 200)
            local_path = image["local_path"]
            if local_path:
                stored = Path(__file__).resolve().parents[1] / "static" / local_path
                stored.unlink(missing_ok=True)

    def test_bulk_product_import_exact_matching_approval_and_duplicates(self) -> None:
        self.login_admin()
        unmatched_csv = (
            "Brand name,Product name,Category,Product description,Image filename,"
            "Official product page URL,Image source,Image licence/permission details\n"
            "Rhode,Unmatched Bulk Item,Serum,Description,wrong-name.jpg,"
            "https://brand.example/unmatched,https://source.example/image,Permission note\n"
        )
        image_buffer = BytesIO()
        Image.new("RGB", (320, 320), (80, 90, 100)).save(image_buffer, "JPEG")
        unmatched_preview = self.client.post(
            "/api/admin/import/preview",
            data={
                "import_type": "products",
                "csv_file": (BytesIO(unmatched_csv.encode("utf-8")), "products.csv"),
                "images": [
                    (BytesIO(image_buffer.getvalue()), "different-name.jpg", "image/jpeg")
                ],
            },
            content_type="multipart/form-data",
        )
        unmatched_row = unmatched_preview.get_json()["rows"][0]
        self.assertEqual(unmatched_row["image_status"], "unmatched")
        self.assertTrue(unmatched_row["ready"])
        self.assertIn("exactly match", unmatched_row["warnings"][0])

        csv_text = (
            "Brand name,Product name,Category,Product description,Image filename,"
            "Official product page URL,Image source,Image licence/permission details,Audience\n"
            "Rhode,Bulk Test Serum,Serum,CSV supplied description,bulk-packshot.jpg,"
            "https://brand.example/bulk-test,https://source.example/asset,"
            "Permission granted for this test,men\n"
        )
        png = BytesIO()
        Image.new("RGB", (320, 320), (150, 100, 120)).save(png, "JPEG")
        image_bytes = png.getvalue()
        payload = {
            "import_type": "products",
            "permission_confirmed": "true",
            "csv_file": (BytesIO(csv_text.encode("utf-8")), "products.csv"),
            "images": [(BytesIO(image_bytes), "bulk-packshot.jpg", "image/jpeg")],
        }
        preview = self.client.post(
            "/api/admin/import/preview",
            data=payload,
            content_type="multipart/form-data",
        )
        self.assertEqual(preview.status_code, 200)
        preview_data = preview.get_json()
        self.assertEqual(preview_data["rows"][0]["image_status"], "matched")
        self.assertTrue(preview_data["rows"][0]["ready"])

        payload["csv_file"] = (BytesIO(csv_text.encode("utf-8")), "products.csv")
        payload["images"] = [(BytesIO(image_bytes), "bulk-packshot.jpg", "image/jpeg")]
        imported = self.client.post(
            "/api/admin/import/commit",
            data=payload,
            content_type="multipart/form-data",
        )
        self.assertEqual(imported.status_code, 200)
        self.assertEqual(imported.get_json()["summary"]["successful"], 1)

        products = self.client.get("/api/products?search=Bulk%20Test%20Serum").get_json()
        product = products["products"][0]
        self.assertEqual(product["audience"], "men")
        self.assertFalse(product["image_path"])
        men_results = self.client.get(
            "/api/products?audience=men&categories=Serum&search=Bulk%20Test"
        ).get_json()
        self.assertEqual(men_results["total"], 1)
        images = self.client.get("/api/admin/images?type=product").get_json()["images"]
        added_image = next(
            image for image in images if image["product_id"] == product["id"]
        )
        self.assertEqual(added_image["approval_status"], "pending")
        approved = self.client.put(
            f"/api/admin/images/{added_image['id']}",
            json={"approval_status": "approved"},
        )
        self.assertEqual(approved.status_code, 200)
        product = self.client.get(f"/api/products/{product['id']}").get_json()["product"]
        self.assertTrue(product["image_path"].endswith(".webp"))

        payload["csv_file"] = (BytesIO(csv_text.encode("utf-8")), "products.csv")
        payload["images"] = [(BytesIO(image_bytes), "bulk-packshot.jpg", "image/jpeg")]
        duplicate_preview = self.client.post(
            "/api/admin/import/preview",
            data=payload,
            content_type="multipart/form-data",
        )
        duplicate_data = duplicate_preview.get_json()
        self.assertTrue(duplicate_data["rows"][0]["duplicate_product"])
        self.assertEqual(duplicate_data["files"][0]["status"], "duplicate")

        deleted = self.client.delete(f"/api/admin/images/{added_image['id']}")
        self.assertEqual(deleted.status_code, 200)

    def test_bulk_import_rejects_missing_permissions_and_invalid_image_files(self) -> None:
        self.login_admin()
        no_permission = self.client.post(
            "/api/admin/import/commit",
            data={"import_type": "editorial"},
            content_type="multipart/form-data",
        )
        self.assertEqual(no_permission.status_code, 400)
        self.assertIn("permission", no_permission.get_json()["error"].lower())

        csv_text = (
            "Image filename,Alt text,Image source,Image licence/permission details,Attribution\n"
            "editorial.jpg,Person applying moisturiser,https://source.example/photo,"
            "Permission granted for this test,Photographer test\n"
        )
        invalid = BytesIO(b"not an image")
        preview = self.client.post(
            "/api/admin/import/preview",
            data={
                "import_type": "editorial",
                "csv_file": (BytesIO(csv_text.encode("utf-8")), "editorial.csv"),
                "images": [(invalid, "editorial.jpg", "image/jpeg")],
            },
            content_type="multipart/form-data",
        )
        self.assertEqual(preview.status_code, 200)
        data = preview.get_json()
        self.assertEqual(data["files"][0]["status"], "invalid")
        self.assertEqual(data["rows"][0]["image_status"], "invalid")
        self.assertEqual(data["summary"]["failed"], 1)

        valid_png = BytesIO()
        Image.new("RGB", (320, 320), (21, 33, 45)).save(valid_png, "PNG")
        valid_png.seek(0)
        mime_independent = self.client.post(
            "/api/admin/import/preview",
            data={
                "import_type": "editorial",
                "csv_file": (
                    BytesIO(
                        (
                            "Image filename,Alt text,Image source,Image licence/permission details,Attribution\n"
                            "photo.png,Test editorial image,https://source.example/photo,"
                            "Permission granted for this test,Test photographer\n"
                        ).encode("utf-8")
                    ),
                    "editorial.csv",
                ),
                "images": [(valid_png, "photo.png", "application/octet-stream")],
            },
            content_type="multipart/form-data",
        )
        self.assertEqual(mime_independent.status_code, 200)
        self.assertEqual(mime_independent.get_json()["files"][0]["status"], "matched")
        self.assertTrue(mime_independent.get_json()["rows"][0]["ready"])

        with patch.dict(os.environ, {"COSBLOGS_ALLOWED_IMAGE_HOSTS": ""}):
            remote = self.client.post(
                "/api/admin/images",
                data={
                    "image_type": "editorial",
                    "alt_text": "Remote image disabled test",
                    "approved_url": "https://images.example.test/photo.webp",
                    "source_url": "https://images.example.test/licence",
                    "license_note": "Permission note",
                    "rights_confirmed": "true",
                },
            )
        self.assertEqual(remote.status_code, 400)
        self.assertIn("Remote images are disabled", remote.get_json()["error"])

    def test_bulk_editorial_import_uses_separate_pending_image_queue(self) -> None:
        self.login_admin()
        csv_text = (
            "Image filename,Alt text,Image source,Image licence/permission details,Attribution\n"
            "licensed-editorial.jpg,Adult woman applying facial serum,https://source.example/image,"
            "Licensed for this site,Photographer credit\n"
        )
        image = BytesIO()
        Image.new("RGB", (320, 320), (210, 190, 170)).save(image, "JPEG")
        image_bytes = image.getvalue()
        payload = {
            "import_type": "editorial",
            "permission_confirmed": "true",
            "csv_file": (BytesIO(csv_text.encode("utf-8")), "editorial.csv"),
            "images": [(BytesIO(image_bytes), "licensed-editorial.jpg", "image/jpeg")],
        }
        preview = self.client.post(
            "/api/admin/import/preview",
            data=payload,
            content_type="multipart/form-data",
        )
        self.assertTrue(preview.get_json()["rows"][0]["ready"])
        payload["csv_file"] = (BytesIO(csv_text.encode("utf-8")), "editorial.csv")
        payload["images"] = [(BytesIO(image_bytes), "licensed-editorial.jpg", "image/jpeg")]
        imported = self.client.post(
            "/api/admin/import/commit",
            data=payload,
            content_type="multipart/form-data",
        )
        self.assertEqual(imported.get_json()["summary"]["successful"], 1)
        images = self.client.get("/api/admin/images?type=editorial").get_json()["images"]
        editorial = next(
            item for item in images if item["alt_text"] == "Adult woman applying facial serum"
        )
        self.assertEqual(editorial["approval_status"], "pending")
        self.assertEqual(editorial["attribution"], "Photographer credit")
        self.client.delete(f"/api/admin/images/{editorial['id']}")

    def test_home_editorial_and_footer_pages(self) -> None:
        home = self.client.get("/")
        self.assertEqual(home.status_code, 200)
        self.assertIn(b'discoveryCategories', home.data)
        self.assertIn(b'trendingHeading', home.data)
        self.assertIn(b'Approved editorial image pending', home.data)
        self.assertIn(b'Affiliate disclosure', home.data)

        for path in (
            "/about",
            "/contact",
            "/privacy",
            "/terms",
            "/affiliate-disclosure",
        ):
            response = self.client.get(path)
            self.assertEqual(response.status_code, 200)

    def test_brand_directory_products_filters_and_product_reviews(self) -> None:
        brands_res = self.client.get("/api/brands")
        self.assertEqual(brands_res.status_code, 200)
        brands = brands_res.get_json()["brands"]
        self.assertGreaterEqual(len(brands), 25)
        rhode = next(brand for brand in brands if brand["name"] == "Rhode")
        self.assertEqual(rhode["product_count"], 6)

        rhode_products_res = self.client.get("/api/products?search=Rhode")
        self.assertEqual(rhode_products_res.status_code, 200)
        rhode_products = rhode_products_res.get_json()
        self.assertEqual(rhode_products["total"], 6)
        self.assertTrue(all(item["brand"] == "Rhode" for item in rhode_products["products"]))

        brand_page = self.client.get("/brands/rhode")
        self.assertEqual(brand_page.status_code, 200)
        self.assertIn(b"Rhode", brand_page.data)
        self.assertIn(b"Product photo not supplied", self.client.get(
            f"/products/{rhode_products['products'][0]['id']}"
        ).data)
        product_page = self.client.get(
            f"/products/{rhode_products['products'][0]['id']}"
        )
        self.assertIn(b"Where to buy", product_page.data)
        self.assertIn(b"Verified shopping links have not been added", product_page.data)

        rare_products = self.client.get("/api/products?brand=rare-beauty")
        self.assertEqual(rare_products.get_json()["total"], 1)
        product_id = rare_products.get_json()["products"][0]["id"]
        reviews = self.client.get(f"/api/products/{product_id}/reviews")
        self.assertEqual(reviews.status_code, 200)
        self.assertEqual(reviews.get_json()["reviews"][0]["brand"], "Rare Beauty")

    def test_mens_grooming_routes_and_shared_catalogue_filters(self) -> None:
        for path in ("/men", "/men/skincare", "/men/haircare", "/men/beard-care",
                     "/men/fragrance", "/men/body-care", "/beauty"):
            self.assertEqual(self.client.get(path).status_code, 200, path)
        self.assertEqual(self.client.get("/men/not-a-category").status_code, 404)
        landing = self.client.get("/men")
        self.assertIn(b"Men&#39;s Grooming", landing.data)
        self.assertIn(b"menBrand", landing.data)
        self.assertIn(b"menSort", landing.data)
        self.assertIn(b"Men's brand directory", landing.data)
        for brand_name in (
            "CeraVe", "The Ordinary", "Minimalist", "Kiehl&#39;s", "Cetaphil",
            "L&#39;Oréal Men Expert", "Beardo", "Man Matters", "Ustraa",
            "Bombay Shaving Company", "Gillette", "Nivea Men", "Dior",
            "Davidoff", "Armani",
        ):
            self.assertIn(brand_name.encode("utf-8"), landing.data)
        for path in (
            "/brands/cerave", "/brands/the-ordinary", "/brands/minimalist",
            "/brands/kiehl-s", "/brands/cetaphil", "/brands/l-or-al-men-expert",
            "/brands/beardo", "/brands/man-matters", "/brands/ustraa",
            "/brands/bombay-shaving-company", "/brands/gillette",
            "/brands/nivea-men", "/brands/dior", "/brands/davidoff",
            "/brands/armani",
        ):
            self.assertEqual(self.client.get(path).status_code, 200, path)
        mens_cerave = self.client.get("/brands/cerave?audience=men")
        self.assertEqual(mens_cerave.status_code, 200)
        self.assertIn(b'data-brand-audience="men"', mens_cerave.data)
        self.assertEqual(self.client.get("/brands/cerave?audience=invalid").status_code, 400)
        for category in (
            "Men&#39;s Skincare", "Haircare", "Beard &amp; Grooming", "Body Care",
            "Fragrance",
        ):
            self.assertIn(category.encode("utf-8"), landing.data)
        self.assertEqual(
            self.client.get("/api/products?audience=invalid").status_code, 400
        )
        self.assertEqual(
            self.client.get(
                "/api/products?audience=men&category=Fragrance"
            ).get_json()["total"],
            0,
            "Unclassified existing products must not be assumed to target men.",
        )
        self.login_admin()
        created = self.client.post(
            "/api/admin/products",
            json={
                "brand_slug": "cerave",
                "name": "Test Beard Balm",
                "category": "Beard Care",
                "audience": "men",
                "description": "Test catalogue entry.",
            },
        )
        self.assertEqual(created.status_code, 201)
        product = created.get_json()["product"]
        self.assertEqual(product["audience"], "men")
        filtered = self.client.get(
            "/api/products?audience=men&categories=Beard%20Care&sort=name_asc"
        ).get_json()
        self.assertEqual(filtered["total"], 1)
        self.assertEqual(filtered["products"][0]["id"], product["id"])
        detail = self.client.get(f"/products/{product['id']}")
        self.assertEqual(detail.status_code, 200)
        self.assertIn(b"Beard Care", detail.data)

    def test_where_to_buy_only_shows_verified_catalogue_links(self) -> None:
        unverified = save_catalog_product(
            {
                "brand_slug": "cerave",
                "name": "Unverified test listing",
                "category": "Skincare",
                "audience": "men",
                "amazon_url": "https://example.test/retailer",
            },
            db_path=self.tmp.name,
        )
        unverified_page = self.client.get(f"/products/{unverified['id']}")
        self.assertIn(b"Verified shopping links have not been added", unverified_page.data)
        self.assertNotIn(b"Amazon India", unverified_page.data)

        verified = save_catalog_product(
            {
                "brand_slug": "cerave",
                "name": "Verified test listing",
                "category": "Skincare",
                "audience": "men",
                "source_url": "https://example.test/brand/product",
                "amazon_url": "https://example.test/retailer",
                "is_verified": True,
            },
            db_path=self.tmp.name,
        )
        verified_page = self.client.get(f"/products/{verified['id']}")
        self.assertIn(b"Amazon India", verified_page.data)
        self.assertIn(b'href="https://example.test/retailer"', verified_page.data)

    def test_bulk_and_individual_audience_assignment_and_public_filters(self) -> None:
        denied = self.client.post(
            "/api/admin/products/audience",
            json={"product_ids": [1], "audience": "men"},
        )
        self.assertEqual(denied.status_code, 401)

        self.login_admin()
        dashboard = self.client.get("/admin")
        self.assertIn(b"selectAllAdminProducts", dashboard.data)
        self.assertIn(b"bulkAudienceValue", dashboard.data)
        self.assertIn(b"assignSelectedAudience", dashboard.data)
        product_specs = [
            ("cerave", "Audience Fixture Grooming Balm", "Beard Care"),
            ("cerave", "Audience Fixture Face Wash", "Cleanser"),
            ("rare-beauty", "Audience Fixture Face Serum", "Serum"),
            ("laneige", "Audience Fixture Moisturizer", "Moisturizer"),
        ]
        product_ids = []
        for brand_slug, name, category in product_specs:
            response = self.client.post(
                "/api/admin/products",
                json={
                    "brand_slug": brand_slug,
                    "name": name,
                    "category": category,
                    "description": "Audience classification test fixture.",
                    "key_ingredients": "Test ingredient",
                    "source_url": "https://brand.example/test-product",
                    "amazon_url": "https://www.amazon.in/test-product",
                    "flipkart_url": "https://www.flipkart.com/test-product",
                },
            )
            self.assertEqual(response.status_code, 201)
            product = response.get_json()["product"]
            self.assertEqual(product["audience"], "unspecified")
            product_ids.append(product["id"])

        invalid_audience = self.client.post(
            "/api/admin/products/audience",
            json={"product_ids": [product_ids[0]], "audience": "brand-based"},
        )
        self.assertEqual(invalid_audience.status_code, 400)
        missing_product = self.client.post(
            "/api/admin/products/audience",
            json={
                "product_ids": [product_ids[0], 999999],
                "audience": "men",
            },
        )
        self.assertEqual(missing_product.status_code, 404)
        unchanged = self.client.get(
            "/api/products?search=Audience%20Fixture%20Grooming%20Balm"
        ).get_json()["products"][0]
        self.assertEqual(unchanged["audience"], "unspecified")

        bulk_update = self.client.post(
            "/api/admin/products/audience",
            json={"product_ids": product_ids[:2], "audience": "men"},
        )
        self.assertEqual(bulk_update.status_code, 200)
        self.assertEqual(bulk_update.get_json()["updated_count"], 2)

        individual_update = self.client.post(
            "/api/admin/products/audience",
            json={"product_ids": [product_ids[1]], "audience": "unisex"},
        )
        self.assertEqual(individual_update.status_code, 200)
        self.assertEqual(individual_update.get_json()["updated_count"], 1)
        women_update = self.client.post(
            "/api/admin/products/audience",
            json={"product_ids": [product_ids[2]], "audience": "women"},
        )
        self.assertEqual(women_update.status_code, 200)

        def audience_product_ids(audience: str) -> set[int]:
            response = self.client.get(
                f"/api/products?audience={audience}&search=Audience%20Fixture"
            )
            self.assertEqual(response.status_code, 200)
            return {product["id"] for product in response.get_json()["products"]}

        self.assertEqual(
            audience_product_ids("men"),
            {product_ids[0], product_ids[1]},
        )
        self.assertEqual(
            audience_product_ids("women"),
            {product_ids[1], product_ids[2]},
        )

        preserved = self.client.get(
            "/api/products?search=Audience%20Fixture%20Grooming%20Balm"
        ).get_json()["products"][0]
        self.assertEqual(preserved["audience"], "men")
        self.assertEqual(
            preserved["description"],
            "Audience classification test fixture.",
        )
        self.assertEqual(preserved["key_ingredients"], "Test ingredient")
        self.assertEqual(
            preserved["source_url"],
            "https://brand.example/test-product",
        )
        self.assertEqual(
            preserved["amazon_url"],
            "https://www.amazon.in/test-product",
        )
        self.assertEqual(
            preserved["flipkart_url"],
            "https://www.flipkart.com/test-product",
        )

    def test_admin_import_templates_and_missing_header_diagnostics(self) -> None:
        self.login_admin()
        template = self.client.get("/api/admin/import/templates/editorial")
        self.assertEqual(template.status_code, 200)
        self.assertIn(b"Image filename,Alt text,Image source", template.data)
        self.assertEqual(
            self.client.get("/api/admin/import/templates/not-a-type").status_code,
            404,
        )
        malformed = self.client.post(
            "/api/admin/import/preview",
            data={
                "import_type": "editorial",
                "csv_file": (
                    BytesIO(b"Image filename,Image source\nphoto.jpg,https://source.example"),
                    "editorial.csv",
                ),
                "images": [],
            },
            content_type="multipart/form-data",
        )
        self.assertEqual(malformed.status_code, 400)
        self.assertIn("missing required columns", malformed.get_json()["error"].lower())

    def test_admin_login_rejects_incorrect_password(self) -> None:
        with patch.dict(os.environ, {"COSBLOGS_ADMIN_PASSWORD": "stale-process-value"}):
            with patch(
                "app.dotenv_values",
                return_value={"COSBLOGS_ADMIN_PASSWORD": "secure-admin-test"},
            ):
                response = self.client.post(
                    "/api/admin/login",
                    json={"password": "incorrect-password"},
                )
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.get_json()["error"], "Incorrect admin password.")

    def test_admin_login_uses_project_dotenv_and_trims_outer_whitespace(self) -> None:
        with patch.dict(os.environ, {"COSBLOGS_ADMIN_PASSWORD": "stale-process-value"}):
            with patch(
                "app.dotenv_values",
                return_value={"COSBLOGS_ADMIN_PASSWORD": " secure-admin-test "},
            ) as read_dotenv:
                response = self.client.post(
                    "/api/admin/login",
                    json={"password": "secure-admin-test"},
                )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.get_json()["authenticated"])
        self.assertEqual(read_dotenv.call_args.kwargs["dotenv_path"].name, ".env")

    def test_admin_catalogue_login_product_save_and_photo_upload(self) -> None:
        with patch.dict(os.environ, {"COSBLOGS_ADMIN_PASSWORD": "secure-admin-test"}):
            dotenv_patcher = patch(
                "app.dotenv_values",
                return_value={"COSBLOGS_ADMIN_PASSWORD": "secure-admin-test"},
            )
            dotenv_patcher.start()
            self.addCleanup(dotenv_patcher.stop)
            unauthorized = self.client.post(
                "/api/admin/brands",
                json={"name": "Test House"},
            )
            self.assertEqual(unauthorized.status_code, 401)

            login = self.client.post(
                "/api/admin/login",
                json={"password": "secure-admin-test"},
            )
            self.assertEqual(login.status_code, 200)

            brand = self.client.post(
                "/api/admin/brands",
                json={"name": "Test House", "description": "Admin-managed test brand."},
            )
            self.assertEqual(brand.status_code, 201)
            slug = brand.get_json()["brand"]["slug"]

            product = self.client.post(
                "/api/admin/products",
                json={
                    "brand_slug": slug,
                    "name": "Barrier Cream",
                    "category": "Moisturizer",
                    "key_ingredients": "Ceramides, glycerin",
                    "skin_types": "Dry, Sensitive",
                    "source_url": "https://example.test/products/barrier-cream",
                    "is_verified": True,
                },
            )
            self.assertEqual(product.status_code, 201)
            created_product = product.get_json()["product"]
            self.assertEqual(created_product["audience"], "unspecified")
            product_id = created_product["id"]
            ingredient_search = self.client.get("/api/products?ingredients=ceramides")
            self.assertEqual(ingredient_search.get_json()["total"], 1)
            filtered = self.client.get("/api/products?skin_type=Sensitive")
            self.assertTrue(any(item["id"] == product_id for item in filtered.get_json()["products"]))

            png = BytesIO()
            Image.new("RGBA", (300, 300), (194, 145, 160, 255)).save(png, "PNG")
            png.seek(0)
            upload = self.client.put(
                f"/api/admin/products/{product_id}",
                data={
                    "brand_slug": slug,
                    "name": "Barrier Cream",
                    "category": "Moisturizer",
                    "key_ingredients": "Ceramides, glycerin",
                    "skin_types": "Dry, Sensitive",
                    "source_url": "https://example.test/products/barrier-cream",
                    "is_verified": "true",
                    "image_file": (png, "packshot.png"),
                    "image_rights_confirmed": "true",
                },
                content_type="multipart/form-data",
            )
            self.assertEqual(upload.status_code, 200)
            image_path = upload.get_json()["product"]["image_path"]
            self.assertTrue(image_path.startswith("uploads/"))
            image_response = self.client.get(f"/static/{image_path}")
            self.assertEqual(image_response.status_code, 200)
            image_response.close()
            stored_image = Path(__file__).resolve().parents[1] / "static" / image_path
            remove_image = self.client.delete(
                f"/api/admin/products/{product_id}/image"
            )
            self.assertEqual(remove_image.status_code, 200)
            self.assertFalse(remove_image.get_json()["product"]["image_path"])
            stored_image.unlink(missing_ok=True)

    def test_auth_and_review_crud_ownership(self) -> None:
        # Register user A
        reg_a = self.client.post(
            "/api/auth/register",
            json={
                "username": "aanya_test",
                "password": "secret123",
                "display_name": "Aanya T.",
                "skin_type": "Combination",
            },
        )
        self.assertEqual(reg_a.status_code, 201)

        # Create review as user A
        create_res = self.client.post(
            "/api/reviews",
            json={
                "product_name": "Snail Mucin 96 Essence",
                "brand": "COSRX",
                "category": "Skincare",
                "rating": 5,
                "title": "Plumping hydration without heaviness",
                "content": "Leaves my skin bouncy every morning and calms redness.",
                "pros": "Soothing, glass-skin finish",
                "cons": "Slightly tacky for the first minute",
                "skin_type": "Combination",
                "would_repurchase": True,
                "price_paid": "$18",
            },
        )
        self.assertEqual(create_res.status_code, 201)
        review_id = create_res.get_json()["review"]["id"]

        # Edit review as owner
        edit_res = self.client.put(
            f"/api/reviews/{review_id}",
            json={
                "product_name": "Snail Mucin 96 Essence",
                "brand": "COSRX",
                "category": "Skincare",
                "rating": 4,
                "title": "Updated: Great hydration",
                "content": "Still great, takes a moment to absorb.",
                "skin_type": "Combination",
                "would_repurchase": True,
            },
        )
        self.assertEqual(edit_res.status_code, 200)
        self.assertEqual(edit_res.get_json()["review"]["rating"], 4)

        # Helpful vote & comment
        helpful_res = self.client.post(f"/api/reviews/{review_id}/helpful")
        self.assertEqual(helpful_res.status_code, 200)
        self.assertEqual(helpful_res.get_json()["helpful_count"], 1)

        comment_res = self.client.post(
            f"/api/reviews/{review_id}/comments",
            json={"body": "Loved this essence too!"},
        )
        self.assertEqual(comment_res.status_code, 201)

        # Logout and register user B -> cannot delete user A's review
        self.client.post("/api/auth/logout")
        self.client.post(
            "/api/auth/register",
            json={"username": "other_user", "password": "secret123"},
        )
        forbidden_del = self.client.delete(f"/api/reviews/{review_id}")
        self.assertEqual(forbidden_del.status_code, 403)

        # Login back as user A -> delete succeeds
        self.client.post("/api/auth/logout")
        self.client.post(
            "/api/auth/login",
            json={"username": "aanya_test", "password": "secret123"},
        )
        ok_del = self.client.delete(f"/api/reviews/{review_id}")
        self.assertEqual(ok_del.status_code, 200)

    def test_chatbot_without_openrouter_key_returns_helpful_fallback(self) -> None:
        with patch.dict(os.environ, {"OPENROUTER_API_KEY": ""}, clear=False):
            res = self.client.post(
                "/api/chat",
                json={"question": "Is Neutrogena Hydro Boost good for combination skin?"},
            )
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertFalse(data["configured"])
        self.assertIn("OPENROUTER_API_KEY", data["answer"])
        self.assertTrue(any("Hydro Boost" in s["product_name"] for s in data["sources"]))

    def test_openrouter_llm_configuration_and_grounded_chat(self) -> None:
        llm = build_openrouter_llm(api_key="sk-or-test-key", model="openai/gpt-4o-mini")
        self.assertEqual(llm.openai_api_base, OPENROUTER_BASE_URL)
        self.assertEqual(llm.model_name, "openai/gpt-4o-mini")

        with patch.dict(os.environ, {"OPENROUTER_API_KEY": "sk-or-test-key"}, clear=False):
            self.assertEqual(get_openrouter_api_key(), "sk-or-test-key")

        captured_prompts: list[str] = []

        def fake_llm(prompt_value):
            captured_prompts.append(prompt_value.to_string())
            return "Based on Aanya Sharma's 5/5 review on Cos Blogs, Hydro Boost absorbs fast."

        with patch.dict(os.environ, {"OPENROUTER_API_KEY": "sk-or-test-key"}, clear=False):
            with patch("chatbot.build_openrouter_llm", return_value=RunnableLambda(fake_llm)):
                res = self.client.post(
                    "/api/chat",
                    json={
                        "question": "What do people think of Hydro Boost?",
                        "history": [
                            {"role": "user", "content": "Hi CosBot"},
                            {"role": "assistant", "content": "Hello! How can I help?"},
                        ],
                    },
                )

        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertTrue(data["configured"])
        self.assertIn("Hydro Boost", data["answer"])
        self.assertTrue(len(captured_prompts) == 1)
        self.assertIn("Neutrogena", captured_prompts[0])
        self.assertIn("Aanya Sharma", captured_prompts[0])
        self.assertIn("customer opinions", captured_prompts[0])
        self.assertIn("Never invent a product's ingredients", captured_prompts[0])

    def test_general_skincare_question_includes_beauty_guidance(self) -> None:
        captured_prompts: list[str] = []

        def fake_llm(prompt_value):
            captured_prompts.append(prompt_value.to_string())
            return "SPF measures UVB protection; PA ratings describe UVA protection."

        with patch.dict(os.environ, {"OPENROUTER_API_KEY": "sk-or-test-key"}, clear=False):
            with patch("chatbot.build_openrouter_llm", return_value=RunnableLambda(fake_llm)):
                result = ask_product_chatbot(
                    "What is SPF and how does PA rating work?",
                    db_path=self.tmp.name,
                )

        self.assertIn("SPF measures UVB protection", result["answer"])
        self.assertIn("SPF 30 filters about 97%", captured_prompts[0])
        self.assertIn("PA grades indicate UVA protection", captured_prompts[0])
        self.assertIn("Do not diagnose diseases", captured_prompts[0])

    def test_general_grooming_question_uses_safe_grooming_guidance(self) -> None:
        captured_prompts: list[str] = []

        def fake_llm(prompt_value):
            captured_prompts.append(prompt_value.to_string())
            return "Use a clean razor and shave with hair growth when irritation is a concern."

        with patch.dict(os.environ, {"OPENROUTER_API_KEY": "sk-or-test-key"}, clear=False):
            with patch("chatbot.build_openrouter_llm", return_value=RunnableLambda(fake_llm)):
                result = ask_product_chatbot(
                    "How can I shave my beard without irritating sensitive skin?",
                    db_path=self.tmp.name,
                )

        self.assertIn("clean razor", result["answer"])
        self.assertIn("shaving", captured_prompts[0].lower())
        self.assertIn("Do not diagnose diseases", captured_prompts[0])

    def test_chatbot_uses_verified_catalogue_details_for_product_questions(self) -> None:
        save_catalog_product(
            {
                "brand_slug": "cerave",
                "name": "Verified Test Beard Serum",
                "category": "Beard Care",
                "audience": "men",
                "key_ingredients": "Glycerin and niacinamide",
                "source_url": "https://official.example/products/test-serum",
                "is_verified": True,
            },
            db_path=self.tmp.name,
        )
        captured_prompts: list[str] = []

        def fake_llm(prompt_value):
            captured_prompts.append(prompt_value.to_string())
            return "The verified catalogue lists glycerin and niacinamide."

        with patch.dict(os.environ, {"OPENROUTER_API_KEY": "sk-or-test-key"}, clear=False):
            with patch("chatbot.build_openrouter_llm", return_value=RunnableLambda(fake_llm)):
                result = ask_product_chatbot(
                    "Does Verified Test Beard Serum contain niacinamide?",
                    db_path=self.tmp.name,
                )

        self.assertIn("verified catalogue lists", result["answer"])
        self.assertIn("Key ingredients: Glycerin and niacinamide", captured_prompts[0])
        self.assertIn("admin-verified", captured_prompts[0])

    def test_product_ingredient_question_requests_verified_list(self) -> None:
        with patch.dict(os.environ, {"OPENROUTER_API_KEY": "sk-or-test-key"}, clear=False):
            with patch("chatbot.build_openrouter_llm") as mocked_llm:
                result = ask_product_chatbot(
                    "Does CeraVe Moisturizing Cream contain niacinamide?",
                    db_path=self.tmp.name,
                )

        self.assertEqual(result["sources"][0]["brand"], "CeraVe")
        self.assertIn("can't confirm whether it contains", result["answer"])
        self.assertIn("ingredient list from the packaging", result["answer"])
        self.assertIn("5/5 from Elena Rostova", result["answer"])
        mocked_llm.assert_not_called()

    def test_follow_up_retrieves_reviews_using_previous_product_question(self) -> None:
        captured_prompts: list[str] = []

        def fake_llm(prompt_value):
            captured_prompts.append(prompt_value.to_string())
            return "Please share the ingredient list so I can check it accurately."

        with patch.dict(os.environ, {"OPENROUTER_API_KEY": "sk-or-test-key"}, clear=False):
            with patch("chatbot.build_openrouter_llm", return_value=RunnableLambda(fake_llm)):
                result = ask_product_chatbot(
                    "Would it feel heavy in humid weather?",
                    history=[
                        {
                            "role": "user",
                            "content": "Is CeraVe Moisturizing Cream suitable for dry skin?",
                        },
                        {
                            "role": "assistant",
                            "content": "A Cos Blogs reviewer with dry skin liked its rich texture.",
                        },
                        {
                            "role": "user",
                            "content": "Would it feel heavy in humid weather?",
                        },
                        {
                            "role": "assistant",
                            "content": "The review calls it rich but does not mention humidity.",
                        },
                    ],
                    db_path=self.tmp.name,
                )

        self.assertEqual(result["sources"][0]["brand"], "CeraVe")
        self.assertIn("CeraVe Moisturizing Cream suitable for dry skin", captured_prompts[0])
        self.assertIn("Elena Rostova", captured_prompts[0])

    def test_search_reviews_for_chatbot_ranks_matching_products(self) -> None:
        matches = search_reviews_for_chatbot("CeraVe dry skin barrier", db_path=self.tmp.name)
        self.assertTrue(matches)
        self.assertEqual(matches[0]["brand"], "CeraVe")
        self.assertEqual(matches[0]["rating"], 5)

    def test_search_reviews_for_chatbot_omits_unrelated_reviews(self) -> None:
        matches = search_reviews_for_chatbot(
            "Is XYZ-NotAReal-Product available?", db_path=self.tmp.name
        )
        self.assertEqual(matches, [])


if __name__ == "__main__":
    unittest.main()
