// Reload the candidate list when an application arrives or changes.
const url = document.currentScript.dataset.url;
let last = null;
async function check() {
  try {
    const response = await fetch(url, { redirect: "error" });
    const text = await response.text();
    if (last !== null && text !== last) location.reload();
    last = text;
  } catch (error) { /* offline or logged out: try again later */ }
}
check();
setInterval(check, 5000);
