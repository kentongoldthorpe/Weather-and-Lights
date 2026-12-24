// The page works without this. It shows progress, and remembers the last place.
const form = document.querySelector("form");
const progress = document.querySelector("#progress");
const PLACE = ["lat", "lon", "time_zone"];

try {
  const saved = JSON.parse(localStorage.getItem("place")) ?? {};
  const isNew = PLACE.every((name) => !form.elements[name].value);
  if (isNew) PLACE.forEach((name) => { form.elements[name].value = saved[name] ?? ""; });
} catch { /* storage can be blocked, which only means typing the place again */ }

const lightPage = document.querySelector("#light-page");
try {
  lightPage.checked = localStorage.getItem("light-page") === "yes";
  lightPage.addEventListener("change", () => {
    localStorage.setItem("light-page", lightPage.checked ? "yes" : "no");
  });
} catch { /* as above */ }

form.addEventListener("submit", (event) => {
  const slides = event.submitter?.getAttribute("formaction") === "/slides";
  progress.value = slides ? "Making the slides. They will download shortly." : "Getting the data…";
  if (slides) setTimeout(() => { progress.value = ""; }, 8000);
  try {
    const place = Object.fromEntries(PLACE.map((name) => [name, form.elements[name].value]));
    localStorage.setItem("place", JSON.stringify(place));
  } catch { /* as above */ }
});

// Going back shows the page as it was left, message included.
window.addEventListener("pageshow", () => { progress.value = ""; });

// Edits replace the original only after a clear yes. The server checks for it too.
const data = document.querySelector("#data");
if (data) {
  const dialog = data.querySelector("dialog");
  const says = data.querySelector("output");
  let submitter = null;

  const replacing = () => [...data.querySelectorAll("[data-original]")].filter((cell) => {
    const typed = cell.value.trim();
    const { original, typed: before } = cell.dataset;
    return original && typed && typed !== before && typed !== original;
  });

  data.addEventListener("submit", (event) => {
    const confirmed = data.querySelector("input[type=hidden][name=confirmed]");
    const edits = event.submitter?.name === "remove" ? [] : replacing();
    if (edits.length && submitter !== event.submitter) {
      event.preventDefault();
      submitter = event.submitter;
      dialog.querySelector("ul").replaceChildren(...edits.map((cell) => {
        const item = document.createElement("li");
        item.textContent = `${cell.getAttribute("aria-label")}: ${cell.dataset.original} → ${cell.value.trim()}`;
        return item;
      }));
      dialog.showModal();
      return;
    }
    submitter = null;
    confirmed.value = "yes";
    const saving = event.submitter?.hasAttribute("formaction");
    says.value = saving ? "Making the file. It will download shortly." : "Updating the charts…";
    if (saving) setTimeout(() => { says.value = ""; }, 8000);
  });

  dialog.addEventListener("click", (event) => {
    if (event.target.value === "no") dialog.close();
    if (event.target.value !== "yes") return;
    const button = submitter;
    dialog.close("yes");
    submitter = button;
    data.requestSubmit(button);
  });
  dialog.addEventListener("close", () => {
    if (dialog.returnValue !== "yes") submitter = null;
    dialog.returnValue = "";
  });
  window.addEventListener("pageshow", () => { says.value = ""; });
}
