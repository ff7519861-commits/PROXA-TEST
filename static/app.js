const rateType = document.querySelector("[data-rate-type]");
const rateLabel = document.querySelector("[data-rate-label]");
const rateAmount = document.querySelector("[data-rate-amount]");
const rateHint = document.querySelector("[data-rate-hint]");

if (rateType && rateLabel && rateAmount && rateHint) {
  const updateRateFields = () => {
    const isQuote = rateType.value === "quote";
    const isCustom = rateType.value === "custom";
    rateLabel.hidden = isQuote;
    rateAmount.required = !isQuote && !isCustom;
    rateAmount.inputMode = isCustom ? "text" : "decimal";
    rateAmount.placeholder = isCustom ? "Ancien tarif enregistré" : "Ex. 1500";
    rateHint.textContent = isQuote
      ? "Le client te contactera pour obtenir un prix. Le paiement se fait directement avec toi."
      : isCustom
        ? "Tu peux garder ton tarif actuel ou en choisir un formaté en HTG."
        : "Indique le montant en gourdes haïtiennes (HTG). Le paiement se fait directement avec toi.";
  };

  rateType.addEventListener("change", updateRateFields);
  document.querySelectorAll('input[name="rate_type_choice"]').forEach((choice) => {
    choice.addEventListener("change", () => {
      if (!choice.checked) return;
      rateType.value = choice.value;
      rateType.dispatchEvent(new Event("change"));
    });
  });
  updateRateFields();
}

const profileWizard = document.querySelector("[data-profile-wizard]");
if (profileWizard) {
  const panels = [...profileWizard.querySelectorAll("[data-wizard-panel]")];
  const progressSteps = [...profileWizard.querySelectorAll("[data-wizard-progress]")];
  let currentStep = Number(profileWizard.dataset.currentStep) || 1;
  const showStep = (step) => {
    currentStep = Math.min(Math.max(step, 1), panels.length);
    panels.forEach((panel) => {
      panel.hidden = Number(panel.dataset.wizardPanel) !== currentStep;
    });
    progressSteps.forEach((item) => {
      const stepNumber = Number(item.dataset.wizardProgress);
      item.classList.toggle("is-current", stepNumber === currentStep);
      item.classList.toggle("is-complete", stepNumber < currentStep);
      if (stepNumber === currentStep) item.setAttribute("aria-current", "step");
      else item.removeAttribute("aria-current");
    });
    profileWizard.dataset.currentStep = String(currentStep);
    const heading = panels.find((panel) => Number(panel.dataset.wizardPanel) === currentStep)?.querySelector("h2");
    if (heading) heading.focus({ preventScroll: true });
    window.scrollTo({ top: profileWizard.getBoundingClientRect().top + window.scrollY - 90, behavior: "smooth" });
  };
  const validateCurrentStep = () => {
    const panel = panels.find((item) => Number(item.dataset.wizardPanel) === currentStep);
    if (!panel) return true;
    const invalidField = [...panel.querySelectorAll("input, textarea, select")]
      .find((field) => !field.disabled && !field.checkValidity());
    if (invalidField) {
      invalidField.reportValidity();
      return false;
    }
    return true;
  };

  profileWizard.querySelectorAll("[data-wizard-next]").forEach((button) => {
    button.addEventListener("click", () => {
      if (validateCurrentStep()) showStep(currentStep + 1);
    });
  });
  profileWizard.querySelectorAll("[data-wizard-prev]").forEach((button) => {
    button.addEventListener("click", () => showStep(currentStep - 1));
  });

  const previewBindings = [
    ['[name="trade_name"]', "[data-preview-trade]", "Ton métier"],
    ['[name="city"]', "[data-preview-city-label]", "Ta ville"],
    ['[name="bio"]', "[data-preview-bio-text]", "Ta description professionnelle apparaîtra ici."],
  ];
  previewBindings.forEach(([selector, previewSelector, fallback]) => {
    const input = profileWizard.querySelector(selector);
    const preview = profileWizard.querySelector(previewSelector);
    if (!input || !preview) return;
    input.addEventListener("input", () => {
      preview.textContent = input.value.trim() || fallback;
    });
  });
  const servicesField = profileWizard.querySelector("[data-service-value]");
  const servicesPreview = profileWizard.querySelector(".profile-wizard-preview-services");
  if (servicesField && servicesPreview) {
    servicesField.addEventListener("input", () => {
      servicesPreview.textContent = servicesField.value.trim() || "Tes services apparaîtront ici.";
    });
  }

  const jobInput = profileWizard.querySelector("#primary-job");
  const suggestionsContainer = profileWizard.querySelector("[data-service-options]");
  const addServiceInput = profileWizard.querySelector("[data-custom-service-input]");
  const serviceValue = profileWizard.querySelector("[data-service-value]");
  if (jobInput && suggestionsContainer && serviceValue) {
    let suggestedServices = [];
    const getSelectedServices = () => serviceValue.value.split(",").map((service) => service.trim()).filter(Boolean);
    const renderServiceOptions = () => {
      const selectedServices = getSelectedServices();
      const allServices = [...new Set([...suggestedServices, ...selectedServices])];
      suggestionsContainer.replaceChildren();
      if (!allServices.length) {
        const message = document.createElement("p");
        message.className = "form-hint";
        message.textContent = "Aucune suggestion pour ce métier. Tu peux saisir tes services ci-dessous.";
        suggestionsContainer.append(message);
        return;
      }
      allServices.forEach((service) => {
        const label = document.createElement("label");
        label.className = "service-suggestion";
        const checkbox = document.createElement("input");
        checkbox.type = "checkbox";
        checkbox.value = service;
        checkbox.checked = selectedServices.some((item) => item.toLocaleLowerCase("fr") === service.toLocaleLowerCase("fr"));
        const text = document.createElement("span");
        text.textContent = service;
        checkbox.addEventListener("change", () => {
          const current = getSelectedServices();
          const matchIndex = current.findIndex((item) => item.toLocaleLowerCase("fr") === service.toLocaleLowerCase("fr"));
          if (checkbox.checked && matchIndex === -1) current.push(service);
          if (!checkbox.checked && matchIndex !== -1) current.splice(matchIndex, 1);
          serviceValue.value = current.join(", ");
          serviceValue.dispatchEvent(new Event("input", { bubbles: true }));
        });
        label.append(checkbox, text);
        suggestionsContainer.append(label);
      });
    };
    let serviceRequest = 0;
    const loadServiceOptions = async () => {
      const job = jobInput.value.trim();
      const requestId = ++serviceRequest;
      if (job.length < 2) {
        suggestedServices = [];
        renderServiceOptions();
        return;
      }
      try {
        const response = await fetch(`/api/metiers/${encodeURIComponent(job)}`);
        if (!response.ok) {
          if (response.status !== 404) throw new Error("Suggestions de services indisponibles");
          suggestedServices = [];
        } else {
          const data = await response.json();
          suggestedServices = Array.isArray(data.services) ? data.services : [];
        }
        if (requestId === serviceRequest) renderServiceOptions();
      } catch (error) {
        if (requestId === serviceRequest) {
          suggestionsContainer.textContent = "Suggestions indisponibles pour le moment. Tu peux saisir tes services ci-dessous.";
        }
      }
    };
    jobInput.addEventListener("change", loadServiceOptions);
    jobInput.addEventListener("input", () => {
      window.clearTimeout(jobInput.serviceSuggestionTimer);
      jobInput.serviceSuggestionTimer = window.setTimeout(loadServiceOptions, 250);
    });
    if (addServiceInput) {
      profileWizard.querySelector("[data-add-custom-service]")?.addEventListener("click", () => {
        const service = addServiceInput.value.trim();
        if (!service) {
          addServiceInput.focus();
          return;
        }
        const selected = getSelectedServices();
        if (!selected.some((item) => item.toLocaleLowerCase("fr") === service.toLocaleLowerCase("fr"))) {
          selected.push(service);
          serviceValue.value = selected.join(", ");
        }
        if (!suggestedServices.some((item) => item.toLocaleLowerCase("fr") === service.toLocaleLowerCase("fr"))) {
          suggestedServices.push(service);
        }
        addServiceInput.value = "";
        renderServiceOptions();
        serviceValue.dispatchEvent(new Event("input", { bubbles: true }));
      });
      addServiceInput.addEventListener("keydown", (event) => {
        if (event.key === "Enter") {
          event.preventDefault();
          profileWizard.querySelector("[data-add-custom-service]")?.click();
        }
      });
    }
    serviceValue.addEventListener("input", renderServiceOptions);
    renderServiceOptions();
    if (jobInput.value.trim()) loadServiceOptions();
  }

  showStep(currentStep);
}

document.querySelectorAll('select[name="category_slug"]').forEach((categorySelect) => {
  const subcategorySelect = document.querySelector('select[name="subcategory_slug"]');
  if (!subcategorySelect) return;

  categorySelect.addEventListener("change", async () => {
    subcategorySelect.innerHTML = '<option value="">Choisir une sous-catégorie</option>';
    subcategorySelect.disabled = !categorySelect.value;
    if (!categorySelect.value) return;
    try {
      const response = await fetch(`/api/sous-categories/${encodeURIComponent(categorySelect.value)}`);
      if (!response.ok) throw new Error("Sous-catégories indisponibles");
      const data = await response.json();
      data.items.forEach((item) => {
        const option = document.createElement("option");
        option.value = item.slug;
        option.textContent = item.name;
        subcategorySelect.append(option);
      });
    } catch (error) {
      subcategorySelect.innerHTML = '<option value="">Sous-catégories indisponibles</option>';
    }
  });
});

const directoryCategorySelect = document.querySelector('.directory-filter select[name="categorie"]');
const directorySubcategorySelect = document.querySelector('.directory-filter select[name="sous_categorie"]');
if (directoryCategorySelect && directorySubcategorySelect) {
  directoryCategorySelect.addEventListener("change", async () => {
    directorySubcategorySelect.innerHTML = '<option value="">Toutes les sous-catégories</option>';
    directorySubcategorySelect.disabled = !directoryCategorySelect.value;
    if (!directoryCategorySelect.value) return;
    try {
      const response = await fetch(`/api/sous-categories/${encodeURIComponent(directoryCategorySelect.value)}`);
      if (!response.ok) throw new Error("Sous-catégories indisponibles");
      const data = await response.json();
      data.items.forEach((item) => {
        const option = document.createElement("option");
        option.value = item.slug;
        option.textContent = item.name;
        directorySubcategorySelect.append(option);
      });
    } catch (error) {
      directorySubcategorySelect.innerHTML = '<option value="">Sous-catégories indisponibles</option>';
    }
  });
}

const locationFilterStatus = document.querySelector("[data-location-filter-status]");
const showLocationError = (element, message) => {
  if (element) element.textContent = message;
};
const requestPosition = (onSuccess, statusElement) => {
  if (!window.isSecureContext) {
    showLocationError(statusElement, "Le GPS exige une connexion HTTPS. Tu peux aussi saisir ta ville ou ton quartier.");
    return;
  }
  if (!("geolocation" in navigator)) {
    showLocationError(statusElement, "Le GPS n’est pas disponible sur cet appareil.");
    return;
  }
  showLocationError(statusElement, "Recherche de ta position…");
  navigator.geolocation.getCurrentPosition(
    ({ coords }) => onSuccess(
      Math.round(coords.latitude * 1000) / 1000,
      Math.round(coords.longitude * 1000) / 1000
    ),
    (error) => {
      const message = error.code === error.PERMISSION_DENIED
        ? "Autorise la position dans ton navigateur, ou saisis ta ville."
        : error.code === error.TIMEOUT
          ? "La recherche GPS a expiré. Réessaie ou saisis ta ville."
          : "Le GPS n’a pas fonctionné. Saisis ta ville ou ton quartier.";
      showLocationError(statusElement, message);
    },
    { enableHighAccuracy: false, timeout: 10000, maximumAge: 300000 }
  );
};

const geolocationSortButton = document.querySelector("[data-geolocation-sort]");
if (geolocationSortButton) {
  geolocationSortButton.addEventListener("click", () => {
    if (geolocationSortButton.dataset.locationEnabled === "false") {
      showLocationError(locationFilterStatus, "Autorise d’abord la géolocalisation dans tes paramètres de confidentialité.");
      return;
    }
    requestPosition((latitude, longitude) => {
      const destination = new URL(geolocationSortButton.dataset.sortUrl, window.location.origin);
      destination.searchParams.set("lat", latitude);
      destination.searchParams.set("lon", longitude);
      window.location.assign(destination);
    }, locationFilterStatus);
  });
}

const nearbyFilter = document.querySelector("[data-nearby-filter]");
if (nearbyFilter) {
  nearbyFilter.addEventListener("click", (event) => {
    const cityInput = document.querySelector('.home-search input[name="ville"]');
    if (cityInput && cityInput.value.trim()) return;
    event.preventDefault();
    if (nearbyFilter.dataset.locationEnabled === "false") {
      showLocationError(locationFilterStatus, "Autorise d’abord la géolocalisation dans tes paramètres de confidentialité.");
      return;
    }
    requestPosition((latitude, longitude) => {
      const destination = new URL(nearbyFilter.href);
      destination.searchParams.set("lat", latitude);
      destination.searchParams.set("lon", longitude);
      window.location.assign(destination);
    }, locationFilterStatus);
  });
}

const feedLocationButton = document.querySelector("[data-feed-location]");
if (feedLocationButton) {
  feedLocationButton.addEventListener("click", () => {
    const status = document.querySelector("[data-feed-location-status]");
    if (feedLocationButton.dataset.locationEnabled === "false") {
      showLocationError(status, "Autorise d’abord la géolocalisation dans tes paramètres de confidentialité.");
      return;
    }
    requestPosition((latitude, longitude) => {
      const destination = new URL("/", window.location.origin);
      destination.searchParams.set("feed", "nearby");
      destination.searchParams.set("lat", latitude);
      destination.searchParams.set("lon", longitude);
      window.location.assign(destination);
    }, status);
  });
}

const bindShareButtons = (root = document) => {
  root.querySelectorAll("[data-share-profile]").forEach((button) => {
    if (button.dataset.shareBound === "true") return;
    button.dataset.shareBound = "true";
    button.addEventListener("click", async () => {
      const status = button.parentElement?.querySelector("[data-share-status]");
      const url = new URL(button.dataset.shareUrl, window.location.origin).href;
      const shareData = {
        title: button.dataset.shareTitle || "Profil Proxa",
        text: "Découvre ce professionnel sur Proxa.",
        url,
      };

      try {
        if (navigator.share) {
          await navigator.share(shareData);
          if (status) status.textContent = "Profil partagé.";
        } else if (navigator.clipboard) {
          await navigator.clipboard.writeText(url);
          if (status) status.textContent = "Lien copié.";
        } else {
          window.prompt("Copie le lien du profil:", url);
          if (status) status.textContent = "Lien prêt à copier.";
        }
      } catch (error) {
        if (error.name !== "AbortError" && status) {
          status.textContent = "Impossible de partager ce profil.";
        }
      }
    });
  });
};
bindShareButtons();

const conversationSearch = document.querySelector("[data-conversation-search]");
if (conversationSearch) {
  const conversationItems = document.querySelectorAll("[data-conversation-item]");
  conversationSearch.addEventListener("input", () => {
    const query = conversationSearch.value.trim().toLocaleLowerCase("fr");
    conversationItems.forEach((item) => {
      const name = item.dataset.searchName || "";
      const preview = item.querySelector(".conversation-summary small")?.textContent || "";
      item.hidden = !`${name} ${preview}`.toLocaleLowerCase("fr").includes(query);
    });
  });
}

const focusConversationSearch = document.querySelector("[data-focus-conversation-search]");
if (focusConversationSearch && conversationSearch) {
  focusConversationSearch.addEventListener("click", () => conversationSearch.focus());
}

const profileMenu = document.querySelector("[data-profile-menu]");
const openProfileMenu = document.querySelector("[data-profile-menu-open]");
const closeProfileMenu = document.querySelector("[data-profile-menu-close]");
if (profileMenu && openProfileMenu && closeProfileMenu) {
  openProfileMenu.addEventListener("click", () => profileMenu.showModal());
  closeProfileMenu.addEventListener("click", () => profileMenu.close());
  profileMenu.addEventListener("click", (event) => {
    if (event.target === profileMenu) profileMenu.close();
  });
}

const registerStepper = document.querySelector("[data-register-stepper]");
if (registerStepper) {
  const roleStep = registerStepper.querySelector("[data-role-step]");
  const accountStep = registerStepper.querySelector("[data-account-step]");
  const stepLabel = registerStepper.querySelector("[data-register-step-label]");
  const stepTitle = registerStepper.querySelector("[data-register-step-title]");
  const stepDescription = registerStepper.querySelector("[data-register-step-description]");
  const showAccountStep = () => {
    roleStep.hidden = true;
    accountStep.hidden = false;
    stepLabel.textContent = "Étape 2 sur 2";
    stepTitle.textContent = "Tes informations";
    stepDescription.textContent = "Crée ton compte pour continuer.";
    accountStep.querySelector('input[name="name"]').focus();
  };
  const showRoleStep = () => {
    accountStep.hidden = true;
    roleStep.hidden = false;
    stepLabel.textContent = "Étape 1 sur 2";
    stepTitle.textContent = "Créer un compte";
    stepDescription.textContent = "Choisis ton profil pour continuer.";
  };

  if (registerStepper.dataset.showAccountStep === "true") showAccountStep();
  registerStepper.querySelector("[data-register-next]").addEventListener("click", showAccountStep);
  registerStepper.querySelector("[data-register-back]").addEventListener("click", showRoleStep);
}

const profilePhotoForm = document.querySelector("[data-profile-photo-form]");
if (profilePhotoForm) {
  const previewImage = profilePhotoForm.parentElement.querySelector("[data-photo-preview-image]");
  const previewPlaceholder = profilePhotoForm.parentElement.querySelector("[data-photo-preview-placeholder]");
  let previewUrl = null;
  profilePhotoForm.querySelectorAll("[data-photo-picker]").forEach((button) => {
    button.addEventListener("click", () => {
      profilePhotoForm.querySelector(`[data-photo-input="${button.dataset.photoPicker}"]`).click();
    });
  });
  profilePhotoForm.querySelectorAll("[data-photo-input]").forEach((input) => {
    input.addEventListener("change", () => {
      const file = input.files && input.files[0];
      if (!file) return;
      if (previewUrl) URL.revokeObjectURL(previewUrl);
      previewUrl = URL.createObjectURL(file);
      previewImage.src = previewUrl;
      previewImage.hidden = false;
      if (previewPlaceholder) previewPlaceholder.hidden = true;
    });
  });
  const deletePhotoButton = profilePhotoForm.querySelector("[data-photo-delete]");
  if (deletePhotoButton) {
    deletePhotoButton.addEventListener("click", (event) => {
      if (!window.confirm("Supprimer ta photo de profil ?")) event.preventDefault();
    });
  }
}

const smartJobInputs = document.querySelectorAll('input[name="trade_name"][list="job-suggestions"], #primary-job');
smartJobInputs.forEach((jobInput) => {
  const datalist = jobInput.parentElement?.querySelector("#job-suggestions")
    || document.querySelector("#job-suggestions");
  const categoryInput = document.querySelector('[data-job-category]');
  const subcategoryInput = document.querySelector('[data-job-subcategory]');
  const matchStatus = document.querySelector('[data-job-match]');
  const servicesInput = document.querySelector('[data-job-services]');
  let timer = null;

  const applyCatalogMatch = (items) => {
    const exact = items.find((item) =>
      item.name.casefold
        ? false
        : item.name.toLocaleLowerCase("fr") === jobInput.value.trim().toLocaleLowerCase("fr")
    );
    if (!exact) return false;
    if (categoryInput) categoryInput.value = exact.category;
    if (subcategoryInput) subcategoryInput.value = exact.subcategory;
    if (matchStatus) matchStatus.textContent = `Associé automatiquement : ${exact.category} · ${exact.subcategory}`;
    if (servicesInput && !servicesInput.value.trim()) {
      servicesInput.value = exact.services.join(", ");
    }
    return true;
  };

  jobInput.addEventListener("input", () => {
    window.clearTimeout(timer);
    const term = jobInput.value.trim();
    if (term.length < 2) {
      if (datalist) datalist.innerHTML = "";
      if (matchStatus) matchStatus.textContent = "La catégorie sera associée automatiquement lorsque tu choisiras un métier connu.";
      return;
    }
    timer = window.setTimeout(async () => {
      try {
        const response = await fetch(`/api/metiers?q=${encodeURIComponent(term)}`);
        if (!response.ok) throw new Error("Catalogue indisponible");
        const data = await response.json();
        if (datalist) {
          datalist.innerHTML = "";
          data.items.forEach((item) => {
            const option = document.createElement("option");
            option.value = item.name;
            option.label = `${item.category} · ${item.services[0] || "Services disponibles"}`;
            datalist.append(option);
          });
        }
        applyCatalogMatch(data.items);
        if (!applyCatalogMatch(data.items) && matchStatus) {
          matchStatus.textContent = "Métier libre accepté. Tu pourras choisir la catégorie dans les paramètres.";
          if (categoryInput) categoryInput.value = "autres";
        }
      } catch (error) {
        if (matchStatus) matchStatus.textContent = "Métier libre accepté.";
      }
    }, 180);
  });

  document.querySelectorAll("[data-custom-job]").forEach((button) => {
    button.addEventListener("click", () => {
      jobInput.focus();
      if (categoryInput) categoryInput.value = "autres";
      if (subcategoryInput) subcategoryInput.value = "";
      if (matchStatus) matchStatus.textContent = "Tu peux saisir ton métier librement.";
    });
  });
});

const professionalSearchInput = document.querySelector('.directory-filter input[name="q"]');
const professionalSuggestions = document.querySelector("#professional-suggestions");
if (professionalSearchInput && professionalSuggestions) {
  let suggestionTimer = null;
  professionalSearchInput.addEventListener("input", () => {
    const term = professionalSearchInput.value.trim();
    window.clearTimeout(suggestionTimer);
    if (term.length < 2) {
      professionalSuggestions.innerHTML = "";
      return;
    }
    suggestionTimer = window.setTimeout(async () => {
      try {
        const response = await fetch(`/api/recherche-suggestions?q=${encodeURIComponent(term)}`);
        if (!response.ok) throw new Error("Suggestions indisponibles");
        const data = await response.json();
        professionalSuggestions.innerHTML = "";
        data.items.forEach((item) => {
          const option = document.createElement("option");
          option.value = item.label;
          option.label = item.type;
          professionalSuggestions.append(option);
        });
      } catch (error) {
        professionalSuggestions.innerHTML = "";
      }
    }, 220);
  });
}

const captureProfileLocationButton = document.querySelector("[data-capture-profile-location]");
if (captureProfileLocationButton) {
  const profileLocationStatus = document.querySelector("[data-profile-location-status]");
  captureProfileLocationButton.addEventListener("click", () => {
    const consent = document.querySelector('input[name="share_location"]');
    if (!consent.checked) {
      showLocationError(profileLocationStatus, "Coche d’abord l’autorisation de partager ta position approximative.");
      return;
    }
    requestPosition((latitude, longitude) => {
      document.querySelector('input[name="latitude"]').value = latitude;
      document.querySelector('input[name="longitude"]').value = longitude;
      showLocationError(profileLocationStatus, "Position approximative prête. Enregistre ton profil pour la partager.");
    }, profileLocationStatus);
  });
}

const mapElement = document.querySelector("#proxa-map");
if (mapElement && window.L) {
  const markers = JSON.parse(mapElement.dataset.markers || "[]");
  const center = JSON.parse(mapElement.dataset.center || "[18.5944,-72.3074]");
  const highlightedId = mapElement.dataset.highlighted;
  const userLocation = JSON.parse(mapElement.dataset.userLocation || "null");

  const map = L.map(mapElement).setView(center, highlightedId ? 13 : (userLocation ? 12 : 8));
  L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
    attribution: "&copy; OpenStreetMap",
    maxZoom: 19,
  }).addTo(map);

  const markerBounds = [];
  markers.forEach((marker) => {
    const safePhoto = marker.photo
      && /^https?:\/\//i.test(marker.photo)
      ? escapeHtml(marker.photo)
      : "";
    const markerContent = safePhoto
      ? `<img src="${safePhoto}" alt="" loading="lazy"><span class="map-avatar-status"></span>`
      : `<span class="map-avatar-initial">${escapeHtml(marker.initial || "P")}</span><span class="map-avatar-status"></span>`;
    const markerIcon = L.divIcon({
      className: `map-person-marker ${marker.available ? "is-available" : "is-unavailable"}`,
      html: markerContent,
      iconSize: [56, 56],
      iconAnchor: [28, 28],
      popupAnchor: [0, -30],
    });
    const leafletMarker = L.marker([marker.latitude, marker.longitude], {
      title: `${marker.name} — ${marker.trade}`,
      alt: `Emplacement de ${marker.name}`,
      icon: markerIcon,
    });
    const ratingText = marker.rating
      ? `★ ${escapeHtml(marker.rating)} / 5 · ${escapeHtml(marker.review_count)} avis`
      : "Pas encore d’avis vérifié";
    const distanceText = marker.distance !== null
      ? `${escapeHtml(marker.distance)} km`
      : escapeHtml(marker.city);
    const availabilityText = marker.available ? "Disponible" : "Indisponible";
    const verificationText = marker.identity_verified
      ? `<span class="map-popup-badge">✓ Identité vérifiée</span>`
      : "";
    const contactHtml = marker.contact_url
      ? `<a class="map-popup-contact" href="${escapeHtml(marker.contact_url)}">${escapeHtml(marker.contact_label || "Contacter")}</a>`
      : "";
    const popupHtml = `
      <article class="map-professional-popup">
        <div class="map-popup-head">
          ${safePhoto
            ? `<img src="${safePhoto}" alt="" class="map-popup-photo">`
            : `<span class="map-popup-photo map-popup-avatar">${escapeHtml(marker.initial || "P")}</span>`}
          <div>
            <h3>${escapeHtml(marker.name)} ${verificationText}</h3>
            <p>${escapeHtml(marker.trade)}${marker.specialization ? ` · ${escapeHtml(marker.specialization)}` : ""}</p>
          </div>
        </div>
        ${marker.bio ? `<p class="map-popup-bio">${escapeHtml(marker.bio)}</p>` : ""}
        <p class="map-popup-meta">${escapeHtml(marker.rate)} · ${distanceText}</p>
        <p class="map-popup-rating">${ratingText}</p>
        <p class="map-popup-status ${marker.available ? "is-available" : "is-unavailable"}">${availabilityText}</p>
        <div class="map-popup-actions">
          <a class="map-popup-profile" href="${escapeHtml(marker.profile_url)}">Voir le profil</a>
          ${contactHtml}
        </div>
      </article>`;
    leafletMarker.bindPopup(popupHtml, {
      minWidth: 280,
      maxWidth: 320,
      className: "proxa-map-popup",
      closeButton: true,
    });
    leafletMarker.addTo(map);
    markerBounds.push([marker.latitude, marker.longitude]);
    if (highlightedId && String(marker.id) === String(highlightedId)) {
      leafletMarker.openPopup();
    }
  });

  if (userLocation) {
    L.circleMarker(userLocation, {
      radius: 9,
      color: "#ffffff",
      weight: 3,
      fillColor: "#2457d6",
      fillOpacity: 1,
    }).bindPopup("Votre position approximative").addTo(map);
  }
  let livePositionMarker = null;
  let livePositionWatchId = null;
  const liveTrackButton = document.querySelector("[data-map-live-track]");
  const liveStatus = document.querySelector("[data-map-location-status]");
  if (liveTrackButton) {
    liveTrackButton.addEventListener("click", () => {
      if (liveTrackButton.dataset.locationEnabled === "false") {
        showLocationError(liveStatus, "Autorise d’abord la géolocalisation dans tes paramètres de confidentialité.");
        return;
      }
      if (livePositionWatchId !== null) {
        navigator.geolocation.clearWatch(livePositionWatchId);
        livePositionWatchId = null;
        liveTrackButton.setAttribute("aria-pressed", "false");
        liveTrackButton.textContent = "Suivre ma position";
        showLocationError(liveStatus, "Suivi de position désactivé.");
        return;
      }
      if (!("geolocation" in navigator)) {
        showLocationError(liveStatus, "Le suivi GPS n’est pas disponible sur cet appareil.");
        return;
      }
      livePositionWatchId = navigator.geolocation.watchPosition(
        (position) => {
          const nextLocation = [
            Math.round(position.coords.latitude * 1000) / 1000,
            Math.round(position.coords.longitude * 1000) / 1000,
          ];
          if (!livePositionMarker) {
            livePositionMarker = L.circleMarker(nextLocation, {
              radius: 9,
              color: "#ffffff",
              weight: 3,
              fillColor: "#2457d6",
              fillOpacity: 1,
            }).bindPopup("Votre position approximative").addTo(map);
          } else {
            livePositionMarker.setLatLng(nextLocation);
          }
          map.setView(nextLocation, Math.max(map.getZoom(), 13), { animate: true });
          liveTrackButton.setAttribute("aria-pressed", "true");
          liveTrackButton.textContent = "Arrêter le suivi";
          showLocationError(liveStatus, "Votre position est suivie sur cet appareil.");
        },
        (error) => {
          const message = error.code === error.PERMISSION_DENIED
            ? "Autorise la localisation pour suivre ta position."
            : "Impossible d’actualiser ta position.";
          showLocationError(liveStatus, message);
        },
        { enableHighAccuracy: false, maximumAge: 10000, timeout: 15000 }
      );
    });
  }
  if (markerBounds.length > 1) {
    map.fitBounds(markerBounds, { padding: [24, 24], maxZoom: 13 });
  }
}

function escapeHtml(value) {
  const element = document.createElement("div");
  element.textContent = value == null ? "" : String(value);
  return element.innerHTML;
}

const mapGeolocateButton = document.querySelector("[data-map-geolocate]");
if (mapGeolocateButton) {
  const status = document.querySelector("[data-map-location-status]");
  mapGeolocateButton.addEventListener("click", () => {
    if (mapGeolocateButton.dataset.locationEnabled === "false") {
      showLocationError(status, "Autorise d’abord la géolocalisation dans tes paramètres de confidentialité.");
      return;
    }
    requestPosition((latitude, longitude) => {
      const destination = new URL("/professionnels", window.location.origin);
      const currentUrl = new URL(window.location.href);
      const radius = document.querySelector("[data-map-radius]")?.value;
      if (radius) destination.searchParams.set("rayon", radius);
      if (currentUrl.searchParams.get("q")) destination.searchParams.set("q", currentUrl.searchParams.get("q"));
      if (currentUrl.searchParams.get("categorie")) destination.searchParams.set("categorie", currentUrl.searchParams.get("categorie"));
      if (currentUrl.searchParams.get("sous_categorie")) destination.searchParams.set("sous_categorie", currentUrl.searchParams.get("sous_categorie"));
      if (currentUrl.searchParams.get("worker")) destination.searchParams.set("worker", currentUrl.searchParams.get("worker"));
      if (currentUrl.searchParams.get("retour")) destination.searchParams.set("retour", currentUrl.searchParams.get("retour"));
      destination.searchParams.set("lat", latitude);
      destination.searchParams.set("lon", longitude);
      window.location.assign(destination);
    }, status);
  });
}

const mapRadius = document.querySelector("[data-map-radius]");
if (mapRadius) {
  mapRadius.addEventListener("change", () => {
    const destination = new URL("/professionnels", window.location.origin);
    const currentUrl = new URL(window.location.href);
    if (mapRadius.value) destination.searchParams.set("rayon", mapRadius.value);
    if (currentUrl.searchParams.get("q")) destination.searchParams.set("q", currentUrl.searchParams.get("q"));
    if (currentUrl.searchParams.get("categorie")) destination.searchParams.set("categorie", currentUrl.searchParams.get("categorie"));
    if (currentUrl.searchParams.get("lat") && currentUrl.searchParams.get("lon")) {
      destination.searchParams.set("lat", currentUrl.searchParams.get("lat"));
      destination.searchParams.set("lon", currentUrl.searchParams.get("lon"));
    }
    if (currentUrl.searchParams.get("worker")) {
      destination.searchParams.set("worker", currentUrl.searchParams.get("worker"));
    }
    if (currentUrl.searchParams.get("retour")) {
      destination.searchParams.set("retour", currentUrl.searchParams.get("retour"));
    }
    window.location.assign(destination);
  });
}

const messageHistory = document.querySelector("#message-history");
if (messageHistory) messageHistory.scrollTop = messageHistory.scrollHeight;

const navToggle = document.querySelector(".nav-toggle");
const primaryNavigation = document.querySelector("#primary-navigation");
if (navToggle && primaryNavigation) {
  const closeNavigation = () => {
    navToggle.classList.remove("is-open");
    primaryNavigation.classList.remove("is-open");
    navToggle.setAttribute("aria-expanded", "false");
    navToggle.setAttribute("aria-label", "Ouvrir le menu");
  };

  navToggle.addEventListener("click", () => {
    const isOpen = navToggle.getAttribute("aria-expanded") === "true";
    navToggle.classList.toggle("is-open", !isOpen);
    primaryNavigation.classList.toggle("is-open", !isOpen);
    navToggle.setAttribute("aria-expanded", String(!isOpen));
    navToggle.setAttribute("aria-label", isOpen ? "Ouvrir le menu" : "Fermer le menu");
  });

  primaryNavigation.querySelectorAll("a").forEach((link) => {
    link.addEventListener("click", closeNavigation);
  });

  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") closeNavigation();
  });

  window.addEventListener("resize", () => {
    if (window.innerWidth > 850) closeNavigation();
  });
}

const directoryGrid = document.querySelector("[data-directory-grid]");
const loadMoreButton = document.querySelector("[data-load-more]");
if (directoryGrid && loadMoreButton) {
  let loadingMore = false;
  const refreshDiscoveryLinks = () => {
    const ids = [...directoryGrid.querySelectorAll("[data-grid-card]")]
      .map((card) => card.dataset.workerId)
      .filter(Boolean)
      .join(",");
    const returnUrl = new URL(window.location.href);
    returnUrl.searchParams.delete("page");
    const returnPath = `${returnUrl.pathname}${returnUrl.search}`;
    directoryGrid.querySelectorAll("[data-vertical-profile]").forEach((link) => {
      const profileUrl = new URL(link.href, window.location.origin);
      profileUrl.searchParams.set("ids", ids);
      profileUrl.searchParams.set("retour", returnPath);
      link.href = profileUrl.href;
    });
  };
  refreshDiscoveryLinks();
  const loadNextDirectoryPage = async () => {
    if (loadingMore) return;
    loadingMore = true;
    const previousLabel = loadMoreButton.textContent;
    loadMoreButton.textContent = "Chargement…";
    try {
      const response = await fetch(loadMoreButton.href, {
        headers: { "X-Requested-With": "XMLHttpRequest" },
      });
      if (!response.ok) throw new Error("Chargement impossible");
      const html = await response.text();
      const documentFragment = new DOMParser().parseFromString(html, "text/html");
      const nextGrid = documentFragment.querySelector("[data-directory-grid]");
      const nextButton = documentFragment.querySelector("[data-load-more]");
      if (nextGrid) {
        const knownIds = new Set(
          [...directoryGrid.querySelectorAll("[data-grid-card]")]
            .map((card) => card.dataset.workerId),
        );
        [...nextGrid.children].forEach((card) => {
          if (knownIds.has(card.dataset.workerId)) return;
          knownIds.add(card.dataset.workerId);
          directoryGrid.append(card);
        });
        refreshDiscoveryLinks();
        bindShareButtons(directoryGrid);
      }
      if (nextButton) {
        loadMoreButton.href = nextButton.href;
        loadMoreButton.textContent = previousLabel;
      } else {
        loadMoreButton.remove();
      }
    } catch (error) {
      loadMoreButton.textContent = "Réessayer";
    } finally {
      loadingMore = false;
    }
  };

  if ("IntersectionObserver" in window) {
    const observer = new IntersectionObserver((entries) => {
      if (entries.some((entry) => entry.isIntersecting)) {
        loadNextDirectoryPage();
      }
    }, { rootMargin: "300px 0px" });
    observer.observe(loadMoreButton);
  }
  loadMoreButton.addEventListener("click", (event) => {
    event.preventDefault();
    loadNextDirectoryPage();
  });
}

document.addEventListener("click", (event) => {
  const link = event.target instanceof Element
    ? event.target.closest("[data-vertical-profile], [data-preserve-grid-scroll]")
    : null;
  if (link) sessionStorage.setItem("proxa-grid-scroll", String(window.scrollY));
});

if (directoryGrid) {
  const savedGridScroll = Number(sessionStorage.getItem("proxa-grid-scroll") || 0);
  if (savedGridScroll > 0) {
    requestAnimationFrame(() => window.scrollTo(0, savedGridScroll));
  }
}

const verticalDiscovery = document.querySelector("[data-vertical-discovery]");
if (verticalDiscovery && !history.state?.verticalDiscovery) {
  history.replaceState({ verticalDiscovery: true }, "", window.location.href);
}
const bindVerticalSwipe = (section) => {
  if (!section) return;
  let touchStartY = null;
  section.addEventListener("touchstart", (event) => {
    if (!event.target.closest(".vertical-profile-cover")) return;
    touchStartY = event.changedTouches[0].clientY;
  }, { passive: true });
  section.addEventListener("touchend", (event) => {
    if (touchStartY === null) return;
    const distance = touchStartY - event.changedTouches[0].clientY;
    touchStartY = null;
    if (Math.abs(distance) < 70) return;
    const target = distance > 0
      ? section.querySelector(".vertical-nav-button.next")
      : section.querySelector(".vertical-nav-button.previous");
    if (target) target.click();
  }, { passive: true });
};

if (verticalDiscovery) bindVerticalSwipe(verticalDiscovery);

const loadVerticalProfile = async (url, addHistoryEntry) => {
  const current = document.querySelector("[data-vertical-discovery]");
  if (!current) return false;
  const response = await fetch(url, {
    headers: { "X-Requested-With": "XMLHttpRequest" },
  });
  if (!response.ok) return false;
  const page = new DOMParser().parseFromString(await response.text(), "text/html");
  const next = page.querySelector("[data-vertical-discovery]");
  if (!next) return false;
  current.replaceWith(next);
  document.title = page.title;
  if (addHistoryEntry) history.pushState({ verticalDiscovery: true }, "", url);
  bindVerticalSwipe(next);
  window.scrollTo({ top: 0, behavior: "smooth" });
  next.querySelector("h1")?.focus({ preventScroll: true });
  return true;
};

let verticalNavigationPending = false;
document.addEventListener("click", async (event) => {
  const link = event.target instanceof Element
    ? event.target.closest("[data-vertical-discovery] .vertical-nav-button")
    : null;
  if (!link || event.defaultPrevented || event.button !== 0
      || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
  event.preventDefault();
  if (verticalNavigationPending) return;
  verticalNavigationPending = true;
  try {
    if (!await loadVerticalProfile(link.href, true)) window.location.assign(link.href);
  } catch (error) {
    window.location.assign(link.href);
  } finally {
    verticalNavigationPending = false;
  }
});

document.addEventListener("keydown", (event) => {
  const section = document.querySelector("[data-vertical-discovery]");
  if (!section || ["INPUT", "TEXTAREA", "SELECT"].includes(event.target.tagName)
      || event.target.isContentEditable) return;
  if (event.key !== "ArrowUp" && event.key !== "ArrowDown") return;
  const target = event.key === "ArrowDown"
    ? section.querySelector(".vertical-nav-button.next")
    : section.querySelector(".vertical-nav-button.previous");
  if (target) {
    event.preventDefault();
    target.click();
  }
});

window.addEventListener("popstate", async (event) => {
  if (!event.state?.verticalDiscovery) return;
  try {
    if (!await loadVerticalProfile(window.location.href, false)) window.location.reload();
  } catch (error) {
    window.location.reload();
  }
});
