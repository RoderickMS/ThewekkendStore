(function () {
  "use strict";

  const body = document.body;
  const overlay = document.querySelector("[data-overlay]");
  const panels = {
    menu: document.querySelector("[data-panel='menu']"),
    search: document.querySelector("[data-panel='search']"),
  };

  function anyPanelOpen() {
    return Object.values(panels).some((panel) => panel && panel.classList.contains("open"));
  }

  function setBodyScrollLock() {
    body.style.overflow = anyPanelOpen() ? "hidden" : "";
    if (overlay) overlay.classList.toggle("visible", anyPanelOpen());
  }

  function openPanel(name) {
    Object.entries(panels).forEach(([key, panel]) => {
      if (!panel) return;
      panel.classList.toggle("open", key === name);
      panel.setAttribute("aria-hidden", key === name ? "false" : "true");
    });
    setBodyScrollLock();
    if (name === "search") {
      const input = panels.search && panels.search.querySelector("input");
      if (input) input.focus();
    }
  }

  function closeAllPanels() {
    Object.values(panels).forEach((panel) => {
      if (!panel) return;
      panel.classList.remove("open");
      panel.setAttribute("aria-hidden", "true");
    });
    setBodyScrollLock();
  }

  document.querySelectorAll("[data-open-panel]").forEach((trigger) => {
    trigger.addEventListener("click", () => openPanel(trigger.dataset.openPanel));
  });

  document.querySelectorAll("[data-close-panel]").forEach((trigger) => {
    trigger.addEventListener("click", closeAllPanels);
  });

  if (overlay) overlay.addEventListener("click", closeAllPanels);

  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") closeAllPanels();
  });

  const accountMenu = document.querySelector("[data-account-menu]");
  const accountToggle = accountMenu && accountMenu.querySelector("[data-account-toggle]");
  function closeAccountMenu() {
    if (!accountMenu || !accountToggle) return;
    accountMenu.classList.remove("open");
    accountToggle.setAttribute("aria-expanded", "false");
  }
  if (accountMenu && accountToggle) {
    accountToggle.addEventListener("click", (event) => {
      event.stopPropagation();
      const open = !accountMenu.classList.contains("open");
      accountMenu.classList.toggle("open", open);
      accountToggle.setAttribute("aria-expanded", open ? "true" : "false");
    });
    document.addEventListener("click", (event) => {
      if (!accountMenu.contains(event.target)) closeAccountMenu();
    });
    document.addEventListener("keydown", (event) => {
      if (event.key === "Escape") closeAccountMenu();
    });
  }

  // Rail de productos (scroll horizontal con flechas)
  document.querySelectorAll("[data-rail]").forEach((rail) => {
    const id = rail.dataset.rail;
    document.querySelectorAll(`[data-rail-prev='${id}']`).forEach((btn) =>
      btn.addEventListener("click", () => rail.scrollBy({ left: -rail.clientWidth * 0.75, behavior: "smooth" }))
    );
    document.querySelectorAll(`[data-rail-next='${id}']`).forEach((btn) =>
      btn.addEventListener("click", () => rail.scrollBy({ left: rail.clientWidth * 0.75, behavior: "smooth" }))
    );
  });

  // Búsqueda (M10): sugerencias en el panel. Sin JS el formulario sigue
  // funcionando con un GET normal a catalog:search.
  const searchInput = document.querySelector("[data-search-input]");
  const suggestionsBox = document.querySelector("[data-search-suggestions]");

  if (searchInput && suggestionsBox) {
    const MIN_LENGTH = 2;
    const DEBOUNCE_MS = 250;
    let timer = null;
    let controller = null;

    function showMessage(text) {
      const p = document.createElement("p");
      p.textContent = text;
      suggestionsBox.replaceChildren(p);
    }

    function renderSuggestions(results, query) {
      if (!results.length) {
        showMessage(`No encontramos resultados para “${query}”.`);
        return;
      }
      const list = document.createElement("ul");
      list.className = "search-suggestion-list";
      results.forEach((item) => {
        const li = document.createElement("li");
        const link = document.createElement("a");
        link.className = "search-suggestion";
        link.href = item.url;
        if (item.image) {
          const img = document.createElement("img");
          img.src = item.image;
          img.alt = "";
          link.appendChild(img);
        }
        const text = document.createElement("span");
        text.className = "search-suggestion-text";
        const name = document.createElement("strong");
        name.textContent = item.name.toLowerCase();
        const meta = document.createElement("small");
        meta.textContent = `${item.category.toLowerCase()} · $${item.price}`;
        text.append(name, meta);
        link.appendChild(text);
        li.appendChild(link);
        list.appendChild(li);
      });
      const all = document.createElement("a");
      all.className = "search-view-all";
      all.href = `${searchInput.form.action}?q=${encodeURIComponent(query)}`;
      all.textContent = "ver todos los resultados";
      suggestionsBox.replaceChildren(list, all);
    }

    async function fetchSuggestions(query) {
      if (controller) controller.abort();
      controller = new AbortController();
      try {
        const response = await fetch(
          `${searchInput.dataset.suggestUrl}?q=${encodeURIComponent(query)}`,
          { signal: controller.signal, headers: { "X-Requested-With": "XMLHttpRequest" } }
        );
        if (!response.ok) return;
        const data = await response.json();
        renderSuggestions(data.results, query);
      } catch (error) {
        if (error.name !== "AbortError") suggestionsBox.replaceChildren();
      }
    }

    searchInput.addEventListener("input", () => {
      clearTimeout(timer);
      const query = searchInput.value.trim();
      if (query.length < MIN_LENGTH) {
        if (controller) controller.abort();
        suggestionsBox.replaceChildren();
        return;
      }
      timer = setTimeout(() => fetchSuggestions(query), DEBOUNCE_MS);
    });
  }

  // Selector de variante en la vista de producto (M11): actualiza precio,
  // stock, imagen, descripción y el formulario del carrito (variant_id,
  // cantidad máxima y botón). Es solo UI: la validación real de stock
  // ocurre en el servidor (carrito).
  const variantButtons = document.querySelectorAll("[data-variant-select]");
  const priceTarget = document.querySelector("[data-variant-price]");
  const stockTarget = document.querySelector("[data-variant-stock]");
  const imageTarget = document.querySelector("[data-variant-image]");
  const descriptionTarget = document.querySelector("[data-variant-description]");
  const variantIdInput = document.querySelector("[data-variant-id-input]");
  const quantityInput = document.querySelector("[data-quantity-input]");
  const addButton = document.querySelector("[data-add-button]");

  function clampQuantity() {
    if (!quantityInput || quantityInput.disabled) return;
    const max = parseInt(quantityInput.max, 10) || 1;
    const current = parseInt(quantityInput.value, 10);
    quantityInput.value = Number.isNaN(current) ? 1 : Math.min(Math.max(current, 1), max);
  }

  function syncAddForm(button) {
    const inStock = button.dataset.inStock === "true";
    const maxQty = parseInt(button.dataset.maxQty, 10) || 0;
    if (variantIdInput) variantIdInput.value = button.dataset.variantId;
    if (quantityInput) {
      quantityInput.disabled = !inStock;
      quantityInput.max = inStock ? maxQty : 1;
      clampQuantity();
    }
    if (addButton) {
      const cartReady = addButton.dataset.cartReady === "true";
      addButton.disabled = !inStock || !cartReady;
      addButton.textContent = inStock ? "añadir al carrito" : "agotado";
    }
  }

  if (quantityInput) quantityInput.addEventListener("change", clampQuantity);

  variantButtons.forEach((button) => {
    button.addEventListener("click", () => {
      variantButtons.forEach((btn) => {
        btn.classList.remove("active");
        btn.setAttribute("aria-pressed", "false");
      });
      button.classList.add("active");
      button.setAttribute("aria-pressed", "true");

      if (priceTarget && button.dataset.price) {
        priceTarget.textContent = `$${button.dataset.price}`;
      }
      if (stockTarget && button.dataset.stockLabel) {
        stockTarget.textContent = button.dataset.stockLabel;
        stockTarget.classList.remove("ok", "low", "out");
        stockTarget.classList.add(button.dataset.stockClass || "ok");
      }
      if (imageTarget) {
        imageTarget.src = button.dataset.image || imageTarget.dataset.fallbackSrc;
      }
      if (descriptionTarget && button.dataset.description) {
        descriptionTarget.textContent = button.dataset.description;
      }
      syncAddForm(button);
    });
  });

  // Filtro por categoría (Etapa 2): con JS se aplica al marcar una casilla;
  // sin JS el formulario funciona igual con el botón "aplicar".
  // S01 (Etapa 4): el orden también se aplica al cambiar; el rango de precio
  // se aplica con "aplicar" o Enter (para no recargar en cada tecla).
  document.querySelectorAll("[data-filter-form]").forEach((form) => {
    const apply = form.querySelector("[data-filter-apply]");
    if (apply) apply.hidden = true;
    form.addEventListener("change", (event) => {
      const target = event.target;
      if (target && (target.matches("input[type='checkbox']") || target.matches("[data-filter-autosubmit]"))) {
        form.submit();
      }
    });
    // Página nueva al cambiar filtros: no se arrastra ?page=.
    form.addEventListener("submit", () => {
      form.querySelectorAll("input[type='number']").forEach((input) => {
        if (!input.value) input.disabled = true; // URL más limpia
      });
    });
  });

  // Cuenta regresiva de reservas de stock / ventana de pago (Etapa 3). Es solo
  // informativa: el servidor es quien decide si una reserva sigue vigente.
  const countdowns = Array.from(document.querySelectorAll("[data-countdown]"));
  if (countdowns.length) {
    const pad = (n) => String(n).padStart(2, "0");
    const tick = () => {
      const now = Date.now();
      countdowns.forEach((el) => {
        const end = Date.parse(el.dataset.countdown);
        if (Number.isNaN(end)) return;
        const left = Math.max(0, Math.round((end - now) / 1000));
        if (left === 0) {
          el.textContent = el.dataset.expiredText || "vencido";
          return;
        }
        const h = Math.floor(left / 3600);
        const m = Math.floor((left % 3600) / 60);
        el.textContent = h ? `${h}:${pad(m)}:${pad(left % 60)}` : `${pad(m)}:${pad(left % 60)}`;
      });
    };
    tick();
    setInterval(tick, 1000);
  }

  // Etapa 5: resumen del checkout en vivo (envío por zona + empaque de regalo).
  // Solo actualiza lo que se ve: el total real lo recalcula el servidor.
  const summary = document.querySelector("[data-checkout-summary]");
  if (summary) {
    const money = (value) => {
      const [int, dec] = Math.abs(value).toFixed(2).split(".");
      return "$" + int.replace(/\B(?=(\d{3})+(?!\d))/g, ".") + "," + dec;
    };
    const merchandise = parseFloat(summary.dataset.merchandise) || 0;
    const message = document.querySelector("[data-gift-message]");
    const counter = document.querySelector("[data-gift-message-count]");
    const hint = document.querySelector("[data-gift-message-hint]");
    const set = (selector, text) => summary.querySelectorAll(selector).forEach((el) => { el.textContent = text; });

    const refresh = () => {
      const zone = document.querySelector("input[name='shipping_zone']:checked");
      const wrap = document.querySelector("input[name='gift_wrap']:checked");
      let shipping = 0;
      if (zone) {
        const freeOver = parseFloat(zone.dataset.freeOver);
        shipping = !Number.isNaN(freeOver) && merchandise >= freeOver ? 0 : parseFloat(zone.dataset.rate) || 0;
        set("[data-sum-shipping]", shipping ? money(shipping) : "gratis");
        set("[data-sum-zone-name]", `(${zone.dataset.name})`);
      }
      const gift = wrap && wrap.value ? parseFloat(wrap.dataset.price) || 0 : 0;
      summary.querySelectorAll("[data-sum-gift-row]").forEach((el) => { el.hidden = !(wrap && wrap.value); });
      if (wrap && wrap.value) {
        set("[data-sum-gift]", money(gift));
        set("[data-sum-gift-name]", `(${wrap.dataset.name})`);
      }
      set("[data-sum-total]", money(merchandise + shipping + gift));

      if (message) {
        const allows = Boolean(wrap && wrap.value && wrap.dataset.allowsMessage === "true");
        message.disabled = !allows;
        if (hint) {
          hint.textContent = !(wrap && wrap.value)
            ? "Elige un empaque para escribir un mensaje."
            : allows ? "Se imprimirá en una tarjeta dentro del empaque." : "Este empaque no incluye tarjeta.";
        }
      }
    };

    document.querySelectorAll("input[name='shipping_zone'], input[name='gift_wrap']").forEach((input) => {
      input.addEventListener("change", refresh);
    });
    if (message && counter) {
      const count = () => { counter.textContent = message.value.length; };
      message.addEventListener("input", count);
      count();
    }
    refresh();
  }

  // Extra: copiar el código de un cupón guardado («mis cupones»).
  document.querySelectorAll("[data-copy]").forEach((button) => {
    button.addEventListener("click", async () => {
      const label = button.querySelector("[data-copy-label]");
      try {
        await navigator.clipboard.writeText(button.dataset.copy);
        if (label) label.textContent = "¡copiado!";
      } catch (error) {
        if (label) label.textContent = "selecciónalo y copia";
      }
      if (label) setTimeout(() => { label.textContent = "copiar"; }, 1800);
    });
  });

  // Etapa 5: filas dinámicas de los formsets del panel (guías de tallas).
  document.querySelectorAll("[data-formset]").forEach((formset) => {
    const prefix = formset.dataset.formset;
    const total = formset.querySelector(`input[name='${prefix}-TOTAL_FORMS']`);
    const template = formset.querySelector("template[data-formset-empty]");
    const body = formset.querySelector("[data-formset-body]");
    const add = formset.querySelector("[data-formset-add]");
    if (!total || !template || !body || !add) return;
    add.addEventListener("click", () => {
      const index = parseInt(total.value, 10) || 0;
      const html = template.innerHTML.replace(/__prefix__/g, String(index));
      body.insertAdjacentHTML("beforeend", html);
      total.value = String(index + 1);
      const first = body.lastElementChild && body.lastElementChild.querySelector("input:not([type='hidden'])");
      if (first) first.focus();
    });
  });
})();
