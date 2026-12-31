"use strict";

// Theme: follows the system until the visitor chooses.
document.querySelector(".theme").addEventListener("click", () => {
  const root = document.documentElement;
  const dark = root.dataset.theme
    ? root.dataset.theme === "dark"
    : matchMedia("(prefers-color-scheme: dark)").matches;
  root.dataset.theme = dark ? "light" : "dark";
  try { localStorage.setItem("theme", root.dataset.theme); } catch { /* private mode */ }
});

// Bench: each app remembers its place in the phone, just like the real program.
const bench = document.querySelector(".bench");
const still = matchMedia("(prefers-reduced-motion: reduce)");
const status = bench.querySelector("[role=status]");
const undo = bench.querySelector(".undo");
const spaces = [...bench.querySelectorAll(".tray .slot")];
const apps = [...bench.querySelectorAll(".app:not([data-keep])")];
const homes = new Map(apps.map((app) => [app, app.parentElement]));
let touched = false;

const isOut = (app) => app.parentElement !== homes.get(app);

function move(app, target) {
  const from = app.getBoundingClientRect();
  const focused = document.activeElement === app;
  target.append(app);
  if (focused) app.focus({ preventScroll: true });
  app.setAttribute("aria-pressed", String(isOut(app)));
  if (still.matches) return;
  const to = app.getBoundingClientRect();
  app.animate(
    [{ transform: `translate(${from.x - to.x}px, ${from.y - to.y}px)` }, { transform: "none" }],
    { duration: 380, easing: "cubic-bezier(.2, .8, .2, 1)" },
  );
}

function report(restored = false) {
  const count = apps.filter(isOut).length;
  undo.disabled = count === 0;
  if (count === 0) status.textContent = restored ? bench.dataset.restored : status.textContent;
  else status.textContent = count === 1 ? bench.dataset.one : bench.dataset.many.replace("{n}", count);
}

function toggle(app) {
  if (isOut(app)) move(app, homes.get(app));
  else move(app, spaces.find((space) => !space.firstElementChild));
  report(true);
}

bench.addEventListener("click", (event) => {
  const app = event.target.closest(".app");
  if (!app) return;
  touched = true;
  if ("keep" in app.dataset) status.textContent = bench.dataset.keep;
  else toggle(app);
});

undo.addEventListener("click", () => {
  apps.filter(isOut).forEach((app) => move(app, homes.get(app)));
  report(true);
});

// One demonstration on load, unless the visitor got there first.
if (!still.matches) {
  ["demo", "game"].forEach((name, index) => setTimeout(() => {
    const app = apps.find((item) => item.dataset.app === name);
    if (!touched && !isOut(app)) {
      move(app, spaces.find((space) => !space.firstElementChild));
      undo.disabled = false;
    }
  }, 900 + index * 450));
}
