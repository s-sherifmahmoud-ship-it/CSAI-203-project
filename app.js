// Small touches only: every page also works with JavaScript turned off.

// Picking another log date shows that day's totals.
document.querySelectorAll("[data-reload]").forEach((input) => {
  input.addEventListener("change", () => {
    if (input.value && input.value >= input.min && input.value <= input.max) {
      location.href = location.pathname + "?date=" + input.value;
    }
  });
});

// Typing in a sleep box selects the matching option.
document.querySelectorAll("[data-selects]").forEach((input) => {
  input.addEventListener("input", () => {
    document.getElementById(input.dataset.selects).checked = true;
  });
});

// Ask before resetting.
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

// Upgrade the achievement popup to a real modal dialog.
const badgeDialog = document.getElementById("badge-dialog");
if (badgeDialog && badgeDialog.showModal) {
  badgeDialog.close();
  badgeDialog.showModal();
}

// Reminders: ask the server every 30 seconds and show a popup for each one that is due.
const reminderUrl = document.body.dataset.remindersUrl;
const reminderDialog = document.getElementById("reminder-dialog");
if (reminderUrl && reminderDialog && reminderDialog.showModal) {
  const waiting = [];
  let current = null;

  const showNext = () => {
    if (current || waiting.length === 0) return;
    current = waiting.shift();
    document.getElementById("reminder-text").textContent = current.title + " (" + current.time + ")";
    document.getElementById("reminder-note").textContent = current.category === "Medication"
      ? "This reminder only shows the text you wrote. It is not medical advice." : "";
    reminderDialog.showModal();
  };

  const answer = async (action) => {
    const body = new FormData();
    body.append("csrf_token", document.body.dataset.csrf);
    body.append("action", action);
    try {
      await fetch("/reminders/" + current.id + "/respond", {
        method: "POST", body, headers: { "X-Requested-With": "fetch" }, credentials: "same-origin" });
    } catch (error) { /* the next check will try again */ }
    reminderDialog.close();
    current = null;
    showNext();
  };

  reminderDialog.querySelectorAll("[data-reminder-action]").forEach((button) => {
    button.addEventListener("click", () => answer(button.dataset.reminderAction));
  });

  const check = async () => {
    try {
      const response = await fetch(reminderUrl, { headers: { Accept: "application/json" }, credentials: "same-origin" });
      if (!response.ok) return;
      (await response.json()).forEach((item) => waiting.push(item));
      showNext();
    } catch (error) { /* offline for a moment: try again at the next check */ }
  };

  check();
  setInterval(check, Number(document.body.dataset.pollSeconds || 30) * 1000);
}
