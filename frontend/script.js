const API_BASE_URL = window.ANA_API_URL || "http://localhost:8000";
const GA_MEASUREMENT_ID = "G-XXXXXXXXXX"; // Reemplaza con ID de medición de Google Analytics
const COOKIE_CONSENT_KEY = "ana_solera_cookie_consent";
const OPEN_COOKIE_PREFERENCES_KEY = "ana_solera_open_cookie_preferences_once";
let gaLoaded = false;

const existingSession = sessionStorage.getItem("ana_solera_session_id");
const id_sesion = existingSession || String(Math.floor(Math.random() * 1000000));
sessionStorage.setItem("ana_solera_session_id", id_sesion);

function hasAnalyticsConsent() {
  const consent = getStoredConsent();
  return !!(consent && consent.analytics);
}

function getGAClientId() {
  if (!hasAnalyticsConsent()) return "";

  const match = document.cookie.match(/_ga=GA1\.[0-9]\.(.+?)(;|$)/);
  return match ? match[1] : "";
}

function setAppHeight() {
  const vh = window.visualViewport ? window.visualViewport.height : window.innerHeight;
  document.documentElement.style.setProperty("--app-height", `${vh}px`);
}

setAppHeight();
window.addEventListener("resize", setAppHeight);

if (window.visualViewport) {
  window.visualViewport.addEventListener("resize", setAppHeight);
  window.visualViewport.addEventListener("scroll", setAppHeight);
}

window.addEventListener("orientationchange", setAppHeight);

window.addEventListener("DOMContentLoaded", () => {
  const urlParams = new URLSearchParams(window.location.search);
  const preguntaAutomatica = urlParams.get("pregunta");

  if (preguntaAutomatica) {
    const chatInputDOM = document.getElementById("chat-input");

    if (chatInputDOM) {
      chatInputDOM.value = preguntaAutomatica;
      startChat(preguntaAutomatica);
      chatInputDOM.value = "";
      window.history.replaceState({}, document.title, "index.html");
    }
  }
});

async function initSession() {
  try {
    await fetch(`${API_BASE_URL}/init`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        session_id: id_sesion
      })
    });
  } catch (error) {
    console.error("Error al inicializar sesión:", error);
  }
}

initSession();

const landingScreen = document.getElementById("landing-screen");
const chatScreen = document.getElementById("chat-screen");
const landingInput = document.getElementById("landing-input");
const landingSendBtn = document.getElementById("landing-send");
const messagesEl = document.getElementById("messages");
const chatArea = document.querySelector(".chat-area");
const chatInput = document.getElementById("chat-input");
const chatSendBtn = document.getElementById("chat-send");

function startChat(initialMessage) {
  landingScreen.classList.add("hidden");
  chatScreen.classList.remove("hidden");
  document.body.classList.add("chat-mode");
  setTimeout(() => {
    chatInput.focus();
    setAppHeight();
    scrollToBottom();
  }, 50);

  if (initialMessage && initialMessage.trim() !== "") {
    sendMessage(initialMessage);
  } else {
    addBubble("¡Hola! Soy Ana Solera. ¿Qué te apetece hoy?", "bot");
  }
}

window.startChat = startChat;

landingSendBtn.addEventListener("click", () => {
  const text = landingInput.value;
  if (text.trim()) startChat(text);
});

landingInput.addEventListener("keydown", (e) => {
  if (e.key === "Enter") {
    const text = landingInput.value;
    if (text.trim()) startChat(text);
  }
});

function scrollToBottom() {
  requestAnimationFrame(() => {
    chatArea.scrollTop = chatArea.scrollHeight;
  });
}

function formatText(text) {
  let formatted = text || "";
  formatted = formatted.replace(/!\[(.*?)\]\((.*?)\)/g, '<img src="$2" alt="$1">');
  formatted = formatted.replace(/^#{4}\s+(.+)$/gm, "<h4>$1</h4>");
  formatted = formatted.replace(/^#{3}\s+(.+)$/gm, "<h3>$1</h3>");
  formatted = formatted.replace(/\*\*(.*?)\*\*/g, "<strong>$1</strong>");
  formatted = formatted.replace(/\n/g, "<br>");
  formatted = formatted.replace(/<br>- /g, "<br>• ");
  return formatted;
}

function addBubble(text, side) {
  const bubble = document.createElement("div");
  bubble.className = `bubble ${side}`;
  if (side === "bot") bubble.classList.add("serif");
  bubble.innerHTML = formatText(text);
  messagesEl.appendChild(bubble);
  scrollToBottom();
  return bubble;
}

function autosize(el) {
  el.style.height = "auto";
  el.style.height = Math.min(el.scrollHeight, 120) + "px";
}

chatInput.addEventListener("input", () => autosize(chatInput));

chatInput.addEventListener("focus", () => {
  setTimeout(() => {
    setAppHeight();
    scrollToBottom();
  }, 250);
});

let isSending = false;

async function sendMessage(textOverride) {
  if (isSending) return;

  const text = (textOverride || chatInput.value).trim();
  if (!text) return;

  isSending = true;
  chatSendBtn.disabled = true;

  addBubble(text, "user");
  if (!textOverride) {
    chatInput.value = "";
    autosize(chatInput);
  }

  const botBubble = document.createElement("div");
  botBubble.className = "bubble bot serif";
  botBubble.innerHTML = '<img src="vino_carga.gif" class="loading-gif-inside">';
  messagesEl.appendChild(botBubble);
  scrollToBottom();

  try {
    const response = await fetch(`${API_BASE_URL}/chat`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        session_id: id_sesion,
        message: text,
        analytics_consent: hasAnalyticsConsent(),
        ga_client_id: getGAClientId()
      })
    });

    if (!response.ok) throw new Error(`Error HTTP ${response.status}`);
    const payload = await response.json();

    const respuestaFinal = payload?.respuesta || "Lo siento, no he podido procesar eso.";
    const textoFormateado = formatText(respuestaFinal);
    const serverMessageId = payload?.message_id || "";

    botBubble.dataset.messageId = serverMessageId;

    const feedbackHtml = serverMessageId
      ? `<div class="feedback-container">
          <button class="feedback-btn thumbs-up" onclick="sendFeedback(this, 'up')" title="Buena respuesta">
            <span class="material-icons-outlined">thumb_up</span>
          </button>
          <button class="feedback-btn thumbs-down" onclick="sendFeedback(this, 'down')" title="Mala respuesta">
            <span class="material-icons-outlined">thumb_down</span>
          </button>
        </div>`
      : "";

    botBubble.innerHTML = `
      <div class="bot-text">${textoFormateado}</div>
      ${feedbackHtml}
    `;
  } catch (error) {
    console.error("Error:", error);
    botBubble.innerHTML = "Lo siento, no he podido conectar con el servidor.";
  } finally {
    isSending = false;
    chatSendBtn.disabled = false;
  }

  setTimeout(() => {
    setAppHeight();
    scrollToBottom();
  }, 100);
}

async function sendFeedback(boton, tipo) {
  const contenedor = boton.closest(".feedback-container");
  const bubble = boton.closest(".bubble.bot");
  if (!contenedor || !bubble || !bubble.dataset.messageId) return;

  const botones = contenedor.querySelectorAll(".feedback-btn");
  const yaEstabaActivo = boton.classList.contains("active");

  botones.forEach((btn) => {
    btn.classList.remove("active");
    btn.disabled = true;
  });

  let feedbackValue = "neutral";
  if (!yaEstabaActivo) {
    boton.classList.add("active");
    feedbackValue = tipo === "up" ? "like" : "dislike";
  }

  const payload = {
    message_id: bubble.dataset.messageId,
    feedback: feedbackValue,
    analytics_consent: hasAnalyticsConsent(),
    ga_client_id: getGAClientId()
  };

  try {
    const response = await fetch(`${API_BASE_URL}/feedback`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    });

    if (!response.ok) {
      throw new Error(`Error HTTP ${response.status}`);
    }
  } catch (error) {
    boton.classList.remove("active");
    console.error("Error enviando feedback:", error);
  } finally {
    botones.forEach((btn) => {
      btn.disabled = false;
    });
  }
}

window.sendFeedback = sendFeedback;

chatSendBtn.addEventListener("click", () => sendMessage());

chatInput.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey) {
    e.preventDefault();
    sendMessage();
  }
});

function loadGoogleAnalytics(consent) {
  if (!GA_MEASUREMENT_ID || gaLoaded) return;
  gaLoaded = true;

  window.dataLayer = window.dataLayer || [];
  window.gtag = function () { dataLayer.push(arguments); };

  const script = document.createElement("script");
  script.async = true;
  script.src = `https://www.googletagmanager.com/gtag/js?id=${GA_MEASUREMENT_ID}`;
  document.head.appendChild(script);

  script.onload = () => {
    gtag("js", new Date());

    gtag("consent", "default", {
      analytics_storage: "denied",
      ad_storage: "denied",
      ad_user_data: "denied",
      ad_personalization: "denied"
    });

    gtag("consent", "update", {
      analytics_storage: consent.analytics ? "granted" : "denied",
      ad_storage: consent.marketing ? "granted" : "denied",
      ad_user_data: consent.marketing ? "granted" : "denied",
      ad_personalization: consent.personalization || consent.marketing ? "granted" : "denied"
    });

    gtag("config", GA_MEASUREMENT_ID);
  };
}

function showCookieBanner() {
  document.getElementById("cookie-banner")?.classList.remove("hidden");
}

function hideCookieBanner() {
  document.getElementById("cookie-banner")?.classList.add("hidden");
}

function showCookiePreferences() {
  document.getElementById("cookie-preferences")?.classList.remove("hidden");
}

function hideCookiePreferences() {
  document.getElementById("cookie-preferences")?.classList.add("hidden");
}

function saveConsentObject(consent) {
  localStorage.setItem(COOKIE_CONSENT_KEY, JSON.stringify(consent));
}

function getStoredConsent() {
  const raw = localStorage.getItem(COOKIE_CONSENT_KEY);
  if (!raw) return null;
  try {
    return JSON.parse(raw);
  } catch {
    return null;
  }
}

function setPreferenceCheckboxes(consent) {
  const analytics = document.getElementById("consent-analytics");
  const personalization = document.getElementById("consent-personalization");
  const marketing = document.getElementById("consent-marketing");

  if (analytics) analytics.checked = !!consent.analytics;
  if (personalization) personalization.checked = !!consent.personalization;
  if (marketing) marketing.checked = !!consent.marketing;
}

function readPreferenceCheckboxes() {
  return {
    analytics: !!document.getElementById("consent-analytics")?.checked,
    personalization: !!document.getElementById("consent-personalization")?.checked,
    marketing: !!document.getElementById("consent-marketing")?.checked
  };
}

function applyConsent(consent) {
  saveConsentObject(consent);

  if (consent.analytics || consent.personalization || consent.marketing) {
    loadGoogleAnalytics(consent);
  }

  hideCookieBanner();
  hideCookiePreferences();
}

function requestOpenCookiePreferences() {
  localStorage.setItem(OPEN_COOKIE_PREFERENCES_KEY, "1");
}

function initCookieConsent() {
  document.getElementById("cookie-open-preferences")?.addEventListener("click", () => {
    hideCookieBanner();
    showCookiePreferences();
  });

  document.getElementById("cookie-close-preferences")?.addEventListener("click", () => {
    hideCookiePreferences();
    if (!getStoredConsent()) {
      showCookieBanner();
    }
  });

  document.getElementById("cookie-accept-all")?.addEventListener("click", () => {
    const consent = { analytics: true, personalization: true, marketing: true };
    setPreferenceCheckboxes(consent);
    applyConsent(consent);
  });

  document.getElementById("cookie-reject-all")?.addEventListener("click", () => {
    const consent = { analytics: false, personalization: false, marketing: false };
    setPreferenceCheckboxes(consent);
    applyConsent(consent);
  });

  document.getElementById("cookie-modal-accept-all")?.addEventListener("click", () => {
    const consent = { analytics: true, personalization: true, marketing: true };
    setPreferenceCheckboxes(consent);
    applyConsent(consent);
  });

  document.getElementById("cookie-modal-reject-all")?.addEventListener("click", () => {
    const consent = { analytics: false, personalization: false, marketing: false };
    setPreferenceCheckboxes(consent);
    applyConsent(consent);
  });

  document.getElementById("cookie-save-preferences")?.addEventListener("click", () => {
    const consent = readPreferenceCheckboxes();
    applyConsent(consent);
  });

  const storedConsent = getStoredConsent();
  const shouldOpenPreferences = localStorage.getItem(OPEN_COOKIE_PREFERENCES_KEY) === "1";

  if (storedConsent) {
    setPreferenceCheckboxes(storedConsent);

    if (storedConsent.analytics || storedConsent.personalization || storedConsent.marketing) {
      loadGoogleAnalytics(storedConsent);
    }

    hideCookieBanner();

    if (shouldOpenPreferences) {
      localStorage.removeItem(OPEN_COOKIE_PREFERENCES_KEY);
      showCookiePreferences();
    } else {
      hideCookiePreferences();
    }
  } else {
    if (shouldOpenPreferences) {
      localStorage.removeItem(OPEN_COOKIE_PREFERENCES_KEY);
      hideCookieBanner();
      showCookiePreferences();
    } else {
      showCookieBanner();
    }
  }
}

document.addEventListener("DOMContentLoaded", initCookieConsent);
window.requestOpenCookiePreferences = requestOpenCookiePreferences;