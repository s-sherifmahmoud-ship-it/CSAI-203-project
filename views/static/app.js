// Progressive touches only: every page also works with JavaScript turned off.

// Picking another log/dashboard date shows that day's totals.
document.querySelectorAll("[data-reload], [data-goto]").forEach((input) => {
  input.addEventListener("change", () => {
    if (!input.value || input.value < input.min || input.value > input.max) return;
    const base = input.dataset.goto || location.pathname;
    location.href = base + "?date=" + input.value;
  });
});

// Typing in a sleep box selects the matching option.
document.querySelectorAll("[data-selects]").forEach((input) => {
  input.addEventListener("input", () => {
    document.getElementById(input.dataset.selects).checked = true;
  });
});

// Ask before resetting or deleting.
document.querySelectorAll("form[data-confirm]").forEach((form) => {
  form.addEventListener("submit", (event) => {
    if (!window.confirm(form.dataset.confirm)) event.preventDefault();
  });
});

// Count down while an account is locked.
const locked = document.querySelector("form[data-lock-seconds]");
if (locked) {
  const button = locked.querySelector("button");
  const note = locked.querySelector("[data-countdown]");
  let left = Number(locked.dataset.lockSeconds);
  button.disabled = true;
  const tick = () => {
    if (left <= 0) {
      button.disabled = false;
      note.textContent = "You can try to log in again.";
      return;
    }
    const seconds = String(left % 60).padStart(2, "0");
    note.textContent = `Too many failed attempts. Locked for ${Math.floor(left / 60)}m ${seconds}s.`;
    left -= 1;
    setTimeout(tick, 1000);
  };
  tick();
}

// FR-17: background check every 30 seconds while a page is open.
function postForm(url) {
  const body = new FormData();
  body.append("csrf_token", window.CSRF || "");
  return fetch(url, { method: "POST", body: body });
}

function showReminderPopup(reminder) {
  const overlay = document.createElement("div");
  overlay.className = "modal-overlay";
  overlay.innerHTML = `<div class="modal" role="alertdialog" aria-label="Reminder">
    <h2>Reminder</h2>
    <p><strong>${reminder.title}</strong></p>
    <p class="hint">${reminder.category} - due ${reminder.time}</p>
    <div class="row">
      <button class="button primary" data-act="done">Done</button>
      <button class="button" data-act="snooze">Snooze 10 minutes</button>
    </div></div>`;
  document.body.appendChild(overlay);
  overlay.addEventListener("click", (event) => {
    const action = event.target.dataset && event.target.dataset.act;
    if (!action) return;
    postForm(`/reminders/${reminder.id}/${action}`);
    overlay.remove();
  });
}

if (window.CSRF) {
  setInterval(async () => {
    try {
      const response = await fetch("/reminders/poll");
      if (!response.ok) return;
      const payload = await response.json();
      if (payload.missed && payload.missed.length && !document.querySelector(".missed-list")) {
        const note = document.createElement("p");
        note.className = "notice warn";
        note.setAttribute("role", "status");
        note.textContent = "Missed while closed: " + payload.missed.map((r) => r.title).join(", ");
        document.querySelector("main").prepend(note);
      }
      (payload.due || []).forEach(showReminderPopup);
    } catch (_error) { /* offline or logged out: keep quiet */ }
  }, 30000);
}

// FR-15: save the inline SVG chart as a PNG image.
const savePng = document.getElementById("save-png");
if (savePng) {
  savePng.addEventListener("click", () => {
    const holder = document.getElementById("chart-holder");
    const svg = holder.querySelector("svg");
    const serialized = new XMLSerializer().serializeToString(svg);
    const image = new Image();
    const url = URL.createObjectURL(new Blob([serialized], { type: "image/svg+xml" }));
    image.onload = () => {
      const canvas = document.createElement("canvas");
      canvas.width = 1440;
      canvas.height = 680;
      const context = canvas.getContext("2d");
      context.fillStyle = "#ffffff";
      context.fillRect(0, 0, canvas.width, canvas.height);
      context.drawImage(image, 0, 0, canvas.width, canvas.height);
      URL.revokeObjectURL(url);
      const link = document.createElement("a");
      link.download = `${holder.dataset.title || "chart"}.png`;
      link.href = canvas.toDataURL("image/png");
      link.click();
    };
    image.src = url;
  });
}
