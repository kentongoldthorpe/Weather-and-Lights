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
  const slides = event.submitter?.hasAttribute("formaction");
  progress.value = slides ? "Making the slides. They will download shortly." : "Getting the data…";
  if (slides) setTimeout(() => { progress.value = ""; }, 8000);
  try {
    const place = Object.fromEntries(PLACE.map((name) => [name, form.elements[name].value]));
    localStorage.setItem("place", JSON.stringify(place));
  } catch { /* as above */ }
});

// Going back shows the page as it was left, message included.
window.addEventListener("pageshow", () => { progress.value = ""; });
