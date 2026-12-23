// DOM helpers, the API, icons, dialogs and the toast.

export const $ = (sel, root = document) => root.querySelector(sel);

// `children` are nodes and strings. null and false are left out.
export function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "onclick") node.addEventListener("click", v);
    else if (v != null && v !== false) node.setAttribute(k, v === true ? "" : v);
  }
  node.append(...children.filter((c) => c != null && c !== false));
  return node;
}

export async function api(method, path, body) {
  const res = await fetch(`api/${path}`, {
    method,
    headers: body ? { "Content-Type": "application/json" } : {},
    body: body ? JSON.stringify(body) : undefined,
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error ?? `status ${res.status}`);
  return data;
}

// "23 Dec", with the year when it isn't this one. A date can be only a year.
export function formatDate(iso, { alwaysYear = false } = {}) {
  if (iso.length === 4) return iso;
  const thisYear = iso.slice(0, 4) === String(new Date().getFullYear());
  return new Date(`${iso.slice(0, 10)}T12:00:00`).toLocaleDateString("en-GB", {
    day: "numeric",
    month: "short",
    ...(alwaysYear || !thisYear ? { year: "numeric" } : {}),
  });
}

const ICONS = {
  playing: '<path d="M8 5.5v13l10.5-6.5z"/>',
  next: '<path d="M12 19V6M6 11.5 12 5.5l6 6"/>',
  paused: '<path d="M9 6v12M15 6v12"/>',
  backlog: '<path d="M9 7h11M9 12h11M9 17h11M4.5 7h.01M4.5 12h.01M4.5 17h.01"/>',
  played: '<path d="m5 12.5 4.5 4.5L19 7.5"/>',
  dropped: '<path d="m7 7 10 10M17 7 7 17"/>',
  add: '<path d="M12 5v14M5 12h14"/>',
  inspiration: '<path d="M12 3.5 14 10l6.5 2-6.5 2-2 6.5-2-6.5-6.5-2L10 10z"/>',
  search: '<circle cx="11" cy="11" r="6"/><path d="m20 20-4.5-4.5"/>',
  options: '<path d="M4 7h9M19 7h1M4 17h1M11 17h9"/><circle cx="16" cy="7" r="2.5"/><circle cx="8" cy="17" r="2.5"/>',
  close: '<path d="m6 6 12 12M18 6 6 18"/>',
  remove: '<path d="M5 7h14M10 7V4.5h4V7M7 7l.8 12.5h8.4L17 7"/>',
  grip: '<path d="M5 9h14M5 15h14"/>',
  chevron: '<path d="m7 10 5 5 5-5"/>',
};

export function icon(name) {
  const span = el("span", { class: `icon icon-${name}`, "aria-hidden": "true" });
  span.innerHTML = `<svg viewBox="0 0 24 24">${ICONS[name]}</svg>`;
  return span;
}

// Dialogs. Each open one has a history entry, so the phone's back gesture
// closes it. `open` holds them, the topmost last.

const open = [];
history.replaceState({ depth: 0 }, "");

export function openDialog(dialog, onClose) {
  open.push({ dialog, onClose });
  history.pushState({ depth: open.length }, "");
  dialog.showModal();
  dialog.scrollTop = 0;
  // Focus the dialog itself, so that no button starts with a focus ring.
  dialog.focus();
}

// Closes the topmost dialog.
export function closeDialog() {
  if (open.length) history.back();
}

window.addEventListener("popstate", (e) => {
  while (open.length > (e.state?.depth ?? 0)) {
    const { dialog, onClose } = open.pop();
    dialog.close();
    onClose?.();
    // The browser gives the focus back to the button that opened the dialog,
    // with a focus ring that only makes sense for a keyboard.
    document.activeElement?.blur();
  }
});

for (const dialog of document.querySelectorAll("dialog")) {
  dialog.addEventListener("click", (e) => {
    if (e.target === dialog || e.target.closest("[data-close]")) closeDialog();
  });
  dialog.addEventListener("cancel", (e) => {
    e.preventDefault();
    closeDialog();
  });
}

// `undo`, if given, puts an Undo button in the toast.
let toastTimer;
export function toast(message, undo) {
  const t = $("#toast");
  const hide = () => t.classList.remove("show");
  // What's outside an open dialog is behind it and can't be tapped.
  (open.at(-1)?.dialog ?? document.body).append(t);
  t.replaceChildren(el("span", {}, message));
  if (undo) {
    t.append(el("button", { onclick: () => (hide(), undo()) }, "Undo"));
  }
  t.getBoundingClientRect(); // So that it slides in after moving.
  t.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(hide, undo ? 5000 : 2500);
}
