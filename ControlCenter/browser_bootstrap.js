// The fragment is never part of the HTTP request. Remove it before the exchange.
const token = location.hash.slice(1);
history.replaceState(null, "", location.pathname);
if (token) {
    fetch(document.body.dataset.session, {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({token}),
        credentials: "same-origin"
    }).then(response => {
        if (response.ok) location.replace("/");
        else document.querySelector("p").textContent = "Session unavailable. Open the browser from Control Center again.";
    }).catch(() => {
        document.querySelector("p").textContent = "Connection failed. Open the browser from Control Center again.";
    });
} else {
    document.querySelector("p").textContent = "Open this browser from the unlocked Control Center.";
}
