// Fidelity · Poort. Een gesprek van die foon na die skootrekenaar. Geen afstandsoproepe buite ./api nie.
(function () {
  "use strict";

  var PERK = { boodskappe: 7, gebruiker: 800, totaal: 3600 };
  var SLEUTEL_NAAM = "poort-sleutel";
  var NAME = { small: "Klein", sol: "Sol" };

  var $ = function (id) { return document.getElementById(id); };
  var lys = $("poort-messages"), invoer = $("poort-input"), stuur = $("poort-send"), stop = $("poort-stop");
  var stand = $("poort-status"), teller = $("poort-count"), solLet = $("poort-sol-notice"), gesnoei = $("poort-trimmed");
  var enkodeer = new TextEncoder();
  var grepe = function (s) { return enkodeer.encode(s).length; };

  // ---- Koppel: die sleutel kom in die URL-fragment, word dadelik verwyder en net vir hierdie sessie gehou.
  var sleutel = null;
  (function koppel() {
    var m = /(?:^#|&)k=([A-Za-z0-9_-]{16,256})(?:&|$)/.exec(location.hash || "");
    if (location.hash) history.replaceState(null, "", location.pathname + location.search);
    if (m) {
      sleutel = m[1];
      try { sessionStorage.setItem(SLEUTEL_NAAM, sleutel); } catch (e) { /* net in die geheue */ }
      return;
    }
    try { sleutel = sessionStorage.getItem(SLEUTEL_NAAM); } catch (e) { sleutel = null; }
  })();

  // ---- Die gesprek leef net hier in die geheue.
  // Elke beurt: { user, route, state: "busy"|"done"|"failed"|"stopped", answer, answerRoute }
  var beurte = [];
  var beheer = null; // AbortController van die beurt wat loop
  var beskikbaar = { small: false, sol: false };

  function staan(toestand, teks) { stand.dataset.state = toestand; stand.textContent = teks; }
  function roete() { var r = document.querySelector('input[name="route"]:checked'); return r ? r.value : "small"; }

  // ---- Wat gaan saam: net voltooide pare, die oudste eerste weggelaat, plus die nuwe vraag.
  function boupakket(nuut) {
    var pare = beurte.filter(function (b) { return b.state === "done"; })
      .map(function (b) { return [{ role: "user", content: b.user }, { role: "assistant", content: b.answer }]; });
    var weg = 0;
    var meer = function () {
      var n = pare.length * 2 + 1;
      var t = grepe(nuut);
      pare.forEach(function (p) { t += grepe(p[0].content) + grepe(p[1].content); });
      return n > PERK.boodskappe || t > PERK.totaal;
    };
    while (pare.length && meer()) { pare.shift(); weg++; }
    var boodskappe = [];
    pare.forEach(function (p) { boodskappe.push(p[0], p[1]); });
    boodskappe.push({ role: "user", content: nuut });
    return { messages: boodskappe, weggelaat: weg };
  }

  function wysOorSol() {
    var nuut = invoer.value.trim();
    var p = boupakket(nuut || " ");
    if (roete() === "sol") {
      var ou = p.messages.length - 1;
      solLet.textContent = (ou
        ? "Sol kry jou boodskap en die laaste " + ou + " boodskappe uit voltooide beurte."
        : "Net hierdie boodskap gaan na Sol.") +
        (beskikbaar.small ? " Daarna is Klein weer gekies." : " Kies Sol weer vir die volgende beurt.");
      solLet.hidden = false;
    } else {
      solLet.hidden = true;
    }
    if (p.weggelaat) {
      gesnoei.textContent = p.weggelaat === 1
        ? "Een ouer beurt gaan nie saam nie, sodat die boodskap binne die perk bly."
        : p.weggelaat + " ouer beurte gaan nie saam nie, sodat die boodskap binne die perk bly.";
      gesnoei.hidden = false;
    } else {
      gesnoei.hidden = true;
    }
  }

  function telGrepe() {
    var n = grepe(invoer.value.trim());
    teller.textContent = n + " / " + PERK.gebruiker + " grepe";
    teller.dataset.over = n > PERK.gebruiker ? "true" : "false";
    regStuur();
    wysOorSol();
  }

  function regStuur() {
    var n = grepe(invoer.value.trim());
    var r = roete();
    $("kaart-kies").disabled = !!beheer || !sleutel || !beskikbaar[r];
    stuur.disabled = !!beheer || !sleutel || n === 0 || n > PERK.gebruiker || !beskikbaar[r];
  }

  // ---- Teken die gesprek, net met textContent.
  function teken() {
    $("poort-empty").hidden = beurte.length > 0;
    Array.prototype.slice.call(lys.querySelectorAll(".boodskap")).forEach(function (e) { e.remove(); });
    beurte.forEach(function (b, i) {
      lys.appendChild(bel("user", b.state, "Jy, aan " + NAME[b.route], b.user, i));
      if (b.state === "busy") lys.appendChild(bel("assistant", "busy", NAME[b.route] + " dink", "", i, true));
      else if (b.state === "done") lys.appendChild(bel("assistant", "done", "Antwoord van " + (NAME[b.answerRoute] || b.answerRoute), b.answer, i));
      else if (b.state === "stopped") lys.appendChild(bel("note", "stopped", "", "Gestop. Hierdie beurt gaan nie saam met die volgende een nie.", i));
      else if (b.state === "failed") lys.appendChild(bel("note", "failed", "", b.answer + " Hierdie beurt gaan nie saam met die volgende een nie.", i));
    });
    lys.scrollTop = lys.scrollHeight;
  }
  function bel(rol, toestand, wie, teks, i, besig) {
    var d = document.createElement("div");
    d.className = "boodskap";
    d.dataset.role = rol; d.dataset.state = toestand; d.dataset.turn = String(i);
    if (wie) {
      var w = document.createElement("span");
      w.className = "wie" + (besig ? " besig" : "");
      w.textContent = wie;
      d.appendChild(w);
    }
    if (teks) d.appendChild(document.createTextNode(teks));
    return d;
  }

  // ---- Stand van die skootrekenaar. Net op versoek, nooit vanself weer nie.
  function kyk() {
    if (!sleutel) {
      $("poort-pair").hidden = false;
      staan("unpaired", "Nie gekoppel nie");
      beskikbaar = { small: false, sol: false }; pasKeuses(); return;
    }
    $("poort-pair").hidden = true;
    staan("checking", "Kyk of die skootrekenaar antwoord");
    fetch("./api/status", { headers: { "Authorization": "Bearer " + sleutel }, cache: "no-store" })
      .then(function (r) {
        if (r.status === 401 || r.status === 403) throw Object.assign(new Error("sleutel"), { soort: "sleutel" });
        if (!r.ok) throw new Error("stand " + r.status);
        return r.json();
      })
      .then(function (j) {
        beskikbaar = { small: j && j.small === true, sol: j && j.sol === true };
        $("poort-offline").hidden = true;
        if (!beskikbaar.small && !beskikbaar.sol) staan("offline", "Gekoppel, maar albei is nou af");
        else staan("ready", !beskikbaar.small ? "Gekoppel. Kies Sol om te gesels" :
          beskikbaar.sol ? "Gekoppel · Klein en Sol" : "Gekoppel · Klein");
        pasKeuses();
      })
      .catch(function (e) {
        beskikbaar = { small: false, sol: false }; pasKeuses();
        if (e && e.soort === "sleutel") {
          staan("unpaired", "Die koppeling werk nie meer nie");
          $("poort-offline-text").textContent = "Die skootrekenaar ken hierdie sleutel nie. Maak die koppelskakel weer oop.";
        } else {
          staan("offline", "Die skootrekenaar antwoord nie");
          $("poort-offline-text").textContent = navigator.onLine === false
            ? "Die foon is van die netwerk af. Kyk weer as die Wi-Fi terug is."
            : "Die skootrekenaar antwoord nie. Is hy aan en op dieselfde netwerk?";
        }
        $("poort-offline").hidden = false;
      });
  }
  function pasKeuses() {
    $("poort-empty").querySelector("p").textContent = !beskikbaar.small
      ? (beskikbaar.sol ? "Kies Sol om jou boodskap te stuur." : "Jou gesprek begin sodra jy verbind is.")
      : beskikbaar.sol ? "Gesels met Klein op die skootrekenaar. Kies Sol as jy ’n tweede blik wil hê."
      : "Gesels met Klein op die skootrekenaar. Begin oor maak die gesprek hier skoon.";
    document.querySelectorAll('input[name="route"]').forEach(function (r) { r.disabled = !beskikbaar[r.value]; });
    kiesKlein();
    regStuur(); wysOorSol();
  }
  function kiesKlein() {
    document.querySelector('input[value="sol"]').checked = false;
    document.querySelector('input[value="small"]').checked = !!beskikbaar.small;
  }

  // ---- Een beurt. Geen outomatiese herhaling of terugval nie.
  function stuurBeurt() {
    var nuut = invoer.value.trim(), r = roete();
    if (beheer || !sleutel || !nuut || grepe(nuut) > PERK.gebruiker || !beskikbaar[r]) return;
    var pakket = boupakket(nuut);
    $("kaart-stand").hidden = true;
    var beurt = { user: nuut, route: r, state: "busy", answer: "", answerRoute: r };
    beurte.push(beurt);
    invoer.value = ""; invoer.style.height = ""; kiesKlein(); telGrepe();
    var hierdie = new AbortController();
    beheer = hierdie;
    stop.hidden = false; regStuur(); teken();
    fetch("./api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json", "Authorization": "Bearer " + sleutel },
      body: JSON.stringify({ route: r, messages: pakket.messages }),
      signal: hierdie.signal,
      cache: "no-store"
    })
      .then(function (res) {
        return res.text().then(function (t) {
          var j = null;
          try { j = JSON.parse(t); } catch (e) { j = null; }
          if (!res.ok) {
            var fout = j && typeof j.error === "string" && j.error.trim() ? j.error.trim().slice(0, 300)
              : res.status === 401 || res.status === 403 ? "Die skootrekenaar ken hierdie sleutel nie. Maak die koppelskakel weer oop."
              : "Die skootrekenaar kon nie antwoord nie (" + res.status + ").";
            throw Object.assign(new Error(fout), { boodskap: fout });
          }
          if (!j || j.route !== r || typeof j.answer !== "string" || !j.answer.trim()) throw Object.assign(new Error("vorm"), { boodskap: "Die antwoord kon nie aan dié model gekoppel word nie." });
          return j;
        });
      })
      .then(function (j) {
        if (beheer !== hierdie) return;
        beurt.state = "done";
        beurt.answer = j.answer;
        beurt.answerRoute = r;
      })
      .catch(function (e) {
        if (beheer !== hierdie) return;
        if (e && e.name === "AbortError") { beurt.state = "stopped"; return; }
        beurt.state = "failed";
        beurt.answer = e && e.boodskap ? e.boodskap
          : navigator.onLine === false ? "Die foon is van die netwerk af." : "Die skootrekenaar het nie geantwoord nie.";
      })
      .then(function () {
        if (beheer === hierdie) { beheer = null; stop.hidden = true; }
        regStuur(); wysOorSol(); teken();
      });
  }

  function stopBeurt() { if (beheer) beheer.abort(); }

  function begin() {
    $("kaart-stand").hidden = true;
    kaartNommer++;
    if (beheer) { var b = beheer; beheer = null; b.abort(); stop.hidden = true; }
    beurte = []; invoer.value = ""; invoer.style.height = ""; kiesKlein(); telGrepe(); teken();
    invoer.focus();
  }

  // ---- Knoppies, sleutels en raak.
  // Read a human-readable excerpt. This is not a trip, a ledger update or an automatic send.
  var kaartNommer = 0;
  $("kaart-kies").addEventListener("click", function () {
    $("kaart-lees").click();
  });
  $("kaart-lees").addEventListener("change", async function () {
    var file = this.files[0];
    this.value = "";
    if (!file) return;
    var nommer = ++kaartNommer, teks = invoer.value, info = $("kaart-stand");
    try {
      if (file.size > 16384) throw new Error();
      var kaart = JSON.parse(await file.text());
      if (nommer !== kaartNommer || beheer || teks !== invoer.value) return;
      var lyn = function (v) { return typeof v === "string" && !/[\u0000-\u001f\u202a-\u202e\u2066-\u2069]/.test(v); };
      if (kaart?.format !== "fidelity.reis/1" || !lyn(kaart.guest) || !kaart.guest.trim() ||
          !lyn(kaart.note) || !Array.isArray(kaart.seen) || !kaart.seen.every(lyn)) throw new Error();
      var woorde = kaart.seen.concat(kaart.note).map(function (s) { return s.trim(); }).filter(Boolean);
      if (!woorde.length) throw new Error();
      var konsep = (teks.trim() ? teks.trim() + "\n" : "") + "Poskaart van " + kaart.guest + " — “" + woorde.join(" · ") + "”";
      if (grepe(konsep) > PERK.gebruiker) throw new Error();
      invoer.value = konsep;
      invoer.dispatchEvent(new Event("input"));
      info.textContent = "Lees en verander jou konsep voor jy stuur. Die lêer bly hier.";
      invoer.focus();
    } catch {
      if (nommer !== kaartNommer) return;
      info.textContent = "Kies ’n fidelity.reis/1-poskaart van hoogstens 16 KiB. Die konsep moet binne 800 grepe pas.";
    }
    info.hidden = false;
  });
  $("poort-form").addEventListener("submit", function (e) { e.preventDefault(); stuurBeurt(); });
  invoer.addEventListener("keydown", function (e) {
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing && e.keyCode !== 229) { e.preventDefault(); stuurBeurt(); }
    else if (e.key === "Escape" && beheer) { e.preventDefault(); stopBeurt(); }
  });
  invoer.addEventListener("input", function () {
    kaartNommer++;
    $("kaart-stand").hidden = true;
    telGrepe();
    invoer.style.height = "auto";
    invoer.style.height = Math.min(invoer.scrollHeight, window.innerHeight * 0.4) + "px";
  });
  stop.addEventListener("click", stopBeurt);
  $("poort-reset").addEventListener("click", begin);
  $("poort-recheck").addEventListener("click", kyk);
  document.querySelectorAll('input[name="route"]').forEach(function (r) { r.addEventListener("change", function () { regStuur(); wysOorSol(); }); });
  window.addEventListener("offline", function () { staan("offline", "Die foon is van die netwerk af"); });
  window.addEventListener("online", function () { staan("checking", "Die netwerk is terug. Druk Kyk weer"); $("poort-offline").hidden = false; });

  telGrepe(); teken(); kyk();
})();
