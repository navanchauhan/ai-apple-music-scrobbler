// Keep MusicKit's authorization call in the original click gesture.
const form = document.querySelector("#music");
const button = document.querySelector("#apple");
const statusLine = document.querySelector("#music-status");
const cancel = document.querySelector("#music-cancel");
// iPadOS can report a desktop Mac user agent.
const touchApple = /iPad|iPhone|iPod/.test(navigator.userAgent) ||
  (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
const script = document.createElement("script");
script.src = "https://js-cdn.music.apple.com/musickit/v3/musickit.js";
const failed = () => {
  statusLine.textContent = "MusicKit could not load. Reload the page to retry.";
};
script.onerror = failed;
document.addEventListener("musickitloaded", async () => {
  try {
    await MusicKit.configure({
      developerToken: form.dataset.token,
      app: { name: "Needle", build: "1.0" },
    });
    connect(MusicKit.getInstance());
  } catch {
    failed();
  }
}, { once: true });
document.head.append(script);

function connect(kit) {
  let reset = button.textContent.trim() === "Reconnect";
  let active;
  button.disabled = false;

  function finish(attempt, message) {
    if (active !== attempt) return;
    clearTimeout(attempt.timeout);
    clearTimeout(attempt.noWindow);
    clearInterval(attempt.poll);
    active = null;
    cancel.hidden = true;
    button.disabled = false;
    button.textContent = "Try again";
    statusLine.textContent = message;
  }

  function send(attempt, token) {
    if (active !== attempt || typeof token !== "string" || !token.trim()) return false;
    finish(attempt, "Checking your listening history…");
    button.disabled = true;
    button.textContent = "Connecting…";
    form.elements.namedItem("token").value = token;
    form.requestSubmit();
    return true;
  }

  cancel.onclick = () => {
    if (!active) return;
    const popup = active.popup;
    finish(active, "Connection canceled.");
    popup?.close();
  };

  button.onclick = async () => {
    if (active) {
      active.popup?.focus();
      return;
    }
    const attempt = {};
    active = attempt;
    button.disabled = true;
    cancel.hidden = false;
    attempt.timeout = setTimeout(() => {
      finish(attempt, "Apple Music did not respond. Check for an Apple Music tab, then try again.");
    }, 90000);
    try {
      if (reset && kit.isAuthorized) {
        statusLine.textContent = "Resetting Apple Music authorization…";
        await kit.unauthorize();
        if (active !== attempt) return;
        reset = false;
        finish(attempt, "Ready to authorize again.");
        button.textContent = "Connect";
        return;
      }
      if (kit.isAuthorized && send(attempt, kit.musicUserToken)) return;
      statusLine.textContent = "Finish signing in on the Apple Music tab, then return here.";
      // MusicKit v3 does not reject its promise if window.open returns null.
      // Observe only the synchronous open call, leaving the SDK in charge of
      // the URL, origin checks and token exchange. Restore before awaiting.
      const open = window.open;
      let result;
      try {
        window.open = function (...args) {
          // Safari on iPad should open a normal tab, without MusicKit's
          // desktop window sizing. Preserve the SDK's target and opener.
          const popup = open.apply(window, touchApple ? args.slice(0, 2) : args);
          attempt.popup = popup;
          return popup;
        };
        result = kit.authorize();
      } finally {
        window.open = open;
      }
      if (attempt.popup === null) {
        Promise.resolve(result).catch(() => {});
        finish(attempt, touchApple
          ? "Safari blocked the Apple Music tab. Allow pop-ups for Needle and try again."
          : "The Apple Music window was blocked. Allow pop-ups for this site, then try again.");
        return;
      }
      if (attempt.popup) {
        button.disabled = false;
        button.textContent = "Show Apple Music";
      } else {
        attempt.noWindow = setTimeout(() => {
          if (active === attempt)
            finish(attempt, "No Apple Music tab opened. Try again, or reload this page to refresh MusicKit.");
        }, 8000);
      }
      // MusicKit can expose a valid user token while its storefront request
      // is still pending. The server validates it before saving the connection.
      attempt.poll = setInterval(() => {
        if (kit.isAuthorized && send(attempt, kit.musicUserToken)) return;
        if (attempt.popup?.closed) {
          attempt.closedAt ??= Date.now();
          if (Date.now() - attempt.closedAt > 3000)
            finish(attempt, "The Apple Music window closed without returning permission. Try again.");
        }
      }, 400);
      const value = await result;
      if (active !== attempt) return;
      if (!send(attempt, value) && !send(attempt, kit.musicUserToken))
        finish(attempt, "Apple Music did not return a user token. Try again.");
    } catch {
      finish(attempt, "MusicKit did not finish authorization. Allow the Apple Music pop-up and try again.");
    }
  };
}
