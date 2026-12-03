let installer;
const install = document.querySelector("#install");
const update = document.querySelector("#update");
window.addEventListener("beforeinstallprompt", event => {
    event.preventDefault();
    installer = event;
    install.hidden = false;
});
install.onclick = async () => {
    if (!installer) return;
    await installer.prompt();
    installer = undefined;
    install.hidden = true;
};
if ("serviceWorker" in navigator) {
    let reloading = false;
    navigator.serviceWorker.register("/service-worker.js").then(registration => {
        const offer = () => {
            if (!registration.waiting || !navigator.serviceWorker.controller) return;
            update.hidden = false;
            update.onclick = () => {
                reloading = true;
                registration.waiting?.postMessage("activate_update");
            };
        };
        offer();
        registration.addEventListener("updatefound", () => registration.installing?.addEventListener("statechange", offer));
    }).catch(() => {});
    navigator.serviceWorker.addEventListener("controllerchange", () => { if (reloading) location.reload(); });
}
