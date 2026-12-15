// ==UserScript==
// @name         FACEIT big Watch demo button for faceit_fetch.py
// @namespace    cs-improvement-suggestor
// @version      5
// @description  On a match room opened by faceit_fetch.py --open, turns Watch demo into a full-screen button; closes the tab after your click.
// @match        https://www.faceit.com/*
// @run-at       document-start
// @inject-into  content
// @grant        window.close
// ==/UserScript==

// Only restyles: the click, and FACEIT's Cloudflare check behind it, stay yours. Acts only on rooms opened with
// #getdemo, so normal browsing is untouched. Styles go on the elements themselves, not in a <style> tag, which
// FACEIT's Content Security Policy can block; @inject-into content keeps the script itself clear of it.
(function () {
  "use strict";
  const KEY = "getdemo";
  if (location.hash === "#" + KEY) sessionStorage.setItem(KEY, "1");
  if (!sessionStorage.getItem(KEY) || !location.pathname.includes("/room/")) return;
  const log = (...a) => console.info("getdemo:", ...a);
  log("running");

  const BIG = {
    position: "fixed", top: "0", left: "0", width: "100vw", height: "100vh", "z-index": "2147483000",
    display: "flex", "align-items": "center", "justify-content": "center", "font-size": "96px",
    background: "#ff5500", color: "#fff", "border-radius": "0", margin: "0",
  };

  function setStyles(el, styles) {
    for (const [name, value] of Object.entries(styles)) el.style.setProperty(name, value, "important");
  }

  // Closes the tab once the download has had time to start: 8 s with no Cloudflare check on screen. A check you have
  // to answer keeps the tab open until it's done.
  function closeWhenStarted() {
    let quiet = 0;
    const check = setInterval(() => {
      const challenge = [...document.querySelectorAll("iframe[src*='challenges.cloudflare.com']")].some(
        (f) => f.getBoundingClientRect().height > 0,
      );
      quiet = challenge ? 0 : quiet + 1;
      if (quiet >= 8) {
        clearInterval(check);
        log("closing tab");
        window.close();
      }
    }, 1000);
  }

  // The label is <span class="Finished__InlineText-...">Watch demo</span>; style its button. FACEIT's page re-renders,
  // so this runs again until the click.
  let styled = null;
  const timer = setInterval(() => {
    const label = [...document.querySelectorAll("span")].find((e) => /^watch\s*demo$/i.test(e.textContent.trim()));
    const button = label && (label.closest("button, a, [role=button]") || label);
    if (!button || button === styled) return;
    styled = button;
    // FACEIT's <main> has contain: layout paint, which pins a fixed child to <main> and clips it.
    const main = button.closest("main");
    if (main) main.style.setProperty("contain", "none", "important");
    setStyles(button, BIG);
    button.querySelectorAll("*").forEach((e) => e.style.setProperty("font-size", "96px", "important"));
    log("big button on", button.className);
    button.addEventListener("click", () => {
      sessionStorage.removeItem(KEY);
      clearInterval(timer);
      Object.keys(BIG).forEach((name) => button.style.removeProperty(name));
      closeWhenStarted();
    }, { once: true });
  }, 500);
})();
