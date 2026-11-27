"""SQLite database layer and seed data for Cos Blogs."""

from __future__ import annotations

import os
import re
import sqlite3
from urllib.parse import urlparse
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Iterator

from werkzeug.security import check_password_hash, generate_password_hash

DEFAULT_DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cos_blogs.db")

CATEGORIES = [
    "Skincare",
    "Makeup",
    "Haircare",
    "Beard Care",
    "Fragrance",
    "Sun Care",
    "Body Care",
]

SKIN_TYPES = [
    "All",
    "Oily",
    "Dry",
    "Combination",
    "Sensitive",
    "Normal",
]

HAIR_TYPES = ["All", "Straight", "Wavy", "Curly", "Coily", "Fine", "Thick", "Color-treated"]

PRODUCT_CATEGORIES = [
    "Skincare",
    "Sunscreen",
    "Cleanser",
    "Moisturizer",
    "Serum",
    "Makeup",
    "Haircare",
    "Beard Care",
    "Fragrance",
    "Body Care",
]

SEED_BRANDS = [
    "Rhode",
    "Rare Beauty",
    "Fenty Beauty",
    "Huda Beauty",
    "The Ordinary",
    "CeraVe",
    "Cetaphil",
    "COSRX",
    "Laneige",
    "Drunk Elephant",
    "Neutrogena",
    "Minimalist",
    "Dot & Key",
    "The INKEY List",
    "Beauty of Joseon",
    "Charlotte Tilbury",
    "MAC",
    "Maybelline",
    "Dior",
    "NARS",
    "Kay Beauty",
    "Nykaa Cosmetics",
    "Olaplex",
    "Kérastase",
    "K18",
    "Kiehl's",
    "L'Oréal Men Expert",
    "Beardo",
    "Man Matters",
    "Ustraa",
    "Bombay Shaving Company",
    "Gillette",
    "Nivea Men",
    "Davidoff",
    "Armani",
]

SEED_RHODE_PRODUCTS = [
    ("Peptide Lip Treatment", "Makeup"),
    ("Glazing Milk", "Skincare"),
    ("Glazing Fluid", "Skincare"),
    ("Pocket Blush", "Makeup"),
    ("Barrier Restore Cream", "Moisturizer"),
    ("Peptide Glazing Mist", "Skincare"),
]

SEED_REVIEWS = [
    {
        "author_name": "Aanya Sharma",
        "product_name": "Hydro Boost Water Gel",
        "brand": "Neutrogena",
        "category": "Skincare",
        "rating": 5,
        "title": "Weightless hydration that never feels greasy under makeup",
        "content": (
            "I have been using this water gel every morning for four months in humid weather, "
            "and it absorbs in seconds without leaving a sticky film. My T-zone usually gets shiny "
            "by noon, yet this keeps my skin balanced and bouncy all day. It layers smoothly over "
            "vitamin C serum and under sunscreen with zero pilling."
        ),
        "pros": "Fast-absorbing gel texture, cooling feel, layers cleanly under SPF and foundation",
        "cons": "The fragranced version may bother very reactive skin; jar goes fast if used twice daily",
        "skin_type": "Combination",
        "would_repurchase": 1,
        "price_paid": "$19",
        "image_url": "",
        "helpful_count": 14,
    },
    {
        "author_name": "Maya Lin",
        "product_name": "Soft Pinch Liquid Blush (Hope)",
        "brand": "Rare Beauty",
        "category": "Makeup",
        "rating": 5,
        "title": "One tiny dot gives a natural flushed glow for 10 hours",
        "content": (
            "Believe the hype about pigment—less is truly more here. I tap a single pin-sized dot onto "
            "the back of my hand and blend it with a damp sponge. Shade Hope is a flattering warm mauve "
            "that brightens medium skin tones without emphasizing cheek texture. Even after a long day "
            "of classes, the color stays intact."
        ),
        "pros": "Insanely pigmented, blends seamlessly, lasts all day without fading",
        "cons": "Easy to over-apply if dotted directly onto cheeks",
        "skin_type": "Normal",
        "would_repurchase": 1,
        "price_paid": "$23",
        "image_url": "",
        "helpful_count": 19,
    },
    {
        "author_name": "Rhea Kapoor",
        "product_name": "UV Doux Silicone Sunscreen Gel SPF 50",
        "brand": "Brinton",
        "category": "Sun Care",
        "rating": 4,
        "title": "Matte velvety finish with zero white cast on deeper skin",
        "content": (
            "Finding an SPF 50 that doesn't sting my eyes or turn my face into an oil slick took years. "
            "This silicone-based gel blurs pores slightly like a primer and dries down truly matte. "
            "The only reason it gets 4 stars instead of 5 is that you need a gentle oil cleanser at night "
            "to remove the water-resistant silicone layer thoroughly."
        ),
        "pros": "No white cast, blurs pores, sweat resistant, great under compact powder",
        "cons": "Thick mousse-like spread requires double cleansing at night",
        "skin_type": "Oily",
        "would_repurchase": 1,
        "price_paid": "$11",
        "image_url": "",
        "helpful_count": 22,
    },
    {
        "author_name": "Elena Rostova",
        "product_name": "Moisturizing Cream (Tub)",
        "brand": "CeraVe",
        "category": "Skincare",
        "rating": 5,
        "title": "Saved my damaged winter skin barrier in one week",
        "content": (
            "After over-exfoliating with glycolic acid, everything burned my face until I switched to "
            "this ceramide cream. It is rich and comforting without feeling suffocating when applied on "
            "damp skin. My flaky patches around the nose disappeared within five nights, and the giant "
            "tub lasts nearly a whole year."
        ),
        "pros": "Fragrance-free, packed with ceramides, huge value per ounce, zero stinging",
        "cons": "Too heavy for daytime use if you have very oily skin",
        "skin_type": "Dry",
        "would_repurchase": 1,
        "price_paid": "$18",
        "image_url": "",
        "helpful_count": 17,
    },
    {
        "author_name": "Zoya Verma",
        "product_name": "Almost Lipstick in Black Honey",
        "brand": "Clinique",
        "category": "Makeup",
        "rating": 4,
        "title": "Effortless sheer berry tint—more balm than lipstick",
        "content": (
            "If you want opaque lipstick, skip this; if you want a low-maintenance 'my lips but moodier' "
            "tint you can apply without a mirror, it's lovely. One swipe gives a translucent wine sheen "
            "and two swipes build up nicely. Moisture lasts about two hours before needing a re-swipe."
        ),
        "pros": "Universally flattering sheer berry tone, comfortable, zero mirror needed",
        "cons": "Short wear time and slightly pricey for a sheer tinted balm",
        "skin_type": "All",
        "would_repurchase": 1,
        "price_paid": "$24",
        "image_url": "",
        "helpful_count": 9,
    },
    {
        "author_name": "Neha Patel",
        "product_name": "Bond Maintenance Shampoo No. 4",
        "brand": "Olaplex",
        "category": "Haircare",
        "rating": 3,
        "title": "Great slip and shine, but too heavy for fine low-porosity hair",
        "content": (
            "A pea-sized amount lathers like crazy and genuinely makes my bleached ends feel smoother "
            "right in the shower. However, using it every wash left my roots flat by day two. Now I "
            "rotate it once a week alongside a clarifying shampoo, which works much better for my hair."
        ),
        "pros": "Ultra-concentrated formula, reduces frizz and tangles on color-treated strands",
        "cons": "Expensive and can weigh down fine hair if used every wash",
        "skin_type": "All",
        "would_repurchase": 0,
        "price_paid": "$30",
        "image_url": "",
        "helpful_count": 11,
    },
    {
        "author_name": "Claire Bennett",
        "product_name": "Libre Eau de Parfum",
        "brand": "Yves Saint Laurent",
        "category": "Fragrance",
        "rating": 5,
        "title": "Warm lavender and vanilla that feels polished from day to night",
        "content": (
            "Usually lavender perfumes lean too sharp on me, but the orange blossom and Madagascar "
            "vanilla dry-down turns Libre into a warm, confident signature scent. Two sprays on my collar "
            "easily last 8 hours without turning cloying in an air-conditioned office."
        ),
        "pros": "Impressive longevity, sophisticated floral-amber dry-down, sturdy bottle",
        "cons": "Strong opening for the first 15 minutes; can feel intense in peak summer heat",
        "skin_type": "All",
        "would_repurchase": 1,
        "price_paid": "$95",
        "image_url": "",
        "helpful_count": 8,
    },
    {
        "author_name": "Sana Mir",
        "product_name": "Niacinamide 10% + Zinc 1%",
        "brand": "The Ordinary",
        "category": "Skincare",
        "rating": 3,
        "title": "Helps tame oiliness, though 10% felt slightly irritating at first",
        "content": (
            "In my honest view, 10% niacinamide is stronger than most people need. Applied directly "
            "every day, it caused small tingling bumps on my cheeks, plus it tends to foam or pill if "
            "rubbed too quickly. Mixing two drops into my moisturizer three nights a week solved the "
            "irritation and noticeably refined my forehead shine."
        ),
        "pros": "Very affordable, noticeably reduces excess sebum over 3–4 weeks",
        "cons": "Can pill under other layers and feel too strong for sensitive skin",
        "skin_type": "Sensitive",
        "would_repurchase": 0,
        "price_paid": "$6",
        "image_url": "",
        "helpful_count": 25,
    },
]

SEED_COMMENTS = [
    (
        1,
        "Priya N.",
        "Totally agree about layering under sunscreen—no pilling at all for me either!",
    ),
    (
        3,
        "Kabir M.",
        "Seconding the double-cleanse tip. Micellar water before gel cleanser takes it right off.",
    ),
    (
        8,
        "Tanya R.",
        "Mixing a drop into moisturizer is such a smart workaround for the 10% strength.",
    ),
]


def get_db_path(db_path: str | None = None) -> str:
    """Return the active SQLite database path."""
    return db_path or os.getenv("COS_BLOGS_DB") or DEFAULT_DB_PATH


@contextmanager
def get_connection(db_path: str | None = None) -> Iterator[sqlite3.Connection]:
    """Yield a SQLite connection with Row factory and foreign keys, closing on exit."""
    conn = sqlite3.connect(get_db_path(db_path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
    finally:
        conn.close()


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def init_db(db_path: str | None = None, seed: bool = True) -> None:
    """Initialize schema and seed initial cosmetic reviews if empty."""
    with get_connection(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL UNIQUE,
                display_name TEXT NOT NULL,
                skin_type TEXT NOT NULL DEFAULT 'All',
                password_hash TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS reviews (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
                author_name TEXT NOT NULL,
                product_name TEXT NOT NULL,
                brand TEXT NOT NULL,
                category TEXT NOT NULL,
                rating INTEGER NOT NULL CHECK(rating BETWEEN 1 AND 5),
                title TEXT NOT NULL,
                content TEXT NOT NULL,
                pros TEXT NOT NULL DEFAULT '',
                cons TEXT NOT NULL DEFAULT '',
                skin_type TEXT NOT NULL DEFAULT 'All',
                would_repurchase INTEGER NOT NULL DEFAULT 1,
                price_paid TEXT NOT NULL DEFAULT '',
                image_url TEXT NOT NULL DEFAULT '',
                helpful_count INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS comments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                review_id INTEGER NOT NULL REFERENCES reviews(id) ON DELETE CASCADE,
                user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
                author_name TEXT NOT NULL,
                body TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS helpful_votes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                review_id INTEGER NOT NULL REFERENCES reviews(id) ON DELETE CASCADE,
                voter_key TEXT NOT NULL,
                created_at TEXT NOT NULL,
                UNIQUE(review_id, voter_key)
            );

            CREATE TABLE IF NOT EXISTS brands (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE COLLATE NOCASE,
                slug TEXT NOT NULL UNIQUE COLLATE NOCASE,
                description TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS products (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                brand_id INTEGER NOT NULL REFERENCES brands(id) ON DELETE CASCADE,
                name TEXT NOT NULL COLLATE NOCASE,
                category TEXT NOT NULL DEFAULT '',
                audience TEXT NOT NULL DEFAULT 'unspecified',
                description TEXT NOT NULL DEFAULT '',
                key_ingredients TEXT NOT NULL DEFAULT '',
                skin_types TEXT NOT NULL DEFAULT '',
                hair_types TEXT NOT NULL DEFAULT '',
                how_to_use TEXT NOT NULL DEFAULT '',
                source_url TEXT NOT NULL DEFAULT '',
                image_path TEXT NOT NULL DEFAULT '',
                is_verified INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                UNIQUE(brand_id, name)
            );

            CREATE INDEX IF NOT EXISTS idx_products_brand ON products(brand_id, name);
            CREATE INDEX IF NOT EXISTS idx_products_category ON products(category);
            CREATE TABLE IF NOT EXISTS schema_migrations (
                name TEXT PRIMARY KEY,
                applied_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS catalogue_images (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                image_type TEXT NOT NULL CHECK(image_type IN (
                    'product', 'brand', 'editorial', 'review'
                )),
                brand_id INTEGER REFERENCES brands(id) ON DELETE SET NULL,
                product_id INTEGER REFERENCES products(id) ON DELETE SET NULL,
                local_path TEXT NOT NULL DEFAULT '',
                approved_url TEXT NOT NULL DEFAULT '',
                source_url TEXT NOT NULL DEFAULT '',
                license_note TEXT NOT NULL DEFAULT '',
                attribution TEXT NOT NULL DEFAULT '',
                alt_text TEXT NOT NULL DEFAULT '',
                approval_status TEXT NOT NULL DEFAULT 'pending'
                    CHECK(approval_status IN ('pending', 'approved', 'rejected')),
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_catalogue_images_type
                ON catalogue_images(image_type, approval_status);
            CREATE INDEX IF NOT EXISTS idx_catalogue_images_product
                ON catalogue_images(product_id);
            """
        )

        for table, columns in {
            "brands": [
                ("category", "TEXT NOT NULL DEFAULT ''"),
                ("official_url", "TEXT NOT NULL DEFAULT ''"),
                ("logo_path", "TEXT NOT NULL DEFAULT ''"),
            ],
            "products": [
                ("benefits", "TEXT NOT NULL DEFAULT ''"),
                ("limitations", "TEXT NOT NULL DEFAULT ''"),
                ("amazon_url", "TEXT NOT NULL DEFAULT ''"),
                ("flipkart_url", "TEXT NOT NULL DEFAULT ''"),
                ("gallery_paths", "TEXT NOT NULL DEFAULT '[]'"),
                ("audience", "TEXT NOT NULL DEFAULT 'unspecified'"),
            ],
        }.items():
            existing = {
                row["name"]
                for row in conn.execute(f"PRAGMA table_info({table})")
            }
            for name, definition in columns:
                if name not in existing:
                    conn.execute(
                        f"ALTER TABLE {table} ADD COLUMN {name} {definition}"
                    )
        image_columns = {
            row["name"] for row in conn.execute("PRAGMA table_info(catalogue_images)")
        }
        for name, definition in (
            ("permission_confirmed", "INTEGER NOT NULL DEFAULT 0"),
            ("content_sha256", "TEXT NOT NULL DEFAULT ''"),
        ):
            if name not in image_columns:
                conn.execute(
                    f"ALTER TABLE catalogue_images ADD COLUMN {name} {definition}"
                )
        if not conn.execute(
            "SELECT 1 FROM schema_migrations WHERE name = ?",
            ("catalogue_audience_classification",),
        ).fetchone():
            conn.execute(
                "UPDATE products SET audience = 'unspecified' WHERE audience = 'unisex'"
            )
            conn.execute(
                "INSERT INTO schema_migrations (name, applied_at) VALUES (?, ?)",
                ("catalogue_audience_classification", _utc_now()),
            )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_catalogue_images_hash "
            "ON catalogue_images(content_sha256)"
        )

        if seed:
            now = _utc_now()
            for brand_name in SEED_BRANDS:
                slug = re.sub(r"[^a-z0-9]+", "-", brand_name.lower()).strip("-")
                conn.execute(
                    """
                    INSERT OR IGNORE INTO brands (name, slug, created_at, updated_at)
                    VALUES (?, ?, ?, ?)
                    """,
                    (brand_name, slug, now, now),
                )

            catalog_seed_products = [
                (
                    item["brand"],
                    item["product_name"],
                    "Sunscreen" if item["category"] == "Sun Care" else item["category"],
                )
                for item in SEED_REVIEWS
            ]
            catalog_seed_products.extend(
                ("Rhode", product_name, category)
                for product_name, category in SEED_RHODE_PRODUCTS
            )
            catalog_seed_products.extend(
                (
                    row["brand"],
                    row["product_name"],
                    "Sunscreen" if row["category"] == "Sun Care" else row["category"],
                )
                for row in conn.execute(
                    "SELECT DISTINCT brand, product_name, category FROM reviews"
                )
            )

            for brand_name, product_name, category in catalog_seed_products:
                slug = re.sub(r"[^a-z0-9]+", "-", brand_name.lower()).strip("-")
                conn.execute(
                    """
                    INSERT OR IGNORE INTO brands (name, slug, created_at, updated_at)
                    VALUES (?, ?, ?, ?)
                    """,
                    (brand_name, slug, now, now),
                )
                conn.execute(
                    """
                    INSERT OR IGNORE INTO products (brand_id, name, category, created_at, updated_at)
                    SELECT id, ?, ?, ?, ? FROM brands WHERE name = ? COLLATE NOCASE
                    """,
                    (product_name, category, now, now, brand_name),
                )

            count = conn.execute("SELECT COUNT(*) FROM reviews").fetchone()[0]
            if count == 0:
                for idx, item in enumerate(SEED_REVIEWS):
                    conn.execute(
                        """
                        INSERT INTO reviews (
                            user_id, author_name, product_name, brand, category, rating,
                            title, content, pros, cons, skin_type, would_repurchase,
                            price_paid, image_url, helpful_count, created_at, updated_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            None,
                            item["author_name"],
                            item["product_name"],
                            item["brand"],
                            item["category"],
                            item["rating"],
                            item["title"],
                            item["content"],
                            item["pros"],
                            item["cons"],
                            item["skin_type"],
                            item["would_repurchase"],
                            item["price_paid"],
                            item["image_url"],
                            item["helpful_count"],
                            now,
                            now,
                        ),
                    )
                for review_id, author_name, body in SEED_COMMENTS:
                    conn.execute(
                        """
                        INSERT INTO comments (review_id, user_id, author_name, body, created_at)
                        VALUES (?, NULL, ?, ?, ?)
                        """,
                        (review_id, author_name, body, now),
                    )
        conn.commit()


def list_brands(
    db_path: str | None = None, audience: str = ""
) -> list[dict[str, Any]]:
    """Return brands with total or audience-specific catalogue product counts."""
    clean_audience = audience.strip().lower()
    if clean_audience and clean_audience not in {"men", "women"}:
        raise ValueError("Audience must be men or women.")
    product_count = (
        "COUNT(p.id)"
        if not clean_audience
        else "SUM(CASE WHEN p.audience IN (?, 'unisex') THEN 1 ELSE 0 END)"
    )
    params = [] if not clean_audience else [clean_audience]
    with get_connection(db_path) as conn:
        rows = conn.execute(
            f"""
            SELECT b.id, b.name, b.slug, b.description, b.category,
                   b.official_url, b.logo_path, {product_count} AS product_count
            FROM brands b
            LEFT JOIN products p ON p.brand_id = b.id
            GROUP BY b.id
            ORDER BY b.name COLLATE NOCASE
            """,
            params,
        ).fetchall()
    return [dict(row) for row in rows]


def get_brand_by_slug(
    slug: str, db_path: str | None = None, audience: str = ""
) -> dict[str, Any] | None:
    """Return one brand and its total or audience-specific product count."""
    clean_audience = audience.strip().lower()
    if clean_audience and clean_audience not in {"men", "women"}:
        raise ValueError("Audience must be men or women.")
    product_count = (
        "COUNT(p.id)"
        if not clean_audience
        else "SUM(CASE WHEN p.audience IN (?, 'unisex') THEN 1 ELSE 0 END)"
    )
    params = [slug.strip()] if not clean_audience else [clean_audience, slug.strip()]
    with get_connection(db_path) as conn:
        row = conn.execute(
            f"""
            SELECT b.id, b.name, b.slug, b.description, b.category,
                   b.official_url, b.logo_path, {product_count} AS product_count
            FROM brands b
            LEFT JOIN products p ON p.brand_id = b.id
            WHERE b.slug = ? COLLATE NOCASE
            GROUP BY b.id
            """,
            params,
        ).fetchone()
    return dict(row) if row else None


def list_catalog_products(
    search: str = "",
    brand_slug: str = "",
    category: str = "",
    skin_type: str = "",
    hair_type: str = "",
    ingredients: str = "",
    limit: int = 48,
    offset: int = 0,
    db_path: str | None = None,
    audience: str = "",
    categories: list[str] | None = None,
    sort_by: str = "",
) -> tuple[list[dict[str, Any]], int]:
    """Search the product catalogue with optional brand and suitability filters."""
    where: list[str] = []
    params: list[Any] = []

    if brand_slug.strip():
        where.append("b.slug = ? COLLATE NOCASE")
        params.append(brand_slug.strip())
    if category.strip():
        where.append("p.category = ? COLLATE NOCASE")
        params.append(category.strip())
    if categories:
        clean_categories = [item.strip() for item in categories if item.strip()]
        if clean_categories:
            where.append(
                f"p.category IN ({', '.join('?' for _ in clean_categories)})"
            )
            params.extend(clean_categories)
    if audience.strip():
        clean_audience = audience.strip().lower()
        if clean_audience not in {"men", "women"}:
            raise ValueError("Audience must be men or women.")
        where.append("(p.audience = ? OR p.audience = 'unisex')")
        params.append(clean_audience)
    if skin_type.strip() and skin_type.lower() != "all":
        where.append(
            "(instr(',' || lower(p.skin_types) || ',', ',' || lower(?) || ',') > 0 "
            "OR instr(',' || lower(p.skin_types) || ',', ',all,') > 0)"
        )
        params.append(skin_type.strip())
    if hair_type.strip() and hair_type.lower() != "all":
        where.append(
            "(instr(',' || lower(p.hair_types) || ',', ',' || lower(?) || ',') > 0 "
            "OR instr(',' || lower(p.hair_types) || ',', ',all,') > 0)"
        )
        params.append(hair_type.strip())
    if ingredients.strip():
        where.append("p.key_ingredients LIKE ?")
        params.append(f"%{ingredients.strip()}%")
    if search.strip():
        pattern = f"%{search.strip()}%"
        where.append(
            "(p.name LIKE ? OR b.name LIKE ? OR p.category LIKE ? "
            "OR p.key_ingredients LIKE ? OR p.description LIKE ?)"
        )
        params.extend([pattern] * 5)

    where_sql = f"WHERE {' AND '.join(where)}" if where else ""
    order_by = {
        "name_asc": "p.name COLLATE NOCASE, b.name COLLATE NOCASE",
        "name_desc": "p.name COLLATE NOCASE DESC, b.name COLLATE NOCASE",
        "rating_desc": "average_rating DESC, review_count DESC, p.name COLLATE NOCASE",
        "newest": "p.created_at DESC, p.name COLLATE NOCASE",
    }.get(sort_by, "b.name COLLATE NOCASE, p.name COLLATE NOCASE")
    safe_limit = max(1, min(int(limit), 100))
    safe_offset = max(0, int(offset))
    with get_connection(db_path) as conn:
        total = conn.execute(
            f"""
            SELECT COUNT(*)
            FROM products p
            JOIN brands b ON b.id = p.brand_id
            {where_sql}
            """,
            params,
        ).fetchone()[0]
        rows = conn.execute(
            f"""
            SELECT p.*, b.name AS brand, b.slug AS brand_slug,
                (SELECT AVG(r.rating) FROM reviews r
                 WHERE r.product_name = p.name COLLATE NOCASE
                   AND r.brand = b.name COLLATE NOCASE) AS average_rating,
                (SELECT COUNT(*) FROM reviews r
                 WHERE r.product_name = p.name COLLATE NOCASE
                   AND r.brand = b.name COLLATE NOCASE) AS review_count
            FROM products p
            JOIN brands b ON b.id = p.brand_id
            {where_sql}
            ORDER BY {order_by}
            LIMIT ? OFFSET ?
            """,
            [*params, safe_limit, safe_offset],
        ).fetchall()
    return [_row_to_catalog_product(row) for row in rows], int(total)


def search_catalog_products_for_chatbot(
    query: str, limit: int = 5, db_path: str | None = None
) -> list[dict[str, Any]]:
    """Find catalogue entries relevant to a chatbot query, ranking name matches first."""
    ignored_words = {
        "about", "does", "for", "from", "have", "help", "how", "into", "is",
        "its", "make", "much", "need", "product", "should", "that", "the",
        "their", "this", "what", "when", "with", "would",
    }
    tokens = list(dict.fromkeys(
        token.lower()
        for token in re.findall(r"[a-zA-Z0-9]+", query)
        if len(token) >= 3 and token.lower() not in ignored_words
    ))[:20]
    if not tokens:
        return []

    match_columns = (
        "p.name", "b.name", "p.category", "p.key_ingredients", "p.description"
    )
    match_conditions = [
        "(" + " OR ".join(f"lower({column}) LIKE ?" for column in match_columns) + ")"
        for _ in tokens
    ]
    name_score_parts = [
        f"CASE WHEN lower({column}) LIKE ? THEN 1 ELSE 0 END"
        for column in ("p.name", "b.name")
        for _ in tokens
    ]
    name_score = " + ".join(name_score_parts)
    pattern_params = [f"%{token}%" for token in tokens]
    score_params = [
        pattern
        for _column in ("p.name", "b.name")
        for pattern in pattern_params
    ]
    where_params = [
        pattern
        for token in tokens
        for pattern in [f"%{token}%"] * len(match_columns)
    ]
    safe_limit = max(1, min(int(limit), 10))
    with get_connection(db_path) as conn:
        rows = conn.execute(
            f"""
            SELECT p.*, b.name AS brand, b.slug AS brand_slug,
                ({name_score}) AS name_match_score
            FROM products p
            JOIN brands b ON b.id = p.brand_id
            WHERE {" OR ".join(match_conditions)}
            ORDER BY name_match_score DESC, p.is_verified DESC,
                b.name COLLATE NOCASE, p.name COLLATE NOCASE
            LIMIT ?
            """,
            [*score_params, *where_params, safe_limit],
        ).fetchall()
    return [_row_to_catalog_product(row) for row in rows]


def get_catalog_product(
    product_id: int, db_path: str | None = None
) -> dict[str, Any] | None:
    """Return a catalogue product and its brand."""
    with get_connection(db_path) as conn:
        row = conn.execute(
            """
            SELECT p.*, b.name AS brand, b.slug AS brand_slug
            FROM products p
            JOIN brands b ON b.id = p.brand_id
            WHERE p.id = ?
            """,
            (product_id,),
        ).fetchone()
    return _row_to_catalog_product(row) if row else None


def get_catalog_product_by_name(
    brand_name: str,
    product_name: str,
    db_path: str | None = None,
) -> dict[str, Any] | None:
    """Find a product by an exact case-insensitive brand and product name."""
    with get_connection(db_path) as conn:
        row = conn.execute(
            """
            SELECT p.*, b.name AS brand, b.slug AS brand_slug
            FROM products p
            JOIN brands b ON b.id = p.brand_id
            WHERE b.name = ? COLLATE NOCASE
              AND p.name = ? COLLATE NOCASE
            """,
            (brand_name.strip(), product_name.strip()),
        ).fetchone()
    return _row_to_catalog_product(row) if row else None


def has_catalogue_image_hash(
    content_sha256: str, db_path: str | None = None
) -> bool:
    """Return whether an image with this SHA-256 digest is already in the library."""
    if not content_sha256:
        return False
    with get_connection(db_path) as conn:
        return bool(
            conn.execute(
                "SELECT 1 FROM catalogue_images WHERE content_sha256 = ? LIMIT 1",
                (content_sha256,),
            ).fetchone()
        )


def _row_to_catalog_product(row: sqlite3.Row) -> dict[str, Any]:
    product = dict(row)
    product["is_verified"] = bool(product["is_verified"])
    return product


def create_catalog_brand(
    name: str,
    description: str = "",
    category: str = "",
    official_url: str = "",
    db_path: str | None = None,
) -> dict[str, Any]:
    """Create a catalogue brand with a stable URL slug."""
    clean_name = name.strip()
    if not clean_name or len(clean_name) > 120:
        raise ValueError("Brand name must contain 1 to 120 characters.")
    slug = re.sub(r"[^a-z0-9]+", "-", clean_name.lower()).strip("-")
    if not slug:
        raise ValueError("Brand name must contain letters or numbers.")
    if official_url and not re.match(r"^https://", official_url, re.IGNORECASE):
        raise ValueError("Brand official URL must use HTTPS.")
    now = _utc_now()
    try:
        with get_connection(db_path) as conn:
            cursor = conn.execute(
                """
                INSERT INTO brands (
                    name, slug, description, category, official_url,
                    created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    clean_name,
                    slug,
                    description.strip(),
                    category.strip(),
                    official_url.strip(),
                    now,
                    now,
                ),
            )
            conn.commit()
            brand_id = cursor.lastrowid
    except sqlite3.IntegrityError as exc:
        raise ValueError("A brand with that name or URL slug already exists.") from exc
    return get_brand_by_slug(slug, db_path=db_path) or {"id": brand_id, "name": clean_name, "slug": slug}


def update_catalog_brand(
    slug: str,
    description: str,
    category: str = "",
    official_url: str = "",
    logo_path: str = "",
    db_path: str | None = None,
) -> dict[str, Any] | None:
    """Update an existing brand profile."""
    if official_url and not re.match(r"^https://", official_url, re.IGNORECASE):
        raise ValueError("Brand official URL must use HTTPS.")
    with get_connection(db_path) as conn:
        existing = conn.execute(
            "SELECT logo_path FROM brands WHERE slug = ? COLLATE NOCASE",
            (slug.strip(),),
        ).fetchone()
        if not existing:
            return None
        logo_value = logo_path or existing["logo_path"]
        cursor = conn.execute(
            """
            UPDATE brands
            SET description = ?, category = ?, official_url = ?, logo_path = ?,
                updated_at = ?
            WHERE slug = ? COLLATE NOCASE
            """,
            (
                description.strip(),
                category.strip(),
                official_url.strip(),
                logo_value,
                _utc_now(),
                slug.strip(),
            ),
        )
        conn.commit()
    return get_brand_by_slug(slug, db_path=db_path) if cursor.rowcount else None


def save_catalog_product(
    data: dict[str, Any],
    image_path: str = "",
    product_id: int | None = None,
    db_path: str | None = None,
) -> dict[str, Any]:
    """Create or edit a catalogue product, storing only server-managed image paths."""
    brand_slug = str(data.get("brand_slug", "")).strip()
    name = str(data.get("name", "")).strip()
    category = str(data.get("category", "")).strip()
    audience = str(data.get("audience", "unspecified")).strip().lower() or "unspecified"
    if not brand_slug or not name or len(name) > 200:
        raise ValueError("Choose a brand and enter a product name up to 200 characters.")
    if category and category not in PRODUCT_CATEGORIES:
        raise ValueError(f"Category must be one of: {', '.join(PRODUCT_CATEGORIES)}.")
    if audience not in {"women", "men", "unisex", "unspecified"}:
        raise ValueError("Audience must be women, men, unisex, or unspecified.")
    source_url = str(data.get("source_url", "")).strip()
    if source_url and not re.match(r"^https://", source_url, re.IGNORECASE):
        raise ValueError("Product source URL must use HTTPS.")
    verified = str(data.get("is_verified", "")).lower() in {"1", "true", "on", "yes"}
    if verified and not source_url:
        raise ValueError("A source URL is required before marking product details verified.")
    amazon_url = str(data.get("amazon_url", "")).strip()
    flipkart_url = str(data.get("flipkart_url", "")).strip()
    for label, url in (("Amazon", amazon_url), ("Flipkart", flipkart_url)):
        if url and not re.match(r"^https://", url, re.IGNORECASE):
            raise ValueError(f"{label} product URL must use HTTPS.")

    fields = {
        "category": category,
        "audience": audience,
        "description": str(data.get("description", "")).strip(),
        "key_ingredients": str(data.get("key_ingredients", "")).strip(),
        "benefits": str(data.get("benefits", "")).strip(),
        "limitations": str(data.get("limitations", "")).strip(),
        "skin_types": ",".join(
            item.strip() for item in str(data.get("skin_types", "")).split(",") if item.strip()
        ),
        "hair_types": ",".join(
            item.strip() for item in str(data.get("hair_types", "")).split(",") if item.strip()
        ),
        "how_to_use": str(data.get("how_to_use", "")).strip(),
        "source_url": source_url,
        "amazon_url": amazon_url,
        "flipkart_url": flipkart_url,
        "is_verified": int(verified),
    }

    now = _utc_now()
    with get_connection(db_path) as conn:
        brand = conn.execute(
            "SELECT id FROM brands WHERE slug = ? COLLATE NOCASE", (brand_slug,)
        ).fetchone()
        if not brand:
            raise ValueError("Select an existing brand.")

        if product_id is not None:
            existing = conn.execute(
                "SELECT image_path FROM products WHERE id = ?", (product_id,)
            ).fetchone()
            if not existing:
                raise LookupError("Product not found.")
            image_value = image_path or existing["image_path"]
            try:
                conn.execute(
                    """
                    UPDATE products
                    SET brand_id = ?, name = ?, category = ?, description = ?,
                        audience = ?,
                        key_ingredients = ?, benefits = ?, limitations = ?,
                        skin_types = ?, hair_types = ?, how_to_use = ?,
                        source_url = ?, amazon_url = ?, flipkart_url = ?,
                        image_path = ?, is_verified = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (
                        brand["id"], name, fields["category"], fields["description"],
                        fields["audience"],
                        fields["key_ingredients"], fields["benefits"], fields["limitations"],
                        fields["skin_types"], fields["hair_types"], fields["how_to_use"],
                        fields["source_url"], fields["amazon_url"], fields["flipkart_url"],
                        image_value, fields["is_verified"], now, product_id,
                    ),
                )
            except sqlite3.IntegrityError as exc:
                raise ValueError("That product already exists for this brand.") from exc
            conn.commit()
            saved_id = product_id
        else:
            try:
                cursor = conn.execute(
                    """
                    INSERT INTO products (
                        brand_id, name, category, description, audience,
                        key_ingredients, benefits, limitations, skin_types, hair_types, how_to_use,
                        source_url, amazon_url, flipkart_url, image_path,
                        is_verified, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        brand["id"], name, fields["category"], fields["description"],
                        fields["audience"],
                        fields["key_ingredients"], fields["benefits"], fields["limitations"],
                        fields["skin_types"], fields["hair_types"], fields["how_to_use"],
                        fields["source_url"], fields["amazon_url"], fields["flipkart_url"],
                        image_path, fields["is_verified"], now, now,
                    ),
                )
            except sqlite3.IntegrityError as exc:
                raise ValueError("That product already exists for this brand.") from exc
            conn.commit()
            saved_id = cursor.lastrowid

    return get_catalog_product(saved_id, db_path=db_path)  # type: ignore[return-value]


def set_catalog_products_audience(
    product_ids: list[int],
    audience: str,
    db_path: str | None = None,
) -> int:
    """Set audience classification without changing other product fields."""
    if not isinstance(audience, str) or audience not in {
        "men", "women", "unisex", "unspecified"
    }:
        raise ValueError("Audience must be men, women, unisex, or unspecified.")
    if not isinstance(product_ids, list) or not product_ids:
        raise ValueError("Select at least one product.")
    if any(type(product_id) is not int or product_id <= 0 for product_id in product_ids):
        raise ValueError("Product IDs must be positive integers.")

    unique_ids = list(dict.fromkeys(product_ids))
    if len(unique_ids) > 5000:
        raise ValueError("Select no more than 5,000 products at a time.")
    chunks = [unique_ids[index:index + 500] for index in range(0, len(unique_ids), 500)]

    with get_connection(db_path) as conn:
        existing_ids: set[int] = set()
        for chunk in chunks:
            placeholders = ", ".join("?" for _ in chunk)
            rows = conn.execute(
                f"SELECT id FROM products WHERE id IN ({placeholders})",
                chunk,
            ).fetchall()
            existing_ids.update(row["id"] for row in rows)
        if existing_ids != set(unique_ids):
            raise LookupError("One or more selected products no longer exist.")

        updated_at = _utc_now()
        for chunk in chunks:
            placeholders = ", ".join("?" for _ in chunk)
            conn.execute(
                f"UPDATE products SET audience = ?, updated_at = ? "
                f"WHERE id IN ({placeholders})",
                [audience, updated_at, *chunk],
            )
        conn.commit()
    return len(unique_ids)


def remove_catalog_product_image(
    product_id: int, db_path: str | None = None
) -> dict[str, Any] | None:
    """Remove a product packshot path while preserving the catalogue record."""
    with get_connection(db_path) as conn:
        existing = conn.execute(
            "SELECT image_path FROM products WHERE id = ?", (product_id,)
        ).fetchone()
        if not existing:
            return None
        conn.execute(
            "UPDATE products SET image_path = '', updated_at = ? WHERE id = ?",
            (_utc_now(), product_id),
        )
        conn.commit()
    return get_catalog_product(product_id, db_path=db_path)


def create_catalogue_image(
    data: dict[str, Any],
    local_path: str = "",
    content_sha256: str = "",
    db_path: str | None = None,
) -> dict[str, Any]:
    """Create an image record without publishing it until approved."""
    image_type = str(data.get("image_type", "")).strip().lower()
    if image_type not in {"product", "brand", "editorial", "review"}:
        raise ValueError("Image type must be product, brand, editorial, or review.")
    approved_url = str(data.get("approved_url", "")).strip()
    source_url = str(data.get("source_url", "")).strip()
    for label, url in (("Approved image", approved_url), ("Source", source_url)):
        if url and not re.match(r"^https://", url, re.IGNORECASE):
            raise ValueError(f"{label} URL must use HTTPS.")
    if approved_url:
        allowed_hosts = {
            host.strip().lower()
            for host in os.getenv("COSBLOGS_ALLOWED_IMAGE_HOSTS", "").split(",")
            if host.strip()
        }
        parsed_url = urlparse(approved_url)
        if (
            not parsed_url.hostname
            or parsed_url.username
            or parsed_url.password
            or parsed_url.hostname.lower() not in allowed_hosts
        ):
            raise ValueError(
                "Remote images are disabled unless their exact HTTPS host is listed "
                "in COSBLOGS_ALLOWED_IMAGE_HOSTS."
            )
    if not local_path and not approved_url:
        raise ValueError("Provide an uploaded file or an approved HTTPS image URL.")
    permission_confirmed = str(data.get("permission_confirmed", "")).lower() in {
        "1",
        "true",
        "on",
        "yes",
    }
    if not permission_confirmed:
        raise ValueError("Confirm that you have permission to publish this image.")
    license_note = str(data.get("license_note", "")).strip()
    if not license_note:
        raise ValueError("Licence or permission details are required.")
    alt_text = str(data.get("alt_text", "")).strip()
    if not alt_text:
        raise ValueError("Alt text is required.")
    try:
        brand_id = int(str(data.get("brand_id", "") or 0)) or None
        product_id = int(str(data.get("product_id", "") or 0)) or None
    except (TypeError, ValueError) as exc:
        raise ValueError("Brand and product identifiers must be whole numbers.") from exc
    now = _utc_now()
    with get_connection(db_path) as conn:
        if brand_id:
            if not conn.execute("SELECT 1 FROM brands WHERE id = ?", (brand_id,)).fetchone():
                raise LookupError("Brand not found.")
        if product_id:
            if not conn.execute("SELECT 1 FROM products WHERE id = ?", (product_id,)).fetchone():
                raise LookupError("Product not found.")
        cursor = conn.execute(
            """
            INSERT INTO catalogue_images (
                image_type, brand_id, product_id, local_path, approved_url,
                source_url, license_note, attribution, alt_text,
                permission_confirmed, content_sha256,
                approval_status, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?, ?)
            """,
            (
                image_type,
                brand_id,
                product_id,
                local_path,
                approved_url,
                source_url,
                license_note,
                str(data.get("attribution", "")).strip(),
                alt_text,
                int(permission_confirmed),
                content_sha256,
                now,
                now,
            ),
        )
        conn.commit()
        image_id = cursor.lastrowid
        row = conn.execute(
            "SELECT * FROM catalogue_images WHERE id = ?", (image_id,)
        ).fetchone()
    return dict(row)


def list_catalogue_images(
    image_type: str = "",
    product_id: int | None = None,
    approved_only: bool = False,
    db_path: str | None = None,
) -> list[dict[str, Any]]:
    """List image records for public galleries or admin review."""
    where: list[str] = []
    params: list[Any] = []
    if image_type:
        where.append("image_type = ?")
        params.append(image_type)
    if product_id is not None:
        where.append("product_id = ?")
        params.append(product_id)
    if approved_only:
        where.append("approval_status = 'approved'")
    where_sql = f"WHERE {' AND '.join(where)}" if where else ""
    with get_connection(db_path) as conn:
        rows = conn.execute(
            f"""
            SELECT ci.*, b.name AS brand_name, p.name AS product_name
            FROM catalogue_images ci
            LEFT JOIN brands b ON b.id = ci.brand_id
            LEFT JOIN products p ON p.id = ci.product_id
            {where_sql}
            ORDER BY ci.created_at DESC, ci.id DESC
            """,
            params,
        ).fetchall()
    return [dict(row) for row in rows]


def set_catalogue_image_status(
    image_id: int,
    status: str,
    db_path: str | None = None,
) -> dict[str, Any] | None:
    """Approve or reject an image submission."""
    if status not in {"pending", "approved", "rejected"}:
        raise ValueError("Invalid image approval status.")
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT image_type, product_id, local_path FROM catalogue_images WHERE id = ?",
            (image_id,),
        ).fetchone()
        if not row:
            return None
        cursor = conn.execute(
            """
            UPDATE catalogue_images
            SET approval_status = ?, updated_at = ?
            WHERE id = ?
            """,
            (status, _utc_now(), image_id),
        )
        if row["image_type"] == "product" and row["product_id"]:
            if status == "approved":
                conn.execute(
                    "UPDATE products SET image_path = ?, updated_at = ? WHERE id = ?",
                    (row["local_path"], _utc_now(), row["product_id"]),
                )
            elif status == "rejected":
                conn.execute(
                    """
                    UPDATE products SET image_path = '', updated_at = ?
                    WHERE id = ? AND image_path = ?
                    """,
                    (_utc_now(), row["product_id"], row["local_path"]),
                )
        conn.commit()
        if not cursor.rowcount:
            return None
        row = conn.execute(
            "SELECT * FROM catalogue_images WHERE id = ?", (image_id,)
        ).fetchone()
    return dict(row)


def delete_catalogue_image(
    image_id: int, db_path: str | None = None
) -> dict[str, Any] | None:
    """Delete an image record and return its path for safe file cleanup."""
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM catalogue_images WHERE id = ?", (image_id,)
        ).fetchone()
        if not row:
            return None
        if row["image_type"] == "product" and row["product_id"] and row["local_path"]:
            conn.execute(
                """
                UPDATE products SET image_path = '', updated_at = ?
                WHERE id = ? AND image_path = ?
                """,
                (_utc_now(), row["product_id"], row["local_path"]),
            )
        conn.execute("DELETE FROM catalogue_images WHERE id = ?", (image_id,))
        conn.commit()
    return dict(row)


def list_reviews_for_product(
    brand: str, product_name: str, db_path: str | None = None
) -> list[dict[str, Any]]:
    """Return reviews for an exact brand/product pair."""
    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT id FROM reviews
            WHERE brand = ? COLLATE NOCASE AND product_name = ? COLLATE NOCASE
            ORDER BY created_at DESC, id DESC
            """,
            (brand, product_name),
        ).fetchall()
    return [
        review
        for row in rows
        if (review := get_review(int(row["id"]), db_path=db_path)) is not None
    ]


def _row_to_review(row: sqlite3.Row) -> dict[str, Any]:
    data = dict(row)
    data["would_repurchase"] = bool(data.get("would_repurchase", 1))
    return data


def create_user(
    username: str,
    password: str,
    display_name: str = "",
    skin_type: str = "All",
    db_path: str | None = None,
) -> dict[str, Any]:
    """Create a new reviewer account."""
    clean_username = username.strip().lower()
    clean_display = display_name.strip() or username.strip()
    clean_skin = skin_type if skin_type in SKIN_TYPES else "All"
    if not clean_username or len(clean_username) < 2:
        raise ValueError("Username must be at least 2 characters.")
    if len(password) < 4:
        raise ValueError("Password must be at least 4 characters.")

    now = _utc_now()
    pw_hash = generate_password_hash(password)
    with get_connection(db_path) as conn:
        existing = conn.execute(
            "SELECT id FROM users WHERE username = ?", (clean_username,)
        ).fetchone()
        if existing:
            raise ValueError("That username is already taken.")
        cur = conn.execute(
            """
            INSERT INTO users (username, display_name, skin_type, password_hash, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (clean_username, clean_display, clean_skin, pw_hash, now),
        )
        conn.commit()
        user_row = conn.execute(
            "SELECT id, username, display_name, skin_type, created_at FROM users WHERE id = ?",
            (cur.lastrowid,),
        ).fetchone()
    return dict(user_row)


def authenticate_user(
    username: str, password: str, db_path: str | None = None
) -> dict[str, Any] | None:
    """Verify username and password, returning safe user dict if valid."""
    clean_username = username.strip().lower()
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM users WHERE username = ?", (clean_username,)
        ).fetchone()
    if not row or not check_password_hash(row["password_hash"], password):
        return None
    return {
        "id": row["id"],
        "username": row["username"],
        "display_name": row["display_name"],
        "skin_type": row["skin_type"],
        "created_at": row["created_at"],
    }


def get_user_by_id(user_id: int, db_path: str | None = None) -> dict[str, Any] | None:
    """Fetch a safe user record by ID."""
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT id, username, display_name, skin_type, created_at FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
    return dict(row) if row else None


def list_reviews(
    search: str = "",
    category: str = "",
    skin_type: str = "",
    sort: str = "newest",
    db_path: str | None = None,
) -> list[dict[str, Any]]:
    """Return filtered and sorted reviews with comment counts."""
    where_clauses: list[str] = []
    params: list[Any] = []

    if search.strip():
        like = f"%{search.strip()}%"
        where_clauses.append(
            "(r.product_name LIKE ? OR r.brand LIKE ? OR r.title LIKE ? "
            "OR r.content LIKE ? OR r.author_name LIKE ? OR r.pros LIKE ? OR r.cons LIKE ?)"
        )
        params.extend([like] * 7)

    if category.strip() and category != "All":
        where_clauses.append("r.category = ?")
        params.append(category.strip())

    if skin_type.strip() and skin_type != "All":
        where_clauses.append("(r.skin_type = ? OR r.skin_type = 'All')")
        params.append(skin_type.strip())

    order_map = {
        "newest": "r.created_at DESC, r.id DESC",
        "highest": "r.rating DESC, r.helpful_count DESC, r.id DESC",
        "helpful": "r.helpful_count DESC, r.rating DESC, r.id DESC",
    }
    order_by = order_map.get(sort, order_map["newest"])

    where_sql = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ""
    sql = f"""
        SELECT r.*, COALESCE(c.comment_count, 0) AS comment_count
             , p.image_path AS catalog_image_path
        FROM reviews r
        LEFT JOIN brands b ON b.name = r.brand COLLATE NOCASE
        LEFT JOIN products p ON p.brand_id = b.id AND p.name = r.product_name COLLATE NOCASE
        LEFT JOIN (
            SELECT review_id, COUNT(*) AS comment_count
            FROM comments
            GROUP BY review_id
        ) c ON c.review_id = r.id
        {where_sql}
        ORDER BY {order_by}
    """
    with get_connection(db_path) as conn:
        rows = conn.execute(sql, params).fetchall()
    return [_row_to_review(row) for row in rows]


def get_review(review_id: int, db_path: str | None = None) -> dict[str, Any] | None:
    """Return a single review with its comments list."""
    with get_connection(db_path) as conn:
        row = conn.execute(
            """
            SELECT r.*, (
                SELECT COUNT(*) FROM comments c WHERE c.review_id = r.id
            ) AS comment_count,
            (
                SELECT p.image_path
                FROM products p
                JOIN brands b ON b.id = p.brand_id
                WHERE b.name = r.brand COLLATE NOCASE
                  AND p.name = r.product_name COLLATE NOCASE
                LIMIT 1
            ) AS catalog_image_path
            FROM reviews r
            WHERE r.id = ?
            """,
            (review_id,),
        ).fetchone()
        if not row:
            return None
        comments = conn.execute(
            "SELECT * FROM comments WHERE review_id = ? ORDER BY created_at ASC, id ASC",
            (review_id,),
        ).fetchall()
    review = _row_to_review(row)
    review["comments"] = [dict(c) for c in comments]
    return review


def _validate_review_payload(data: dict[str, Any]) -> dict[str, Any]:
    product_name = str(data.get("product_name", "")).strip()
    brand = str(data.get("brand", "")).strip()
    category = str(data.get("category", "Skincare")).strip()
    title = str(data.get("title", "")).strip()
    content = str(data.get("content", "")).strip()
    pros = str(data.get("pros", "")).strip()
    cons = str(data.get("cons", "")).strip()
    skin_type = str(data.get("skin_type", "All")).strip()
    price_paid = str(data.get("price_paid", "")).strip()
    image_url = str(data.get("image_url", "")).strip()

    try:
        rating = int(data.get("rating", 5))
    except (TypeError, ValueError) as exc:
        raise ValueError("Rating must be a whole number between 1 and 5.") from exc

    if not product_name or not brand:
        raise ValueError("Product name and brand are required.")
    if not title or not content:
        raise ValueError("Review headline and your personal view are required.")
    if rating < 1 or rating > 5:
        raise ValueError("Rating must be between 1 and 5.")
    if category not in CATEGORIES:
        raise ValueError(f"Category must be one of: {', '.join(CATEGORIES)}.")
    if skin_type not in SKIN_TYPES:
        skin_type = "All"
    if image_url and not re.match(r"^https?://", image_url, re.IGNORECASE):
        raise ValueError("Image URL must start with http:// or https://.")

    would_repurchase = 1 if data.get("would_repurchase", True) else 0
    return {
        "product_name": product_name,
        "brand": brand,
        "category": category,
        "rating": rating,
        "title": title,
        "content": content,
        "pros": pros,
        "cons": cons,
        "skin_type": skin_type,
        "would_repurchase": would_repurchase,
        "price_paid": price_paid,
        "image_url": image_url,
    }


def create_review(
    data: dict[str, Any],
    user: dict[str, Any] | None = None,
    db_path: str | None = None,
) -> dict[str, Any]:
    """Insert a new cosmetic product blog review."""
    cleaned = _validate_review_payload(data)
    author_name = (
        user["display_name"]
        if user
        else str(data.get("author_name", "")).strip() or "Anonymous Reviewer"
    )
    user_id = user["id"] if user else None
    now = _utc_now()

    with get_connection(db_path) as conn:
        cur = conn.execute(
            """
            INSERT INTO reviews (
                user_id, author_name, product_name, brand, category, rating,
                title, content, pros, cons, skin_type, would_repurchase,
                price_paid, image_url, helpful_count, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?)
            """,
            (
                user_id,
                author_name,
                cleaned["product_name"],
                cleaned["brand"],
                cleaned["category"],
                cleaned["rating"],
                cleaned["title"],
                cleaned["content"],
                cleaned["pros"],
                cleaned["cons"],
                cleaned["skin_type"],
                cleaned["would_repurchase"],
                cleaned["price_paid"],
                cleaned["image_url"],
                now,
                now,
            ),
        )
        conn.commit()
        review_id = cur.lastrowid
    return get_review(review_id, db_path=db_path)  # type: ignore[return-value]


def update_review(
    review_id: int,
    data: dict[str, Any],
    user_id: int,
    db_path: str | None = None,
) -> dict[str, Any]:
    """Update an existing review owned by user_id."""
    with get_connection(db_path) as conn:
        existing = conn.execute(
            "SELECT id, user_id FROM reviews WHERE id = ?", (review_id,)
        ).fetchone()
        if not existing:
            raise LookupError("Review not found.")
        if existing["user_id"] != user_id:
            raise PermissionError("You can only edit reviews you created.")

        cleaned = _validate_review_payload(data)
        now = _utc_now()
        conn.execute(
            """
            UPDATE reviews
            SET product_name = ?, brand = ?, category = ?, rating = ?, title = ?,
                content = ?, pros = ?, cons = ?, skin_type = ?, would_repurchase = ?,
                price_paid = ?, image_url = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                cleaned["product_name"],
                cleaned["brand"],
                cleaned["category"],
                cleaned["rating"],
                cleaned["title"],
                cleaned["content"],
                cleaned["pros"],
                cleaned["cons"],
                cleaned["skin_type"],
                cleaned["would_repurchase"],
                cleaned["price_paid"],
                cleaned["image_url"],
                now,
                review_id,
            ),
        )
        conn.commit()
    return get_review(review_id, db_path=db_path)  # type: ignore[return-value]


def delete_review(
    review_id: int, user_id: int, db_path: str | None = None
) -> None:
    """Delete a review owned by user_id."""
    with get_connection(db_path) as conn:
        existing = conn.execute(
            "SELECT id, user_id FROM reviews WHERE id = ?", (review_id,)
        ).fetchone()
        if not existing:
            raise LookupError("Review not found.")
        if existing["user_id"] != user_id:
            raise PermissionError("You can only delete reviews you created.")
        conn.execute("DELETE FROM reviews WHERE id = ?", (review_id,))
        conn.commit()


def toggle_helpful(
    review_id: int, voter_key: str, db_path: str | None = None
) -> dict[str, Any]:
    """Toggle helpful vote for a review by voter_key and return updated count."""
    with get_connection(db_path) as conn:
        review = conn.execute(
            "SELECT id, helpful_count FROM reviews WHERE id = ?", (review_id,)
        ).fetchone()
        if not review:
            raise LookupError("Review not found.")

        existing = conn.execute(
            "SELECT id FROM helpful_votes WHERE review_id = ? AND voter_key = ?",
            (review_id, voter_key),
        ).fetchone()
        if existing:
            conn.execute("DELETE FROM helpful_votes WHERE id = ?", (existing["id"],))
            conn.execute(
                "UPDATE reviews SET helpful_count = MAX(0, helpful_count - 1) WHERE id = ?",
                (review_id,),
            )
            voted = False
        else:
            conn.execute(
                "INSERT INTO helpful_votes (review_id, voter_key, created_at) VALUES (?, ?, ?)",
                (review_id, voter_key, _utc_now()),
            )
            conn.execute(
                "UPDATE reviews SET helpful_count = helpful_count + 1 WHERE id = ?",
                (review_id,),
            )
            voted = True

        conn.commit()
        updated = conn.execute(
            "SELECT helpful_count FROM reviews WHERE id = ?", (review_id,)
        ).fetchone()
    return {"review_id": review_id, "helpful_count": updated["helpful_count"], "voted": voted}


def add_comment(
    review_id: int,
    author_name: str,
    body: str,
    user_id: int | None = None,
    db_path: str | None = None,
) -> dict[str, Any]:
    """Add a reader comment to a review."""
    clean_body = body.strip()
    clean_author = author_name.strip() or "Beauty Reader"
    if not clean_body:
        raise ValueError("Comment cannot be empty.")

    with get_connection(db_path) as conn:
        exists = conn.execute(
            "SELECT id FROM reviews WHERE id = ?", (review_id,)
        ).fetchone()
        if not exists:
            raise LookupError("Review not found.")
        cur = conn.execute(
            """
            INSERT INTO comments (review_id, user_id, author_name, body, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (review_id, user_id, clean_author, clean_body, _utc_now()),
        )
        conn.commit()
        comment = conn.execute(
            "SELECT * FROM comments WHERE id = ?", (cur.lastrowid,)
        ).fetchone()
    return dict(comment)


def get_stats(db_path: str | None = None) -> dict[str, Any]:
    """Return summary community metrics for the header and chatbot."""
    with get_connection(db_path) as conn:
        row = conn.execute(
            """
            SELECT
                COUNT(*) AS total_reviews,
                ROUND(AVG(rating), 1) AS avg_rating,
                COUNT(DISTINCT brand) AS total_brands
            FROM reviews
            """
        ).fetchone()
        cat_rows = conn.execute(
            "SELECT category, COUNT(*) AS count FROM reviews GROUP BY category ORDER BY count DESC"
        ).fetchall()
    return {
        "total_reviews": row["total_reviews"] or 0,
        "avg_rating": row["avg_rating"] or 0.0,
        "total_brands": row["total_brands"] or 0,
        "categories": [dict(c) for c in cat_rows],
    }


def search_reviews_for_chatbot(
    query: str,
    product_hint: str = "",
    limit: int = 6,
    db_path: str | None = None,
) -> list[dict[str, Any]]:
    """Rank and retrieve Cos Blogs reviews relevant to a user's product query."""
    all_reviews = list_reviews(db_path=db_path)
    if not all_reviews:
        return []

    combined_query = f"{product_hint} {query}".lower()
    tokens = [t for t in re.findall(r"[a-z0-9]+", combined_query) if len(t) >= 2]
    stop_words = {
        "the", "and", "for", "with", "this", "that", "what", "which", "about",
        "good", "best", "review", "reviews", "product", "products", "cosmetic",
        "cosmetics", "tell", "does", "have", "any", "from", "into", "your",
        "is", "are", "do", "how", "why", "can", "its", "it", "there", "available",
        "me", "more", "my", "you", "has", "not", "work", "would", "should",
    }
    keywords = [t for t in tokens if t not in stop_words]

    scored: list[tuple[int, dict[str, Any]]] = []
    for rev in all_reviews:
        score = 0
        product_brand = f"{rev['brand']} {rev['product_name']}".lower()
        meta_text = f"{rev['category']} {rev['skin_type']} {rev['title']}".lower()
        body_text = f"{rev['content']} {rev['pros']} {rev['cons']}".lower()
        product_tokens = set(re.findall(r"[a-z0-9]+", product_brand))
        meta_tokens = set(re.findall(r"[a-z0-9]+", meta_text))
        body_tokens = set(re.findall(r"[a-z0-9]+", body_text))

        if product_hint and product_hint.lower() in product_brand:
            score += 20

        for kw in keywords:
            if kw in product_tokens:
                score += 8
            if kw in meta_tokens:
                score += 4
            if kw in body_tokens:
                score += 2

        scored.append((score, rev))

    scored.sort(key=lambda item: (item[0], item[1]["helpful_count"], item[1]["rating"]), reverse=True)
    matched = [rev for score, rev in scored if score > 0][:limit]
    return matched
