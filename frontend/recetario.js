const API_BASE_URL = window.ANA_API_URL || "http://localhost:8000";
const ITEMS_PER_PAGE = 12;

const RECIPE_PROMPTS = {
  es: (dish) => `Dame la receta completa de ${dish}, por favor.`,
  en: (dish) => `Could you give me the full recipe for ${dish}, please?`,
  fr: (dish) => `Pourriez-vous me donner la recette complète de ${dish}, s'il vous plaît ?`,
  de: (dish) => `Könnten Sie mir bitte das vollständige Rezept für ${dish} geben?`,
  it: (dish) => `Potresti darmi la ricetta completa di ${dish}, per favore?`,
  pt: (dish) => `Poderia me dar a receita completa de ${dish}, por favor?`,
  nl: (dish) => `Kunt u mij alstublieft het volledige recept voor ${dish} geven?`,
  sv: (dish) => `Skulle du kunna ge mig hela receptet för ${dish}, tack?`,
  zh: (dish) => `请给我${dish}的完整食谱。`,
  ja: (dish) => `${dish}の詳しいレシピを教えてください。`,
  pl: (dish) => `Czy mógłbyś podać mi pełny przepis na ${dish}, proszę?`
};

function getUserLang() {
  const stored = localStorage.getItem("user_lang");
  if (stored && RECIPE_PROMPTS[stored]) return stored;
  const browserLang = (navigator.language || "es").slice(0, 2).toLowerCase();
  return RECIPE_PROMPTS[browserLang] ? browserLang : "es";
}

function setLang(lang) {
  if (!RECIPE_PROMPTS[lang]) return;
  localStorage.setItem("user_lang", lang);
  refreshLangSelector();
}

function refreshLangSelector() {
  const select = document.getElementById("lang-select");
  if (select) {
    select.value = getUserLang();
  }
}

function askForRecipe(dishNameEs) {
  const lang = getUserLang();
  const question = RECIPE_PROMPTS[lang](dishNameEs);
  window.location.href = `index.html?pregunta=${encodeURIComponent(question)}`;
}

window.setLang = setLang;
window.askForRecipe = askForRecipe;

document.addEventListener("DOMContentLoaded", async () => {
  refreshLangSelector();

  const searchInput = document.getElementById("searchInput");
  const filterBtns = document.querySelectorAll(".wine-filters .filter-btn");
  const recipeGrid = document.getElementById("recipeGrid");
  const paginationContainer = document.getElementById("pagination");

  let todasLasRecetas = [];
  let currentWineFilter = "todos";
  let currentPage = 1;

  function crearTarjeta(receta) {
    const article = document.createElement("article");
    article.className = "recipe-card";
    article.dataset.vino = receta.vino_filtro;

    if (receta.imagen) {
      const img = document.createElement("img");
      img.src = receta.imagen;
      img.alt = receta.titulo;
      img.className = "recipe-image";
      img.loading = "lazy";
      img.onerror = () => {
        img.style.display = "none";
      };
      article.appendChild(img);
    }

    const content = document.createElement("div");
    content.className = "card-content";

    const badge = document.createElement("div");
    badge.className = "wine-badge";
    badge.textContent = `🍷 ${receta.vino_etiqueta}`;

    const title = document.createElement("h3");
    title.className = "recipe-title";
    title.textContent = receta.titulo;

    const type = document.createElement("p");
    type.className = "recipe-type";
    type.textContent = receta.tipo;

    const spacer = document.createElement("div");
    spacer.className = "spacer";

    const btn = document.createElement("button");
    btn.className = "btn-ask";
    btn.textContent = "Pedir Receta a Ana";
    btn.addEventListener("click", () => askForRecipe(receta.titulo));

    content.append(badge, title, type, spacer, btn);
    article.appendChild(content);
    return article;
  }

  function renderPagination(totalPages) {
    paginationContainer.innerHTML = "";
    if (totalPages <= 1) return;

    const prevBtn = document.createElement("button");
    prevBtn.className = "page-btn arrow-btn";
    prevBtn.innerHTML = "‹";
    prevBtn.disabled = currentPage === 1;
    prevBtn.onclick = () => {
      currentPage--;
      updateDisplay();
      window.scrollTo(0, 400);
    };
    paginationContainer.appendChild(prevBtn);

    for (let i = 1; i <= totalPages; i++) {
      const btn = document.createElement("button");
      btn.className = `page-btn ${i === currentPage ? "active" : ""}`;
      btn.textContent = i;
      btn.onclick = () => {
        currentPage = i;
        updateDisplay();
        window.scrollTo(0, 400);
      };
      paginationContainer.appendChild(btn);
    }

    const nextBtn = document.createElement("button");
    nextBtn.className = "page-btn arrow-btn";
    nextBtn.innerHTML = "›";
    nextBtn.disabled = currentPage === totalPages;
    nextBtn.onclick = () => {
      currentPage++;
      updateDisplay();
      window.scrollTo(0, 400);
    };
    paginationContainer.appendChild(nextBtn);
  }

  function updateDisplay() {
    const searchTerm = searchInput.value.toLowerCase().trim();

    const matched = todasLasRecetas.filter((r) => {
      const texto = `${r.titulo} ${r.tipo} ${r.vino_etiqueta}`.toLowerCase();
      const matchesText = texto.includes(searchTerm);
      const matchesWine =
        currentWineFilter === "todos" || r.vino_filtro === currentWineFilter;
      return matchesText && matchesWine;
    });

    const totalPages = Math.ceil(matched.length / ITEMS_PER_PAGE);
    if (currentPage > totalPages) currentPage = totalPages || 1;

    recipeGrid.innerHTML = "";
    const start = (currentPage - 1) * ITEMS_PER_PAGE;
    const pageItems = matched.slice(start, start + ITEMS_PER_PAGE);

    if (pageItems.length === 0) {
      recipeGrid.innerHTML =
        '<p style="grid-column: 1/-1; text-align: center; color: #666;">No se encontraron recetas con ese filtro.</p>';
    } else {
      pageItems.forEach((r) => recipeGrid.appendChild(crearTarjeta(r)));
    }

    renderPagination(totalPages);
  }

  searchInput.addEventListener("input", () => {
    currentPage = 1;
    updateDisplay();
  });

  filterBtns.forEach((btn) => {
    btn.addEventListener("click", () => {
      filterBtns.forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      currentWineFilter = btn.getAttribute("data-vino");
      currentPage = 1;
      updateDisplay();
    });
  });

  recipeGrid.innerHTML =
    '<p style="grid-column: 1/-1; text-align: center; color: #666;">Cargando recetario...</p>';

  try {
    const res = await fetch(`${API_BASE_URL}/recetas`);
    if (!res.ok) throw new Error(`Error HTTP ${res.status}`);
    todasLasRecetas = await res.json();
    updateDisplay();
  } catch (error) {
    console.error("Error cargando recetas:", error);
    recipeGrid.innerHTML =
      '<p style="grid-column: 1/-1; text-align: center; color: #a34c4c;">No se pudo conectar con el servidor para cargar las recetas.</p>';
  }
});