const playing = document.getElementById("playing");
let timer, pending, previous = "";

async function refresh() {
  clearTimeout(timer);
  pending?.abort();
  if (document.hidden) return;
  const request = pending = new AbortController();
  let html = "";
  try {
    const response = await fetch("/api/playing", {signal: request.signal, redirect: "error"});
    if (response.status === 200) html = await response.text();
  } catch {
    // Clear stale playback if the connection drops.
  }
  if (request.signal.aborted) return;
  if (html !== previous) {
    playing.innerHTML = html;
    previous = html;
    const art = playing.querySelector("img");
    art?.addEventListener("error", () => art.remove());
  }
  timer = setTimeout(refresh, 5000);
}

document.addEventListener("visibilitychange", refresh);
refresh();
