const state = {
  user: null,
  reviews: [],
  category: "All",
  skinType: "All",
  sort: "newest",
  search: "",
  authMode: "login",
  chatHistory: loadChatHistory(),
  productHint: "",
  openrouterConfigured: false,
  models: [],
  votedIds: new Set(JSON.parse(sessionStorage.getItem("cosblogs_voted") || "[]")),
};

const els = {
  reviewsGrid: document.getElementById("reviewsGrid"),
  reviewsStatus: document.getElementById("reviewsStatus"),
  statReviews: document.getElementById("statReviews"),
  statBrands: document.getElementById("statBrands"),
  statAvgRating: document.getElementById("statAvgRating"),
  searchInput: document.getElementById("searchInput"),
  categoryPills: document.getElementById("categoryPills"),
  skinFilter: document.getElementById("skinFilter"),
  sortFilter: document.getElementById("sortFilter"),
  authArea: document.getElementById("authArea"),
  detailModal: document.getElementById("detailModal"),
  detailContent: document.getElementById("detailContent"),
  writeModal: document.getElementById("writeModal"),
  writeModalTitle: document.getElementById("writeModalTitle"),
  reviewForm: document.getElementById("reviewForm"),
  reviewFormError: document.getElementById("reviewFormError"),
  authModal: document.getElementById("authModal"),
  authForm: document.getElementById("authForm"),
  authFormError: document.getElementById("authFormError"),
  chatDrawer: document.getElementById("chatDrawer"),
  chatFab: document.getElementById("chatFab"),
  chatMessages: document.getElementById("chatMessages"),
  chatForm: document.getElementById("chatForm"),
  chatInput: document.getElementById("chatInput"),
  chatSendBtn: document.getElementById("chatSendBtn"),
  chatSettingsPanel: document.getElementById("chatSettingsPanel"),
  chatModelSelect: document.getElementById("chatModelSelect"),
  openrouterStatusBadge: document.getElementById("openrouterStatusBadge"),
  chatProductContext: document.getElementById("chatProductContext"),
  chatProductHintLabel: document.getElementById("chatProductHintLabel"),
};

function loadChatHistory() {
  const savedHistory = sessionStorage.getItem("cosblogs_chat_history");
  if (!savedHistory) return [];
  try {
    const history = JSON.parse(savedHistory);
    if (!Array.isArray(history)) throw new TypeError("Chat history must be an array.");
    return history
      .filter(
        (item) =>
          item &&
          ["user", "assistant"].includes(item.role) &&
          typeof item.content === "string"
      )
      .slice(-20);
  } catch {
    sessionStorage.removeItem("cosblogs_chat_history");
    return [];
  }
}

function saveChatHistory() {
  sessionStorage.setItem("cosblogs_chat_history", JSON.stringify(state.chatHistory));
}

function escapeHtml(text) {
  return String(text ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function renderStars(rating) {
  const n = Math.max(1, Math.min(5, Number(rating) || 5));
  return "&#9733;".repeat(n) + "&#9734;".repeat(5 - n);
}

function reviewPhoto(review) {
  const imagePath = review.image_url || (
    review.catalog_image_path ? `/static/${review.catalog_image_path}` : ""
  );
  if (!imagePath) {
    return `<div class="review-photo-placeholder">Product photo not supplied</div>`;
  }
  const alt = `${review.brand} ${review.product_name} product photo`;
  return `<div class="review-photo"><img class="card-image" src="${escapeHtml(
    imagePath
  )}" alt="${escapeHtml(alt)}" loading="lazy" decoding="async" /></div>`;
}

function attachReviewPhotoFallbacks(root) {
  root.querySelectorAll(".review-photo img").forEach((image) => {
    image.addEventListener("error", () => {
      const placeholder = document.createElement("div");
      placeholder.className = "review-photo-placeholder";
      placeholder.textContent = "Product photo unavailable";
      image.closest(".review-photo").replaceWith(placeholder);
    }, { once: true });
  });
}

function formatSimpleMarkdown(raw) {
  const escaped = escapeHtml(raw);
  const lines = escaped.split("\n");
  let html = "";
  let inList = false;

  for (const line of lines) {
    const trimmed = line.trim();
    const formatted = trimmed
      .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
      .replace(/`([^`]+)`/g, "<code>$1</code>");

    if (trimmed.startsWith("- ") || trimmed.startsWith("* ")) {
      if (!inList) {
        html += "<ul>";
        inList = true;
      }
      html += `<li>${formatted.slice(2)}</li>`;
    } else {
      if (inList) {
        html += "</ul>";
        inList = false;
      }
      if (formatted) {
        html += `<p style="margin:0 0 6px;">${formatted}</p>`;
      }
    }
  }
  if (inList) html += "</ul>";
  return html || escaped;
}

async function apiJson(url, options = {}) {
  const res = await fetch(url, {
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.error || `Request failed (${res.status})`);
  }
  return data;
}

function updateStats(stats) {
  if (!stats) return;
  els.statReviews.textContent = stats.total_reviews ?? 0;
  els.statBrands.textContent = stats.total_brands ?? 0;
  els.statAvgRating.textContent = Number(stats.avg_rating || 0).toFixed(1);
}

function renderAuthArea() {
  if (state.user) {
    els.authArea.innerHTML = `
      <span class="user-chip">Hi, ${escapeHtml(state.user.display_name)}</span>
      <button class="btn btn-ghost" id="logoutBtn" type="button">Sign Out</button>
    `;
    document.getElementById("logoutBtn").addEventListener("click", logoutUser);
  } else {
    els.authArea.innerHTML = `
      <button class="btn btn-ghost" id="openAuthBtn" type="button">Sign In</button>
    `;
    document.getElementById("openAuthBtn").addEventListener("click", () => openModal("authModal"));
  }
}

async function logoutUser() {
  await apiJson("/api/auth/logout", { method: "POST" });
  state.user = null;
  renderAuthArea();
  renderReviews();
}

function openModal(id) {
  document.getElementById(id).classList.remove("hidden");
}

function closeModal(id) {
  document.getElementById(id).classList.add("hidden");
}

function setStarPicker(value) {
  const rating = Number(value) || 5;
  document.getElementById("formRating").value = String(rating);
  document.querySelectorAll("#starPicker .star-btn").forEach((btn) => {
    btn.classList.toggle("active", Number(btn.dataset.value) <= rating);
  });
}

function openWriteModal(review = null) {
  els.reviewFormError.classList.add("hidden");
  const authorWrapper = document.getElementById("authorNameWrapper");

  if (review) {
    els.writeModalTitle.textContent = "Edit Your Cosmetic Review";
    document.getElementById("saveReviewBtn").textContent = "Save Changes";
    document.getElementById("editingReviewId").value = review.id;
    document.getElementById("formProductName").value = review.product_name;
    document.getElementById("formBrand").value = review.brand;
    document.getElementById("formCategory").value = review.category;
    document.getElementById("formSkinType").value = review.skin_type;
    document.getElementById("formPricePaid").value = review.price_paid || "";
    document.getElementById("formTitle").value = review.title;
    document.getElementById("formContent").value = review.content;
    document.getElementById("formPros").value = review.pros || "";
    document.getElementById("formCons").value = review.cons || "";
    document.getElementById("formImageUrl").value = review.image_url || "";
    document.getElementById("formRepurchase").checked = Boolean(review.would_repurchase);
    setStarPicker(review.rating);
    authorWrapper.classList.add("hidden");
  } else {
    els.writeModalTitle.textContent = "Write Your Cosmetic Review";
    document.getElementById("saveReviewBtn").textContent = "Publish Review";
    els.reviewForm.reset();
    document.getElementById("editingReviewId").value = "";
    document.getElementById("formRepurchase").checked = true;
    setStarPicker(5);
    if (state.user) {
      document.getElementById("formSkinType").value = state.user.skin_type || "All";
      authorWrapper.classList.add("hidden");
    } else {
      authorWrapper.classList.remove("hidden");
    }
  }
  openModal("writeModal");
}

async function loadReviews() {
  const params = new URLSearchParams({
    search: state.search,
    category: state.category,
    skin_type: state.skinType,
    sort: state.sort,
  });
  const data = await apiJson(`/api/reviews?${params.toString()}`);
  state.reviews = data.reviews || [];
  updateStats(data.stats);
  renderReviews();
}

function renderReviews() {
  const count = state.reviews.length;
  els.reviewsStatus.textContent = `Showing ${count} ${count === 1 ? "review" : "reviews"}${
    state.category !== "All" ? ` in ${state.category}` : ""
  }`;

  if (!count) {
    els.reviewsGrid.innerHTML = `
      <div class="empty-state">
        <h3>No matching cosmetic reviews yet</h3>
        <p>Try clearing your filters, write the first review for this product, or ask CosBot AI!</p>
      </div>
    `;
    return;
  }

  els.reviewsGrid.innerHTML = state.reviews
    .map((rev) => {
      const voted = state.votedIds.has(rev.id);
      const imageHtml = reviewPhoto(rev);
      const repurchaseBadge = rev.would_repurchase
        ? `<span class="meta-badge repurchase-yes">Would Repurchase</span>`
        : `<span class="meta-badge repurchase-no">Would Not Repurchase</span>`;
      const priceBadge = rev.price_paid
        ? `<span class="meta-badge">${escapeHtml(rev.price_paid)}</span>`
        : "";

      return `
        <article class="review-card">
          ${imageHtml}
          <div class="card-top">
            <span class="category-tag">${escapeHtml(rev.category)}</span>
            <span class="stars" aria-label="${rev.rating} out of 5 stars">${renderStars(
        rev.rating
      )}</span>
          </div>
          <div>
            <div class="product-meta">${escapeHtml(rev.brand)}</div>
            <h2 class="product-title" data-open-review="${rev.id}">${escapeHtml(
        rev.product_name
      )}</h2>
          </div>
          <p class="review-headline">"${escapeHtml(rev.title)}"</p>
          <p class="review-excerpt">${escapeHtml(rev.content)}</p>
          <div class="badge-row">
            <span class="meta-badge">${escapeHtml(rev.skin_type)} Skin/Hair</span>
            ${repurchaseBadge}
            ${priceBadge}
          </div>
          <div class="card-footer">
            <span class="author-info">By <strong>${escapeHtml(rev.author_name)}</strong></span>
            <div class="card-actions">
              <button class="mini-btn ${voted ? "voted" : ""}" data-helpful="${
        rev.id
      }" type="button">&#128077; ${rev.helpful_count}</button>
              <button class="mini-btn" data-open-review="${rev.id}" type="button">&#128172; ${
        rev.comment_count || 0
      }</button>
              <button class="mini-btn" data-ask-product="${escapeHtml(
                `${rev.brand} ${rev.product_name}`
              )}" type="button">Ask AI</button>
            </div>
          </div>
        </article>
      `;
    })
    .join("");
  attachReviewPhotoFallbacks(els.reviewsGrid);
}

async function openReviewDetail(reviewId) {
  const { review } = await apiJson(`/api/reviews/${reviewId}`);
  const isOwner = state.user && review.user_id === state.user.id;
  const voted = state.votedIds.has(review.id);
  const fullProduct = `${review.brand} ${review.product_name}`;
  const productPhoto = reviewPhoto(review);

  els.detailContent.innerHTML = `
    <div class="card-top" style="margin-bottom:10px;">
      <span class="category-tag">${escapeHtml(review.category)}</span>
      <span class="stars">${renderStars(review.rating)}</span>
    </div>
    <div class="product-meta">${escapeHtml(review.brand)}</div>
    <h2 style="font-size:2rem;margin-bottom:6px;">${escapeHtml(review.product_name)}</h2>
    <p class="review-headline" style="font-size:1.05rem;">"${escapeHtml(review.title)}"</p>
    <p class="author-info" style="margin:6px 0 12px;">
      Reviewed by <strong>${escapeHtml(review.author_name)}</strong> &bull;
      ${escapeHtml(review.skin_type)} Skin/Hair
      ${review.price_paid ? `&bull; Paid ${escapeHtml(review.price_paid)}` : ""}
    </p>
    ${productPhoto}
    <div class="detail-body">${escapeHtml(review.content)}</div>
    <div class="pros-cons-grid">
      <div class="pros-box">
        <strong>Pros</strong>
        <p style="margin:6px 0 0;">${escapeHtml(review.pros || "Not specified")}</p>
      </div>
      <div class="cons-box">
        <strong>Cons</strong>
        <p style="margin:6px 0 0;">${escapeHtml(review.cons || "Not specified")}</p>
      </div>
    </div>
    <div style="display:flex;gap:10px;flex-wrap:wrap;align-items:center;">
      <button class="btn btn-outline" id="detailHelpfulBtn" type="button">
        ${voted ? "Helpful &#10003;" : "Mark Helpful"} (${review.helpful_count})
      </button>
      <button class="btn btn-secondary" id="detailAskAiBtn" type="button">
        &#10024; Ask CosBot About This Product
      </button>
      ${
        isOwner
          ? `<button class="btn btn-outline" id="detailEditBtn" type="button">Edit</button>
             <button class="btn btn-danger" id="detailDeleteBtn" type="button">Delete</button>`
          : ""
      }
    </div>

    <div class="comments-section">
      <h3 style="font-size:1.35rem;margin-bottom:10px;">Reader Comments (${
        review.comments.length
      })</h3>
      <div id="commentsList">
        ${
          review.comments.length
            ? review.comments
                .map(
                  (c) => `
                <div class="comment-item">
                  <div class="comment-head">
                    <strong>${escapeHtml(c.author_name)}</strong>
                    <span>${escapeHtml(c.created_at)}</span>
                  </div>
                  <div>${escapeHtml(c.body)}</div>
                </div>
              `
                )
                .join("")
            : `<p style="color:var(--muted);font-size:0.86rem;">No comments yet. Share your thoughts below!</p>`
        }
      </div>
      <form id="commentForm" class="stack-form" style="margin-top:12px;">
        ${
          state.user
            ? ""
            : `<input type="text" id="commentAuthorInput" placeholder="Your name (optional)" />`
        }
        <textarea id="commentBodyInput" rows="2" required placeholder="Add a comment or ask the reviewer a question..."></textarea>
        <button type="submit" class="btn btn-primary" style="align-self:flex-start;">Post Comment</button>
      </form>
    </div>
  `;

  attachReviewPhotoFallbacks(els.detailContent);

  document.getElementById("detailHelpfulBtn").addEventListener("click", async () => {
    await toggleHelpfulVote(review.id);
    await openReviewDetail(review.id);
  });

  document.getElementById("detailAskAiBtn").addEventListener("click", () => {
    closeModal("detailModal");
    openChatDrawer(fullProduct, `What do reviewers say about ${fullProduct}?`);
  });

  if (isOwner) {
    document.getElementById("detailEditBtn").addEventListener("click", () => {
      closeModal("detailModal");
      openWriteModal(review);
    });
    document.getElementById("detailDeleteBtn").addEventListener("click", async () => {
      if (!confirm("Delete this review permanently?")) return;
      await apiJson(`/api/reviews/${review.id}`, { method: "DELETE" });
      closeModal("detailModal");
      await loadReviews();
    });
  }

  document.getElementById("commentForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const body = document.getElementById("commentBodyInput").value.trim();
    const authorEl = document.getElementById("commentAuthorInput");
    const authorName = authorEl ? authorEl.value.trim() : "";
    if (!body) return;
    await apiJson(`/api/reviews/${review.id}/comments`, {
      method: "POST",
      body: JSON.stringify({ body, author_name: authorName }),
    });
    await loadReviews();
    await openReviewDetail(review.id);
  });

  openModal("detailModal");
}

async function toggleHelpfulVote(reviewId) {
  const res = await apiJson(`/api/reviews/${reviewId}/helpful`, { method: "POST" });
  if (res.voted) state.votedIds.add(reviewId);
  else state.votedIds.delete(reviewId);
  sessionStorage.setItem("cosblogs_voted", JSON.stringify([...state.votedIds]));
  await loadReviews();
}

function appendChatMessage(role, content, sources = []) {
  const row = document.createElement("div");
  row.className = `msg-row ${role}`;
  if (role === "assistant") {
    const avatar = document.createElement("span");
    avatar.className = "chat-avatar";
    avatar.setAttribute("aria-hidden", "true");
    avatar.textContent = "✦";
    row.appendChild(avatar);
  }

  const bubble = document.createElement("div");
  bubble.className = `msg ${role}`;
  bubble.innerHTML =
    role === "assistant" ? formatSimpleMarkdown(content) : escapeHtml(content);

  if (role === "assistant" && sources.length) {
    const srcWrap = document.createElement("div");
    srcWrap.className = "msg-sources";
    sources.slice(0, 4).forEach((s) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "source-chip";
      btn.textContent = `${s.brand} ${s.product_name} (${s.rating}/5)`;
      btn.addEventListener("click", () => openReviewDetail(s.id));
      srcWrap.appendChild(btn);
    });
    bubble.appendChild(srcWrap);
  }

  row.appendChild(bubble);
  els.chatMessages.appendChild(row);
  els.chatMessages.scrollTop = els.chatMessages.scrollHeight;
  return row;
}

function initChatWelcome() {
  els.chatMessages.innerHTML = "";
  appendChatMessage(
    "assistant",
    "Hi! I'm **CosBot**, your Cos Blogs beauty and skincare assistant. Ask about routines, ingredients, skin types, or product reviews."
  );
}

function restoreChatMessages() {
  initChatWelcome();
  state.chatHistory.forEach((item) => appendChatMessage(item.role, item.content));
}

function updateChatStatusBadge() {
  const ready = state.openrouterConfigured;
  els.openrouterStatusBadge.textContent = ready ? "OpenRouter Ready" : "Server Setup Needed";
  els.openrouterStatusBadge.className = `chat-badge ${ready ? "ready" : "missing"}`;
  if (!ready) {
    els.chatSettingsPanel.classList.remove("hidden");
  }
}

function openChatDrawer(productHint = "", prefillQuestion = "") {
  els.chatDrawer.classList.remove("hidden");
  els.chatFab.classList.add("hidden");

  if (productHint) {
    state.productHint = productHint;
    els.chatProductHintLabel.textContent = productHint;
    els.chatProductContext.classList.remove("hidden");
  }
  if (prefillQuestion) {
    els.chatInput.value = prefillQuestion;
  }
  updateChatStatusBadge();
  els.chatInput.focus();
}

function closeChatDrawer() {
  els.chatDrawer.classList.add("hidden");
  els.chatFab.classList.remove("hidden");
}

async function sendChatMessage(questionText) {
  const question = questionText.trim();
  if (!question) return;

  appendChatMessage("user", question);
  els.chatInput.value = "";
  els.chatSendBtn.disabled = true;
  const thinkingEl = appendChatMessage("assistant", "Checking relevant Cos Blogs reviews...");

  try {
    const res = await apiJson("/api/chat", {
      method: "POST",
      body: JSON.stringify({
        question,
        history: state.chatHistory,
        product_hint: state.productHint,
        model: els.chatModelSelect.value,
      }),
    });
    thinkingEl.remove();
    appendChatMessage("assistant", res.answer, res.sources || []);
    state.chatHistory.push({ role: "user", content: question });
    state.chatHistory.push({ role: "assistant", content: res.answer });
    state.chatHistory = state.chatHistory.slice(-20);
    saveChatHistory();
  } catch (err) {
    thinkingEl.remove();
    appendChatMessage("assistant", `**Error:** ${err.message}`);
  } finally {
    els.chatSendBtn.disabled = false;
  }
}

function bindEvents() {
  document.querySelectorAll("[data-close]").forEach((btn) => {
    btn.addEventListener("click", () => closeModal(btn.dataset.close));
  });

  document.querySelectorAll(".modal-backdrop").forEach((backdrop) => {
    backdrop.addEventListener("click", (e) => {
      if (e.target === backdrop) backdrop.classList.add("hidden");
    });
  });

  document.getElementById("openWriteBtn").addEventListener("click", () => openWriteModal());
  document.getElementById("heroWriteBtn").addEventListener("click", () => openWriteModal());
  document.getElementById("openChatBtn").addEventListener("click", () => openChatDrawer());
  document.getElementById("heroChatBtn").addEventListener("click", () => openChatDrawer());
  document.getElementById("openWriteBtnAbout").addEventListener("click", () => openWriteModal());
  els.chatFab.addEventListener("click", () => openChatDrawer());
  document.getElementById("closeChatBtn").addEventListener("click", closeChatDrawer);

  document.querySelectorAll("[data-browse-category]").forEach((card) => {
    card.addEventListener("click", () => {
      const category = card.dataset.browseCategory;
      const categoryPill = [...els.categoryPills.querySelectorAll(".pill")].find(
        (pill) => pill.dataset.category === category
      );
      if (categoryPill) categoryPill.click();
      document.getElementById("products").scrollIntoView({ behavior: "smooth" });
    });
  });

  document.querySelectorAll("#discoveryCategories [data-category]").forEach((card) => {
    card.addEventListener("click", () => {
      const category = card.dataset.category;
      const categoryPill = [...els.categoryPills.querySelectorAll(".pill")].find(
        (pill) => pill.dataset.category === category
      );
      if (categoryPill) categoryPill.click();
      document.getElementById("products").scrollIntoView({ behavior: "smooth" });
    });
  });

  document.querySelectorAll(".journal-chat-link").forEach((button) => {
    button.addEventListener("click", () => {
      openChatDrawer("", button.dataset.question);
    });
  });

  document.getElementById("aboutChatBtn")?.addEventListener("click", () => {
    openChatDrawer();
  });

  document.querySelectorAll("[data-chat-question]").forEach((button) => {
    button.addEventListener("click", () => {
      openChatDrawer("", button.dataset.chatQuestion);
    });
  });

  document.getElementById("toggleSettingsBtn").addEventListener("click", () => {
    els.chatSettingsPanel.classList.toggle("hidden");
  });

  document.getElementById("clearChatBtn").addEventListener("click", () => {
    state.chatHistory = [];
    sessionStorage.removeItem("cosblogs_chat_history");
    initChatWelcome();
  });

  document.getElementById("clearProductHintBtn").addEventListener("click", () => {
    state.productHint = "";
    els.chatProductContext.classList.add("hidden");
  });

  let searchTimer = null;
  els.searchInput.addEventListener("input", () => {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(() => {
      state.search = els.searchInput.value.trim();
      loadReviews();
    }, 220);
  });

  els.categoryPills.addEventListener("click", (e) => {
    const pill = e.target.closest(".pill");
    if (!pill) return;
    document.querySelectorAll("#categoryPills .pill").forEach((p) => p.classList.remove("active"));
    pill.classList.add("active");
    state.category = pill.dataset.category;
    loadReviews();
  });

  els.skinFilter.addEventListener("change", () => {
    state.skinType = els.skinFilter.value;
    loadReviews();
  });

  els.sortFilter.addEventListener("change", () => {
    state.sort = els.sortFilter.value;
    loadReviews();
  });

  document.querySelectorAll("#starPicker .star-btn").forEach((btn) => {
    btn.addEventListener("click", () => setStarPicker(btn.dataset.value));
  });

  els.reviewsGrid.addEventListener("click", (e) => {
    const openTarget = e.target.closest("[data-open-review]");
    if (openTarget) {
      openReviewDetail(Number(openTarget.dataset.openReview));
      return;
    }
    const helpfulTarget = e.target.closest("[data-helpful]");
    if (helpfulTarget) {
      toggleHelpfulVote(Number(helpfulTarget.dataset.helpful));
      return;
    }
    const askTarget = e.target.closest("[data-ask-product]");
    if (askTarget) {
      const prod = askTarget.dataset.askProduct;
      openChatDrawer(prod, `Should I buy ${prod}? What are the pros and cons?`);
    }
  });

  els.reviewForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    els.reviewFormError.classList.add("hidden");
    const editId = document.getElementById("editingReviewId").value;

    const payload = {
      product_name: document.getElementById("formProductName").value,
      brand: document.getElementById("formBrand").value,
      category: document.getElementById("formCategory").value,
      skin_type: document.getElementById("formSkinType").value,
      price_paid: document.getElementById("formPricePaid").value,
      rating: Number(document.getElementById("formRating").value),
      would_repurchase: document.getElementById("formRepurchase").checked,
      title: document.getElementById("formTitle").value,
      content: document.getElementById("formContent").value,
      pros: document.getElementById("formPros").value,
      cons: document.getElementById("formCons").value,
      author_name: document.getElementById("formAuthorName").value,
      image_url: document.getElementById("formImageUrl").value,
    };

    try {
      if (editId) {
        await apiJson(`/api/reviews/${editId}`, {
          method: "PUT",
          body: JSON.stringify(payload),
        });
      } else {
        await apiJson("/api/reviews", {
          method: "POST",
          body: JSON.stringify(payload),
        });
      }
      closeModal("writeModal");
      await loadReviews();
    } catch (err) {
      els.reviewFormError.textContent = err.message;
      els.reviewFormError.classList.remove("hidden");
    }
  });

  document.querySelectorAll(".auth-tab").forEach((tab) => {
    tab.addEventListener("click", () => {
      document.querySelectorAll(".auth-tab").forEach((t) => t.classList.remove("active"));
      tab.classList.add("active");
      state.authMode = tab.dataset.mode;
      const isReg = state.authMode === "register";
      document.getElementById("authDisplayWrap").classList.toggle("hidden", !isReg);
      document.getElementById("authSkinWrap").classList.toggle("hidden", !isReg);
      document.getElementById("authSubmitBtn").textContent = isReg
        ? "Create Account"
        : "Sign In";
      els.authFormError.classList.add("hidden");
    });
  });

  els.authForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    els.authFormError.classList.add("hidden");
    const endpoint = state.authMode === "register" ? "/api/auth/register" : "/api/auth/login";
    const payload = {
      username: document.getElementById("authUsername").value,
      password: document.getElementById("authPassword").value,
      display_name: document.getElementById("authDisplayName").value,
      skin_type: document.getElementById("authSkinType").value,
    };
    try {
      const data = await apiJson(endpoint, {
        method: "POST",
        body: JSON.stringify(payload),
      });
      state.user = data.user;
      renderAuthArea();
      closeModal("authModal");
      els.authForm.reset();
    } catch (err) {
      els.authFormError.textContent = err.message;
      els.authFormError.classList.remove("hidden");
    }
  });

  els.chatForm.addEventListener("submit", (e) => {
    e.preventDefault();
    sendChatMessage(els.chatInput.value);
  });

  document.getElementById("chatSuggestions").addEventListener("click", (e) => {
    const chip = e.target.closest(".suggestion-chip");
    if (!chip) return;
    sendChatMessage(chip.textContent);
  });
}

async function bootstrap() {
  bindEvents();
  sessionStorage.removeItem("cosblogs_or_key");
  restoreChatMessages();

  const [health, me] = await Promise.all([apiJson("/api/health"), apiJson("/api/auth/me")]);
  state.user = me.user;
  state.openrouterConfigured = Boolean(health.openrouter_configured);
  state.models = health.models || [];

  els.chatModelSelect.innerHTML = state.models
    .map(
      (m) =>
        `<option value="${escapeHtml(m.id)}" ${
          m.id === health.default_model ? "selected" : ""
        }>${escapeHtml(m.label)}</option>`
    )
    .join("");

  renderAuthArea();
  updateChatStatusBadge();
  await loadReviews();

  const query = new URLSearchParams(window.location.search);
  const reviewBrand = query.get("review_brand");
  const reviewProduct = query.get("review_product");
  if (reviewBrand || reviewProduct) {
    openWriteModal();
    document.getElementById("formBrand").value = reviewBrand || "";
    document.getElementById("formProductName").value = reviewProduct || "";
  }
  const askBrand = query.get("ask_brand");
  const askProduct = query.get("ask_product");
  if (askBrand || askProduct) {
    const productHint = `${askBrand || ""} ${askProduct || ""}`.trim();
    openChatDrawer(productHint, `What should I know about ${productHint}, and what do Cos Blogs reviewers say?`);
  } else if (query.get("open_cosbot") === "1") {
    openChatDrawer();
  }
}

bootstrap().catch((err) => {
  console.error(err);
  els.reviewsStatus.textContent = `Could not load Cos Blogs: ${err.message}`;
});
