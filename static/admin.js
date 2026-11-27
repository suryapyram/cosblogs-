function adminEscape(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

async function adminRequest(url, options = {}) {
  const headers = { ...(options.headers || {}) };
  if (options.body && !(options.body instanceof FormData)) {
    headers["Content-Type"] = "application/json";
  }
  const response = await fetch(url, { credentials: "same-origin", ...options, headers });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.error || `Request failed (${response.status})`);
  return data;
}

function showAdminMessage(id, message, isError = false) {
  const element = document.getElementById(id);
  element.textContent = message;
  element.classList.toggle("error", isError);
  element.classList.remove("hidden");
}

const adminAudienceOptions = [
  ["unspecified", "Unspecified"],
  ["men", "Men"],
  ["women", "Women"],
  ["unisex", "Unisex"],
];
let adminVisibleProductIds = [];
const adminSelectedProductIds = new Set();

function updateAudienceSelectionControls() {
  const selectedCount = adminSelectedProductIds.size;
  const selectedVisibleCount = adminVisibleProductIds.filter((id) =>
    adminSelectedProductIds.has(id)
  ).length;
  const selectAll = document.getElementById("selectAllAdminProducts");
  selectAll.checked =
    adminVisibleProductIds.length > 0 &&
    selectedVisibleCount === adminVisibleProductIds.length;
  selectAll.indeterminate =
    selectedVisibleCount > 0 &&
    selectedVisibleCount < adminVisibleProductIds.length;
  selectAll.disabled = adminVisibleProductIds.length === 0;
  document.getElementById("adminAudienceSelectionCount").textContent =
    `${selectedCount} selected`;
  document.getElementById("assignSelectedAudience").disabled =
    selectedCount === 0 || !document.getElementById("bulkAudienceValue").value;
}

async function loadAdminBrands(selectedSlug = "") {
  const data = await adminRequest("/api/brands");
  const options = data.brands
    .map((brand) => `<option value="${adminEscape(brand.slug)}" data-description="${adminEscape(brand.description)}" data-category="${adminEscape(brand.category)}" data-official-url="${adminEscape(brand.official_url)}">${adminEscape(brand.name)}</option>`)
    .join("");
  document.getElementById("adminBrandSelect").innerHTML = options;
  document.getElementById("productBrand").innerHTML = `<option value="">Choose brand</option>${options}`;
  if (selectedSlug) {
    document.getElementById("adminBrandSelect").value = selectedSlug;
    document.getElementById("productBrand").value = selectedSlug;
  }
  updateBrandDescription();
}

function updateBrandDescription() {
  const select = document.getElementById("adminBrandSelect");
  const option = select.selectedOptions[0];
  if (option) {
    document.getElementById("adminBrandDescription").value =
      option.dataset.description || "";
    document.getElementById("adminBrandCategory").value =
      option.dataset.category || "";
    document.getElementById("adminBrandOfficialUrl").value =
      option.dataset.officialUrl || "";
  }
}

async function loadAdminProducts(search = "") {
  const searchTerm = search.trim();
  const products = [];
  let total = 0;
  let offset = 0;
  do {
    const params = new URLSearchParams({
      limit: "100",
      offset: String(offset),
      search: searchTerm,
    });
    const data = await adminRequest(`/api/products?${params.toString()}`);
    products.push(...data.products);
    total = data.total;
    offset += data.products.length;
    if (!data.products.length) break;
  } while (offset < total);

  adminSelectedProductIds.clear();
  adminVisibleProductIds = products.map((product) => product.id);
  const target = document.getElementById("adminProductList");
  const missing = products.filter((product) => !product.image_path).length;
  const heading = document.querySelector(".admin-products-heading");
  heading.dataset.missingPhotos = String(missing);
  const existingCount = document.getElementById("adminMissingPhotoCount");
  if (!existingCount) {
    heading.insertAdjacentHTML("beforeend", '<span class="catalog-count" id="adminMissingPhotoCount"></span>');
  }
  document.getElementById("adminMissingPhotoCount").textContent =
    `${missing} missing ${missing === 1 ? "photo" : "photos"} in this view`;
  if (!products.length) {
    target.innerHTML = `<p class="catalog-empty">No catalogue products match this search.</p>`;
    updateAudienceSelectionControls();
    return;
  }
  target.innerHTML = `<div class="admin-product-table-wrap"><table class="admin-product-table">
    <thead><tr><th>Select</th><th>Product</th><th>Brand</th><th>Category</th><th>Audience</th><th>Photo</th><th>Details</th><th></th></tr></thead>
    <tbody>${products.map((product) => {
      const currentAudience = adminAudienceOptions.some(
        ([value]) => value === product.audience
      ) ? product.audience : "unspecified";
      const audienceOptions = adminAudienceOptions.map(([value, label]) =>
        `<option value="${value}"${value === currentAudience ? " selected" : ""}>${label}</option>`
      ).join("");
      return `<tr>
      <td><input type="checkbox" data-select-product="${product.id}" aria-label="Select ${adminEscape(product.name)}" /></td>
      <td>${adminEscape(product.name)}</td><td>${adminEscape(product.brand)}</td>
      <td>${adminEscape(product.category || "—")}</td>
      <td><div class="admin-inline-audience">
        <select data-product-audience="${product.id}" aria-label="Audience for ${adminEscape(product.name)}">${audienceOptions}</select>
        <button class="mini-btn" type="button" data-save-audience="${product.id}">Save</button>
      </div></td>
      <td>${product.image_path ? "Uploaded" : "Not supplied"}</td>
      <td>${product.is_verified ? "Verified" : "Unverified"}</td>
      <td><button class="mini-btn" type="button" data-edit-product="${product.id}">Edit</button></td>
    </tr>`;
    }).join("")}</tbody>
  </table></div>`;

  target.querySelectorAll("[data-edit-product]").forEach((button) => {
    button.addEventListener("click", () => {
      const product = products.find((item) => item.id === Number(button.dataset.editProduct));
      editCatalogProduct(product);
    });
  });
  target.querySelectorAll("[data-save-audience]").forEach((button) => {
    button.addEventListener("click", async () => {
      const productId = Number(button.dataset.saveAudience);
      const audience = target.querySelector(
        `[data-product-audience="${productId}"]`
      ).value;
      button.disabled = true;
      try {
        const result = await adminRequest("/api/admin/products/audience", {
          method: "POST",
          body: JSON.stringify({ product_ids: [productId], audience }),
        });
        await loadAdminProducts(
          document.getElementById("adminProductSearch").value.trim()
        );
        const label = adminAudienceOptions.find(([value]) => value === audience)[1];
        showAdminMessage(
          "adminListMessage",
          `Audience saved as ${label} for ${result.updated_count} product.`
        );
      } catch (error) {
        button.disabled = false;
        showAdminMessage("adminListMessage", error.message, true);
      }
    });
  });
  updateAudienceSelectionControls();
}

function editCatalogProduct(product) {
  const form = document.getElementById("productForm");
  form.reset();
  document.getElementById("productId").value = product.id;
  form.elements.brand_slug.value = product.brand_slug;
  form.elements.name.value = product.name;
  form.elements.category.value = product.category;
  form.elements.audience.value = product.audience || "unspecified";
  form.elements.description.value = product.description;
  form.elements.key_ingredients.value = product.key_ingredients;
  form.elements.benefits.value = product.benefits || "";
  form.elements.limitations.value = product.limitations || "";
  form.elements.skin_types.value = product.skin_types.replaceAll(",", ", ");
  form.elements.hair_types.value = product.hair_types.replaceAll(",", ", ");
  form.elements.how_to_use.value = product.how_to_use;
  form.elements.source_url.value = product.source_url;
  form.elements.amazon_url.value = product.amazon_url || "";
  form.elements.flipkart_url.value = product.flipkart_url || "";
  form.elements.is_verified.checked = product.is_verified;
  const preview = document.getElementById("productImagePreview");
  const removeButton = document.getElementById("removeProductImage");
  if (product.image_path) {
    preview.innerHTML = `<img src="/static/${product.image_path}" alt="Current packshot for ${adminEscape(product.name)}" />`;
    preview.classList.remove("hidden");
    removeButton.classList.remove("hidden");
  } else {
    preview.innerHTML = "";
    preview.classList.add("hidden");
    removeButton.classList.add("hidden");
  }
  document.getElementById("productFormHeading").textContent = `Edit ${product.name}`;
  document.getElementById("saveProductButton").textContent = "Save changes";
  document.getElementById("cancelProductEdit").classList.remove("hidden");
  form.scrollIntoView({ behavior: "smooth", block: "start" });
}

function resetProductForm() {
  const form = document.getElementById("productForm");
  form.reset();
  document.getElementById("productId").value = "";
  document.getElementById("productFormHeading").textContent = "Add a product";
  document.getElementById("saveProductButton").textContent = "Save product";
  document.getElementById("cancelProductEdit").classList.add("hidden");
  document.getElementById("productImagePreview").classList.add("hidden");
  document.getElementById("removeProductImage").classList.add("hidden");
}

async function bootAdmin() {
  const status = await adminRequest("/api/admin/session");
  const login = document.getElementById("adminLoginForm");
  const workspace = document.getElementById("adminWorkspace");
  const logout = document.getElementById("adminLogout");
  const setupNote = document.getElementById("adminSetupNote");

  if (!status.configured) {
    setupNote.textContent =
      "Admin tools are disabled. Configure COSBLOGS_ADMIN_PASSWORD in the server environment, then restart Flask.";
    document.getElementById("adminPassword").disabled = true;
    login.querySelector("button[type=submit]").disabled = true;
  }
  login.classList.toggle("hidden", status.authenticated);
  workspace.classList.toggle("hidden", !status.authenticated);
  logout.classList.toggle("hidden", !status.authenticated);

  if (status.authenticated) {
    await loadAdminBrands();
    await loadAdminProducts();
    await loadImageLibrary();
  }
}

document.getElementById("adminLoginForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  const message = document.getElementById("adminLoginMessage");
  message.classList.add("hidden");
  try {
    await adminRequest("/api/admin/login", {
      method: "POST",
      body: JSON.stringify({ password: document.getElementById("adminPassword").value }),
    });
    document.getElementById("adminPassword").value = "";
    await bootAdmin();
  } catch (error) {
    showAdminMessage("adminLoginMessage", error.message, true);
  }
});

document.getElementById("adminLogout").addEventListener("click", async () => {
  try {
    await adminRequest("/api/admin/logout", { method: "POST" });
    await bootAdmin();
  } catch (error) {
    showAdminMessage("adminListMessage", error.message, true);
  }
});

document.getElementById("brandForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  const formData = new FormData(event.currentTarget);
  try {
    await adminRequest("/api/admin/brands", {
      method: "POST",
      body: JSON.stringify(Object.fromEntries(formData.entries())),
    });
    event.currentTarget.reset();
    await loadAdminBrands();
    await loadAdminProducts();
    showAdminMessage("brandMessage", "Brand added.");
  } catch (error) {
    showAdminMessage("brandMessage", error.message, true);
  }
});

document.getElementById("brandDescriptionForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  const formData = new FormData(event.currentTarget);
  const slug = formData.get("brand_slug");
  if (formData.get("logo_file")?.name && formData.get("logo_rights_confirmed") !== "true") {
    showAdminMessage("brandEditMessage", "Confirm that you have permission to publish this brand logo.", true);
    return;
  }
  try {
    await adminRequest(`/api/admin/brands/${encodeURIComponent(slug)}`, {
      method: "PUT",
      body: formData,
    });
    showAdminMessage("brandEditMessage", "Brand description updated.");
  } catch (error) {
    showAdminMessage("brandEditMessage", error.message, true);
  }
});

document.getElementById("adminBrandSelect").addEventListener("change", updateBrandDescription);

document.getElementById("productForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  const imageInput = document.getElementById("productImage");
  if (imageInput.files.length && !document.getElementById("imageRightsConfirmed").checked) {
    showAdminMessage("productMessage", "Confirm that you have permission to publish this product photo.", true);
    return;
  }
  const productId = document.getElementById("productId").value;
  const formData = new FormData(form);
  formData.delete("product_id");
  const endpoint = productId
    ? `/api/admin/products/${encodeURIComponent(productId)}`
    : "/api/admin/products";
  try {
    await adminRequest(endpoint, {
      method: productId ? "PUT" : "POST",
      body: formData,
    });
    resetProductForm();
    await loadAdminProducts(document.getElementById("adminProductSearch").value.trim());
    await loadAdminBrands();
    showAdminMessage("productMessage", "Product saved.");
  } catch (error) {
    showAdminMessage("productMessage", error.message, true);
  }
});

document.getElementById("cancelProductEdit").addEventListener("click", resetProductForm);
document.getElementById("productImage").addEventListener("change", (event) => {
  const file = event.currentTarget.files[0];
  const preview = document.getElementById("productImagePreview");
  if (!file) {
    preview.classList.add("hidden");
    preview.innerHTML = "";
    return;
  }
  preview.innerHTML = "";
  const image = document.createElement("img");
  image.alt = "New product packshot preview";
  image.src = URL.createObjectURL(file);
  image.addEventListener("load", () => URL.revokeObjectURL(image.src), { once: true });
  preview.appendChild(image);
  preview.classList.remove("hidden");
});

document.getElementById("brandLogoFile").addEventListener("change", (event) => {
  const file = event.currentTarget.files[0];
  const preview = document.getElementById("brandLogoPreview");
  if (!file) {
    preview.classList.add("hidden");
    preview.innerHTML = "";
    return;
  }
  preview.innerHTML = "";
  const image = document.createElement("img");
  image.alt = "Brand logo preview";
  image.src = URL.createObjectURL(file);
  image.addEventListener("load", () => URL.revokeObjectURL(image.src), { once: true });
  preview.appendChild(image);
  preview.classList.remove("hidden");
});

async function loadImageLibrary() {
  const type = document.getElementById("imageLibraryFilter").value;
  const params = type ? `?type=${encodeURIComponent(type)}` : "";
  const data = await adminRequest(`/api/admin/images${params}`);
  const target = document.getElementById("imageLibrary");
  if (!data.images.length) {
    target.innerHTML = '<p class="catalog-empty">No image submissions match this filter.</p>';
    return;
  }
  target.innerHTML = data.images.map((image) => {
    const source = image.local_path
      ? `/static/${image.local_path}`
      : image.approved_url;
    return `<article class="admin-image-row">
      ${source ? `<img src="${adminEscape(source)}" alt="${adminEscape(image.alt_text)}" />` : ""}
      <div>
        <strong>${adminEscape(image.image_type)} image</strong>
        <span>${adminEscape(image.brand_name || "No brand")} · ${adminEscape(image.product_name || "No product")}</span>
        <small>Status: ${adminEscape(image.approval_status)}</small>
      </div>
      <div class="admin-image-actions">
        ${image.approval_status !== "approved" ? `<button type="button" class="mini-btn" data-image-status="${image.id}" data-status="approved">Approve</button>` : ""}
        ${image.approval_status !== "rejected" ? `<button type="button" class="mini-btn" data-image-status="${image.id}" data-status="rejected">Reject</button>` : ""}
        <button type="button" class="mini-btn" data-delete-image="${image.id}">Delete</button>
      </div>
    </article>`;
  }).join("");

  target.querySelectorAll("[data-image-status]").forEach((button) => {
    button.addEventListener("click", async () => {
      try {
        await adminRequest(`/api/admin/images/${button.dataset.imageStatus}`, {
          method: "PUT",
          body: JSON.stringify({ approval_status: button.dataset.status }),
        });
        await loadImageLibrary();
      } catch (error) {
        showAdminMessage("imageMessage", error.message, true);
      }
    });
  });
  target.querySelectorAll("[data-delete-image]").forEach((button) => {
    button.addEventListener("click", async () => {
      try {
        await adminRequest(`/api/admin/images/${button.dataset.deleteImage}`, {
          method: "DELETE",
        });
        await loadImageLibrary();
      } catch (error) {
        showAdminMessage("imageMessage", error.message, true);
      }
    });
  });
}

document.getElementById("centralImageFile").addEventListener("change", (event) => {
  const file = event.currentTarget.files[0];
  const preview = document.getElementById("centralImagePreview");
  if (!file) {
    preview.classList.add("hidden");
    preview.innerHTML = "";
    return;
  }
  preview.innerHTML = "";
  const image = document.createElement("img");
  image.alt = "Central image library preview";
  image.src = URL.createObjectURL(file);
  image.addEventListener("load", () => URL.revokeObjectURL(image.src), { once: true });
  preview.appendChild(image);
  preview.classList.remove("hidden");
});

document.getElementById("imageForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  const fileInput = document.getElementById("centralImageFile");
  if (fileInput.files.length && document.getElementById("centralImageRights").checked !== true) {
    showAdminMessage("imageMessage", "Confirm that you have permission to publish this image.", true);
    return;
  }
  try {
    await adminRequest("/api/admin/images", {
      method: "POST",
      body: new FormData(form),
    });
    form.reset();
    document.getElementById("centralImagePreview").classList.add("hidden");
    await loadImageLibrary();
    showAdminMessage("imageMessage", "Image submitted for approval.");
  } catch (error) {
    showAdminMessage("imageMessage", error.message, true);
  }
});

document.getElementById("imageLibraryFilter").addEventListener("change", () => {
  loadImageLibrary().catch((error) => showAdminMessage("imageMessage", error.message, true));
});
document.getElementById("refreshImageLibrary").addEventListener("click", () => {
  loadImageLibrary().catch((error) => showAdminMessage("imageMessage", error.message, true));
});

document.getElementById("removeProductImage").addEventListener("click", async () => {
  const productId = document.getElementById("productId").value;
  if (!productId) return;
  try {
    await adminRequest(`/api/admin/products/${encodeURIComponent(productId)}/image`, {
      method: "DELETE",
    });
    document.getElementById("productImagePreview").classList.add("hidden");
    document.getElementById("productImagePreview").innerHTML = "";
    document.getElementById("removeProductImage").classList.add("hidden");
    await loadAdminProducts(document.getElementById("adminProductSearch").value.trim());
    showAdminMessage("productMessage", "Product photograph removed.");
  } catch (error) {
    showAdminMessage("productMessage", error.message, true);
  }
});
document.getElementById("adminProductSearch").addEventListener("input", (event) => {
  loadAdminProducts(event.currentTarget.value.trim()).catch((error) => {
    showAdminMessage("adminListMessage", error.message, true);
  });
});

document.getElementById("selectAllAdminProducts").addEventListener("change", (event) => {
  if (event.currentTarget.checked) {
    adminVisibleProductIds.forEach((id) => adminSelectedProductIds.add(id));
  } else {
    adminSelectedProductIds.clear();
  }
  document.querySelectorAll("[data-select-product]").forEach((checkbox) => {
    checkbox.checked = adminSelectedProductIds.has(Number(checkbox.dataset.selectProduct));
  });
  updateAudienceSelectionControls();
});

document.getElementById("adminProductList").addEventListener("change", (event) => {
  const checkbox = event.target.closest("[data-select-product]");
  if (!checkbox) return;
  const productId = Number(checkbox.dataset.selectProduct);
  if (checkbox.checked) {
    adminSelectedProductIds.add(productId);
  } else {
    adminSelectedProductIds.delete(productId);
  }
  updateAudienceSelectionControls();
});

document.getElementById("bulkAudienceValue").addEventListener("change", () => {
  updateAudienceSelectionControls();
});

document.getElementById("assignSelectedAudience").addEventListener("click", async (event) => {
  const button = event.currentTarget;
  const productIds = [...adminSelectedProductIds];
  const audience = document.getElementById("bulkAudienceValue").value;
  if (!productIds.length || !audience) return;
  button.disabled = true;
  try {
    const result = await adminRequest("/api/admin/products/audience", {
      method: "POST",
      body: JSON.stringify({ product_ids: productIds, audience }),
    });
    await loadAdminProducts(
      document.getElementById("adminProductSearch").value.trim()
    );
    const label = adminAudienceOptions.find(([value]) => value === audience)[1];
    showAdminMessage(
      "adminListMessage",
      `Audience saved as ${label} for ${result.updated_count} products.`
    );
  } catch (error) {
    showAdminMessage("adminListMessage", error.message, true);
  } finally {
    updateAudienceSelectionControls();
  }
});

function renderBulkFilePreviews(inputId, targetId) {
  const input = document.getElementById(inputId);
  const target = document.getElementById(targetId);
  input.addEventListener("change", () => {
    target.replaceChildren();
    target.dataset.filesChanged = "true";
    const form = input.closest("form");
    form.querySelector("[data-import-commit]").disabled = true;
    [...input.files].forEach((file) => {
      const card = document.createElement("div");
      card.className = "bulk-image-preview-item";
      const img = document.createElement("img");
      img.alt = `Preview of ${file.name}`;
      const objectUrl = URL.createObjectURL(file);
      img.src = objectUrl;
      img.addEventListener("load", () => URL.revokeObjectURL(objectUrl), { once: true });
      const label = document.createElement("span");
      label.textContent = file.name;
      card.append(img, label);
      target.appendChild(card);
    });
  });
}

function renderImportPreview(target, data) {
  const rows = data.rows.map((row) => {
    const details = [...new Set([...(row.errors || []), ...(row.warnings || [])])];
    if (!details.length) details.push(`Image: ${row.image_status}`);
    if (row.duplicate_product) details.push("Product is already in the catalogue.");
    return `<li><strong>CSV row ${row.row}: ${adminEscape(row.brand_name)} — ${adminEscape(row.product_name)}</strong>
      <span class="import-status import-${row.ready ? "ready" : row.duplicate_product || row.image_status === "duplicate" ? "duplicate" : "issue"}">${row.ready ? "Ready" : row.duplicate_product || row.image_status === "duplicate" ? "Duplicate" : "Needs attention"}</span>
      <small>${adminEscape(details.join("; "))}</small></li>`;
  }).join("");
  const files = data.files.map((file) =>
    `<li>${adminEscape(file.filename)} — ${adminEscape(file.status)}${file.error ? `: ${adminEscape(file.error)}` : ""}</li>`
  ).join("");
  target.innerHTML = `<p>Preview: ${data.summary.ready} ready · ${data.summary.failed} failed · ${data.summary.unmatched} unmatched CSV rows · ${data.summary.unmatched_files || 0} unmatched/invalid files · ${data.summary.duplicates} duplicates</p>
    <h4>CSV rows</h4><ul>${rows}</ul><h4>Uploaded files</h4><ul>${files}</ul>`;
}

function setupBulkImport(mode, formId, reportId, previewTargetId) {
  const form = document.getElementById(formId);
  const report = document.getElementById(reportId);
  const previewButton = form.querySelector("[data-import-preview]");
  const commitButton = form.querySelector("[data-import-commit]");
  let previewReady = false;
  previewButton.addEventListener("click", async () => {
    report.textContent = "Checking CSV rows and uploaded image files...";
    commitButton.disabled = true;
    previewReady = false;
    try {
      const formData = new FormData(form);
      formData.set("import_type", mode);
      const data = await adminRequest("/api/admin/import/preview", {
        method: "POST",
        body: formData,
      });
      renderImportPreview(report, data);
      previewReady = data.summary.ready > 0;
      commitButton.disabled = !previewReady;
    } catch (error) {
      report.textContent = error.message;
    }
  });
  commitButton.addEventListener("click", async () => {
    if (!previewReady) return;
    commitButton.disabled = true;
    report.textContent = "Importing valid records...";
    try {
      const formData = new FormData(form);
      formData.set("import_type", mode);
      const data = await adminRequest("/api/admin/import/commit", {
        method: "POST",
        body: formData,
      });
      const summary = data.summary;
      const results = data.report.map((item) =>
        `<li><strong>${item.type === "image" ? "Image " : `Row ${item.row}: `}${adminEscape(item.brand)} ${adminEscape(item.product)}</strong>
          <span class="import-status import-${adminEscape(item.status)}">${adminEscape(item.status)}</span>
          <small>${adminEscape(item.message)}</small></li>`
      ).join("");
      report.innerHTML = `<p>Import report: ${summary.successful} successful · ${summary.failed} failed · ${summary.unmatched} unmatched · ${summary.duplicate} duplicates</p><ul>${results}</ul>`;
      previewReady = false;
      await loadAdminProducts();
      await loadImageLibrary();
    } catch (error) {
      report.textContent = error.message;
      commitButton.disabled = false;
    }
  });
  form.querySelectorAll("input[type=file]").forEach((input) => {
    input.addEventListener("change", () => {
      previewReady = false;
      commitButton.disabled = true;
    });
  });
  renderBulkFilePreviews(
    mode === "products" ? "bulkProductImages" : "bulkEditorialImages",
    previewTargetId,
  );
}

setupBulkImport(
  "products",
  "bulkProductImportForm",
  "bulkProductImportReport",
  "bulkProductImagePreview",
);
setupBulkImport(
  "editorial",
  "bulkEditorialImportForm",
  "bulkEditorialImportReport",
  "bulkEditorialImagePreview",
);

bootAdmin().catch((error) => {
  showAdminMessage("adminLoginMessage", error.message, true);
});
