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
