# Cos Blogs

**Cos Blogs** is a community beauty and grooming review web application built with **Python**, **Flask**, **SQLite**, **LangChain**, and **OpenRouter**. Users can publish their own personal views on skincare, makeup, haircare, sun care, fragrances, body care and men's grooming products—and ask **CosBot**, an AI product advisor powered by LangChain + OpenRouter, questions about routines and products.

## Features

- **Beauty brand directory and product catalogue**: Browse the requested international and Indian brands, brand-specific collections, searchable product details, suitability filters, and matching community reviews.
- **Men’s Brand Directory**: Browse curated brand listings across skincare, haircare, beard and grooming, body care, and fragrance. Search brands, filter by category, open each shared brand collection, and browse only products explicitly classified as men's or unisex.
- **Photo and fact provenance**: The catalogue does not fabricate packshots. Products without an approved photo show a clear placeholder. Product photos are uploaded by an admin as JPEG, PNG, or WebP; ingredients and usage are only marked verified when an official source URL is supplied and the admin confirms it.
- **Private catalogue administration**: Add brands and products, edit product and brand details, attach authorized product images, and mark source-checked information verified at `/admin`.
- **Personal Cosmetic Reviews**: Write, read, filter, and search honest reviews with star ratings, pros & cons, skin/hair type tags, price paid, and repurchase verdicts.
- **User Accounts & Instant Posting**: Register/sign in to own, edit, and delete your reviews, or post right away as a guest reviewer.
- **Helpful Votes & Reader Comments**: Upvote helpful reviews and join discussions in review threads.
- **CosBot (LangChain + OpenRouter Chatbot)**:
  - Uses the server-side **`OPENROUTER_API_KEY`** (via OpenRouter's `https://openrouter.ai/api/v1` endpoint with `langchain-openai`); API keys are not entered or stored in the browser.
  - Automatically searches Cos Blogs community reviews in SQLite and injects matching product reviews as context into the LangChain prompt.
  - Uses only admin-verified catalogue facts for product-specific responses, distinguishes customer opinions from product details, and says when a listing is unverified.
  - Answers general beauty, skincare and grooming questions, supports basic skin-type guidance, and clearly distinguishes customer opinions from product facts.
  - Supports multi-turn conversation, product-focused Q&A shortcuts (`Ask AI`), session-persisted chat history, and OpenRouter model selection.
  - Does not guess product ingredient lists; users can provide the exact product version and its ingredient list for ingredient-specific help.
  - Provides general educational information, not medical diagnosis. Persistent skin concerns, severe irritation, or allergic reactions should be discussed with a healthcare professional.

## Setup & Run

1. **Configure environment variables.** Keep the existing `.env` file, or copy `.env.example` when setting up a fresh checkout. Configure the OpenRouter key, a persistent random Flask session key, and a private admin password:

   ```bash
   copy .env.example .env
   ```

   Generate a session key in PowerShell:

   ```env
   .\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_hex(32))"
   ```

   Put the generated value and your own long admin password in `.env`:

   ```env
   OPENROUTER_API_KEY=your_openrouter_key
   OPENROUTER_MODEL=openai/gpt-4o-mini
   FLASK_SECRET_KEY=your-generated-random-value
   COSBLOGS_ADMIN_PASSWORD=choose-a-long-private-password
   ```

2. **Run the server** using the project virtual environment:

   ```bash
   .venv\Scripts\python.exe app.py
   ```

3. Open `http://127.0.0.1:5000` in your browser.
4. Open `http://127.0.0.1:5000/brands` to browse brands, and `http://127.0.0.1:5000/admin` to manage the catalogue.

## Catalogue maintenance

- The first database initialization creates additive `brands` and `products` tables and seeds the requested brand names, the six Rhode product names supplied for this project, and distinct products already represented by the existing seed reviews. It does not replace review data.
- Seeded catalogue records intentionally have no product photo, ingredient claims, or how-to-use copy unless those details are added and checked. Use `/admin` to enter information against an official source page and upload an authorized product packshot.
- The admin accepts JPEG, PNG, and WebP files up to 5 MB. Images are stored under `static/uploads/`; no third-party image host or unverified remote URL is used for catalogue product photos.
- Add future brands and products through `/admin`. The searchable catalogue and SQLite schema are not limited to the initial set; duplicate products under a brand are rejected.
- Use the **Bulk product and image import** tools in `/admin` for UTF-8 CSV manifests and up to 30 image files (5 MB each, 64 MB request limit). Preview validates exact filename matches, duplicate records, image format and permission metadata before importing. Product rows require existing brand names; products without a matched image can still be imported, but an unmatched photograph is never assigned. Imported image records remain pending until approved in the image library.
- Product CSV headers: `Brand name`, `Product name`, `Category`, `Product description`, `Image filename`, `Official product page URL`, `Image source`, `Image licence/permission details`; optional `Audience` accepts `women`, `men`, or `unisex` and defaults to `unspecified` until reviewed. Editorial CSV headers: `Image filename`, `Alt text`, `Image source`, `Image licence/permission details`, `Attribution`. The authenticated Catalogue Admin provides downloadable header-only templates.
- Bulk editorial uploads use a separate manifest and queue. Uploaded JPEG, PNG and WebP files are validated, converted to WebP and stored under `static/uploads/`. The admin must confirm publication permission, provide source/licence details and approve each image before it appears publicly. Remote image embedding is disabled unless `COSBLOGS_ALLOWED_IMAGE_HOSTS` explicitly lists exact HTTPS hostnames.
- Men’s Grooming reuses the shared catalogue and supports category, brand, product type, suitability, search and sort filters. Existing products require an admin audience review before appearing in a gender-specific section; no products, prices, ingredients, ratings, retailer links, or photographs are fabricated to populate the section. Product pages retain clear placeholders until images, product facts and verified shopping links have been added.
- In `/admin`, use the catalogue audience selectors to classify one product at a time or select multiple matching products and assign Men, Women, or Unisex together. Existing products are never classified automatically; Men’s Grooming includes Men and Unisex, while Women’s Beauty includes Women and Unisex.

## Run Tests

```bash
.venv\Scripts\python.exe -m unittest discover -s tests -v
```
