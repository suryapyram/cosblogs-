const catalogState = {
  brands: [],
  offset: 0,
  total: 0,
};

function catalogEscape(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

async function catalogRequest(url) {
  const response = await fetch(url);
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.error || `Request failed (${response.status})`);
  return data;
}

function showCatalogError(elementId, error) {
  const element = document.getElementById(elementId);
  if (!element) return;
  element.textContent = error.message;
  element.classList.remove("hidden");
}

function productPhoto(product) {
  if (!product.image_path) {
    return `<div class="product-placeholder" role="img" aria-label="Product photograph not available">
      <span>Product photo not supplied</span>
      <small>Catalogue photography will appear when an approved packshot is added.</small>
    </div>`;
  }
  const path = product.image_path.split("/").map(encodeURIComponent).join("/");
  return `<img src="/static/${path}" alt="Product photograph of ${catalogEscape(product.name)} by ${catalogEscape(product.brand)}" loading="lazy" decoding="async" />`;
}

function productCard(product) {
  const status = product.is_verified
    ? '<span class="verified-label">Details reviewed</span>'
    : '<span class="verified-label pending">Awaiting verification</span>';
  const rating = Number(product.review_count || 0)
    ? `<span class="product-rating" aria-label="${Number(product.average_rating).toFixed(1)} out of 5 from ${Number(product.review_count)} reviews">★ ${Number(product.average_rating).toFixed(1)} · ${Number(product.review_count)} ${Number(product.review_count) === 1 ? "review" : "reviews"}</span>`
    : '<span class="product-rating">No reviews yet</span>';
  return `<article class="catalog-product-card">
    <a class="catalog-product-photo" href="/products/${product.id}">${productPhoto(product)}</a>
    <div class="catalog-product-copy">
      <a class="product-brand-link" href="/brands/${encodeURIComponent(product.brand_slug)}">${catalogEscape(product.brand)}</a>
      <h3><a href="/products/${product.id}">${catalogEscape(product.name)}</a></h3>
      <div class="product-card-meta"><span>${catalogEscape(product.category || "Category not specified")}</span>${status}</div>
      ${rating}
      <a class="text-link" href="/products/${product.id}">View product details <span aria-hidden="true">&rarr;</span></a>
    </div>
  </article>`;
}

function attachProductImageFallbacks(root) {
  root.querySelectorAll(".catalog-product-photo img").forEach((image) => {
    image.addEventListener("error", () => {
      const placeholder = document.createElement("div");
      placeholder.className = "product-placeholder";
      placeholder.setAttribute("role", "img");
      placeholder.setAttribute("aria-label", "Product photograph unavailable");
      placeholder.innerHTML = "<span>Product photo unavailable</span><small>Ask a catalogue admin to upload a verified packshot.</small>";
      image.replaceWith(placeholder);
    }, { once: true });
  });
}

function brandCard(brand) {
  const count = Number(brand.product_count || 0);
  const mark = brand.logo_path
    ? `<img class="brand-logo" src="/static/${brand.logo_path.split("/").map(encodeURIComponent).join("/")}" alt="${catalogEscape(brand.name)} logo" />`
    : `<span class="brand-wordmark">${catalogEscape(brand.name)}</span>`;
  return `<a class="brand-directory-card" href="/brands/${encodeURIComponent(brand.slug)}">
    ${mark}
    <span class="brand-product-count">${count} ${count === 1 ? "product" : "products"} listed</span>
    <span class="brand-card-arrow" aria-hidden="true">&rarr;</span>
  </a>`;
}

function readProductFilters(prefix) {
  const value = (suffix) => document.getElementById(`${prefix}${suffix}`)?.value || "";
  return {
    search: value("Search"),
    category: value("Category"),
    skin_type: value("Skin"),
    hair_type: value("Hair"),
    sort: value("Sort"),
  };
}

async function fetchProducts({
  targetId,
  loadMoreId,
  filters,
  brand = "",
  audience = "",
  categories = [],
  append = false,
}) {
  const target = document.getElementById(targetId);
  const loadMore = document.getElementById(loadMoreId);
  if (!append) catalogState.offset = 0;
  const params = new URLSearchParams({
    limit: "24",
    offset: String(catalogState.offset),
  });
  Object.entries(filters).forEach(([key, value]) => {
    if (value) params.set(key, value);
  });
  if (brand) params.set("brand", brand);
  if (audience) params.set("audience", audience);
  if (categories.length) params.set("categories", categories.join(","));

  try {
    const data = await catalogRequest(`/api/products?${params.toString()}`);
    catalogState.total = data.total;
    if (!append) target.innerHTML = "";
    if (data.products.length) {
      target.insertAdjacentHTML("beforeend", data.products.map(productCard).join(""));
      attachProductImageFallbacks(target);
    } else if (!append) {
      const emptyMessage = targetId === "menProducts"
        ? "No catalogue products match these filters. A product appears here only after an administrator confirms it is for men or unisex."
        : "No catalogue products match these filters yet.";
      target.innerHTML = `<p class="catalog-empty">${emptyMessage}</p>`;
    }
    catalogState.offset += data.products.length;
    loadMore.classList.toggle("hidden", catalogState.offset >= catalogState.total);
  } catch (error) {
    const errorId = targetId === "brandProducts"
      ? "brandCatalogError"
      : targetId === "menProducts"
        ? "menCatalogError"
        : "catalogError";
    showCatalogError(errorId, error);
  }
}

async function loadHomeProducts() {
  const target = document.getElementById("homeProducts");
  if (!target) return;
  try {
    const data = await catalogRequest("/api/products?limit=8&offset=0");
    if (!data.products.length) {
      target.innerHTML = '<p class="catalog-empty">No catalogue products are listed yet.</p>';
      return;
    }
    target.innerHTML = data.products.map(productCard).join("");
    attachProductImageFallbacks(target);
  } catch (error) {
    target.innerHTML = '<p class="catalog-empty">Catalogue products could not be loaded.</p>';
  }
}

async function loadBrandDirectory() {
  try {
    const data = await catalogRequest("/api/brands");
    catalogState.brands = data.brands;
    const preferred = ["Rhode", "Rare Beauty", "Fenty Beauty", "Huda Beauty", "The Ordinary", "CeraVe", "Laneige", "Minimalist"];
    const featured = preferred
      .map((name) => catalogState.brands.find((brand) => brand.name.toLowerCase() === name.toLowerCase()))
      .filter(Boolean);

    const homeBrands = document.getElementById("homeBrandList");
    if (homeBrands) {
      homeBrands.innerHTML = featured.map(brandCard).join("");
    }

    const directory = document.getElementById("brandDirectory");
    if (!directory) return;
    directory.innerHTML = catalogState.brands.map(brandCard).join("");
    document.getElementById("brandCount").textContent = `${catalogState.brands.length} brands`;

    const search = document.getElementById("brandSearchInput");
    const filterBrands = () => {
      const query = search.value.trim().toLowerCase();
      directory.querySelectorAll(".brand-directory-card").forEach((card) => {
        card.classList.toggle("hidden", !card.textContent.toLowerCase().includes(query));
      });
    };
    search.addEventListener("input", filterBrands);
    filterBrands();
  } catch (error) {
    showCatalogError("catalogError", error);
  }
}

function initDirectoryPage() {
  const filters = () => readProductFilters("directory");
  const search = document.getElementById("brandSearchInput");
  const productSearch = () => {
    const values = filters();
    values.search = search.value.trim();
    fetchProducts({
      targetId: "directoryProducts",
      loadMoreId: "loadMoreProducts",
      filters: values,
    });
  };
  [search, document.getElementById("directoryCategory"), document.getElementById("directorySkin"),
    document.getElementById("directoryHair"), document.getElementById("directorySort")].forEach((element) => {
    element.addEventListener("input", productSearch);
    element.addEventListener("change", productSearch);
  });
  document.getElementById("loadMoreProducts").addEventListener("click", () => {
    const values = filters();
    values.search = search.value.trim();
    fetchProducts({
      targetId: "directoryProducts",
      loadMoreId: "loadMoreProducts",
      filters: values,
      append: true,
    });
  });
  productSearch();
}

function initBrandPage() {
  const slug = document.body.dataset.brandSlug;
  const audience = document.body.dataset.brandAudience || "";
  const filters = () => readProductFilters("brandProduct");
  const refresh = () => fetchProducts({
    targetId: "brandProducts",
    loadMoreId: "brandLoadMore",
    filters: filters(),
    brand: slug,
    audience,
  });
  ["brandProductSearch", "brandProductCategory", "brandProductSkin", "brandProductHair", "brandProductSort"]
    .forEach((id) => {
      const element = document.getElementById(id);
      element.addEventListener("input", refresh);
      element.addEventListener("change", refresh);
    });
  document.getElementById("brandLoadMore").addEventListener("click", () => {
    fetchProducts({
      targetId: "brandProducts",
      loadMoreId: "brandLoadMore",
      filters: filters(),
      brand: slug,
      audience,
      append: true,
    });
  });
  refresh();
}

async function initMenPage() {
  const brandSearch = document.getElementById("menBrandSearch");
  const brandCategory = document.getElementById("menBrandCategory");
  const brandSections = [...document.querySelectorAll(".mens-brand-category")];
  const filterBrandDirectory = () => {
    const query = brandSearch.value.trim().toLowerCase();
    let visibleBrands = 0;
    brandSections.forEach((section) => {
      const categoryMatches = !brandCategory.value || section.dataset.category === brandCategory.value;
      let sectionBrands = 0;
      section.querySelectorAll(".men-brand-card").forEach((card) => {
        const matches = categoryMatches && card.dataset.brandName.includes(query);
        card.classList.toggle("hidden", !matches);
        if (matches) sectionBrands += 1;
      });
      section.classList.toggle("hidden", sectionBrands === 0);
      visibleBrands += sectionBrands;
    });
    document.getElementById("menBrandEmpty").classList.toggle("hidden", visibleBrands > 0);
  };
  brandSearch.addEventListener("input", filterBrandDirectory);
  brandCategory.addEventListener("change", filterBrandDirectory);
  filterBrandDirectory();

  const categoryValues = document.body.dataset.groomingCategories
    .split(",")
    .map((category) => category.trim())
    .filter(Boolean);
  const brandFilter = document.getElementById("menBrand");
  const mensBrandSlugs = new Set(
    [...document.querySelectorAll(".men-brand-card")].map((card) => card.dataset.brandSlug),
  );
  const refresh = (append = false) => fetchProducts({
    targetId: "menProducts",
    loadMoreId: "menLoadMore",
    filters: {
      search: document.getElementById("menSearch").value.trim(),
      brand: brandFilter.value,
      category: document.getElementById("menCategory").value,
      skin_type: document.getElementById("menSkin").value,
      hair_type: document.getElementById("menHair").value,
      sort: document.getElementById("menSort").value,
    },
    audience: "men",
    categories: categoryValues,
    append,
  });
  try {
    const data = await catalogRequest("/api/brands");
    brandFilter.insertAdjacentHTML(
      "beforeend",
      data.brands.filter((brand) => mensBrandSlugs.has(brand.slug)).map((brand) =>
        `<option value="${catalogEscape(brand.slug)}">${catalogEscape(brand.name)}</option>`
      ).join(""),
    );
  } catch (error) {
    showCatalogError("menCatalogError", error);
  }
  ["menSearch", "menBrand", "menSkin", "menHair", "menSort"].forEach((id) => {
    const element = document.getElementById(id);
    element.addEventListener("input", () => refresh());
    element.addEventListener("change", () => refresh());
  });
  document.getElementById("menCategory").addEventListener("change", () => refresh());
  document.getElementById("menLoadMore").addEventListener("click", () => refresh(true));
  refresh();
}

function reviewCard(review) {
  const stars = "★".repeat(Number(review.rating)) + "☆".repeat(5 - Number(review.rating));
  return `<article class="community-review-card">
    <div class="review-rating"><span aria-label="${review.rating} out of 5 stars">${stars}</span><strong>${review.rating}/5</strong></div>
    <h3>${catalogEscape(review.title)}</h3>
    <p class="review-byline">By ${catalogEscape(review.author_name)} · ${catalogEscape(review.skin_type)} skin/hair</p>
    <p>${catalogEscape(review.content)}</p>
    <div class="pros-cons-grid">
      <div><strong>Pros</strong><p>${catalogEscape(review.pros || "Not specified")}</p></div>
      <div><strong>Cons</strong><p>${catalogEscape(review.cons || "Not specified")}</p></div>
    </div>
    <span class="review-helpful-count">${Number(review.helpful_count || 0)} found this helpful</span>
  </article>`;
}

async function initProductPage() {
  const productId = document.body.dataset.productId;
  try {
    const data = await catalogRequest(`/api/products/${productId}/reviews`);
    const reviews = data.reviews;
    const target = document.getElementById("productReviews");
    if (!reviews.length) {
      target.innerHTML = `<p class="catalog-empty">No community reviews for this product yet. Be the first to share your experience.</p>`;
      return;
    }
    const average = reviews.reduce((sum, review) => sum + Number(review.rating), 0) / reviews.length;
    document.getElementById("productRatingSummary").textContent =
      `${average.toFixed(1)} / 5 · ${reviews.length} ${reviews.length === 1 ? "review" : "reviews"}`;
    target.innerHTML = reviews.map(reviewCard).join("");
  } catch (error) {
    showCatalogError("productError", error);
  }

  document.getElementById("askProductCosbot").addEventListener("click", () => {
    const productName = document.querySelector(".product-detail-copy h1").textContent;
    const brandName = document.querySelector(".product-brand-link").textContent;
    const query = new URLSearchParams({
      ask_brand: brandName,
      ask_product: productName,
    });
    window.location.href = `/?${query.toString()}`;
  });
}

const page = document.body.dataset.page;
if (page === "home" || page === "brands") loadBrandDirectory();
if (page === "home") loadHomeProducts();
if (page === "brands") initDirectoryPage();
if (page === "brand") initBrandPage();
if (page === "product") initProductPage();
if (page === "men") initMenPage();
