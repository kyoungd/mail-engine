"use strict";
// The chat page: sends what the owner typed, reads the guide's reply as server-sent
// events, and shows the pane. Text is always set with textContent, never as HTML.
(function () {
  var conversation = document.getElementById("conversation");
  var form = document.getElementById("say");
  var pane = document.getElementById("pane");
  var campaign = pane.dataset.campaign;
  var strip = document.getElementById("strip");

  function markStrip(data) {
    if (!data || !Array.isArray(data.steps)) return;
    strip.textContent = "";
    data.steps.forEach(function (pair) {
      var li = document.createElement("li");
      li.textContent = pair[1];
      if (pair[0] === data.step) {
        li.className = "now";
        li.setAttribute("aria-current", "step");
      }
      strip.appendChild(li);
    });
  }

  function askStrip() {
    fetch("/campaigns/" + campaign + "/step")
      .then(function (response) { return response.ok ? response.json() : null; })
      .then(markStrip)
      .catch(function () {});
  }

  function add(kind, text) {
    var p = document.createElement("p");
    p.className = "message " + kind;
    p.textContent = text;
    conversation.appendChild(p);
    conversation.scrollTop = conversation.scrollHeight;
    return p;
  }

  function showCheck(what) {
    if (!/^[0-9a-f-]{36}$/.test(what.list_id || "")) return;
    pane.textContent = "";
    var iframe = document.createElement("iframe");
    iframe.className = "check-frame";
    iframe.src = "/campaigns/" + campaign + "/pane/check/" + what.list_id;
    iframe.addEventListener("load", askStrip);
    pane.appendChild(iframe);
  }

  function showListPreview(what) {
    if (!what.criteria || typeof what.criteria !== "object") return;
    pane.textContent = "";
    var iframe = document.createElement("iframe");
    iframe.className = "check-frame";
    iframe.src = "/campaigns/" + campaign + "/pane/list-preview?criteria=" +
      encodeURIComponent(JSON.stringify(what.criteria));
    pane.appendChild(iframe);
  }

  function showDoNotMail(what) {
    if (!/^[0-9a-f-]{36}$/.test(what.contact_id || "")) return;
    pane.textContent = "";
    var iframe = document.createElement("iframe");
    iframe.className = "check-frame";
    iframe.src = "/campaigns/" + campaign + "/pane/do-not-mail/" + what.contact_id;
    pane.appendChild(iframe);
  }

  function showPage(what) {
    if (!/^[a-z0-9-]+$/.test(what.card_name || "")) return;
    pane.textContent = "";
    var title = document.createElement("h3");
    title.textContent = "Landing page: " + what.card_name;
    var iframe = document.createElement("iframe");
    iframe.setAttribute("sandbox", "");
    iframe.className = "page-frame";
    iframe.src = "/campaigns/" + campaign + "/pane/page/" + what.card_name + "?t=" + Date.now();
    pane.appendChild(title);
    pane.appendChild(iframe);
  }

  function showApproval(what) {
    if (!/^[0-9a-f-]{36}$/.test(what.wave_id || "")) return;
    pane.textContent = "";
    var iframe = document.createElement("iframe");
    iframe.className = "check-frame";
    iframe.src = "/campaigns/" + campaign + "/pane/approval/" + what.wave_id;
    iframe.addEventListener("load", askStrip);
    pane.appendChild(iframe);
  }

  function showPane(what) {
    if (what && what.show === "approval") return showApproval(what);
    if (what && what.show === "check") return showCheck(what);
    if (what && what.show === "list_preview") return showListPreview(what);
    if (what && what.show === "do_not_mail") return showDoNotMail(what);
    if (what && what.show === "page") return showPage(what);
    if (!what || what.show !== "card" || !/^[a-z0-9-]+$/.test(what.card_name || "")) return;
    pane.textContent = "";
    var title = document.createElement("h3");
    title.textContent = "Card: " + what.card_name;
    pane.appendChild(title);
    ["front", "back"].forEach(function (side) {
      var label = document.createElement("small");
      label.textContent = side;
      var frame = document.createElement("div");
      frame.className = "card-frame";
      var iframe = document.createElement("iframe");
      iframe.setAttribute("sandbox", "");
      iframe.src = "/campaigns/" + campaign + "/pane/card/" + what.card_name + "/" + side +
        "?t=" + Date.now();
      frame.appendChild(iframe);
      pane.appendChild(label);
      pane.appendChild(frame);
    });
  }

  function handle(event, data, state) {
    if (event === "text") {
      if (!state.reply) state.reply = add("guide", "");
      state.reply.textContent += data.text;
      conversation.scrollTop = conversation.scrollHeight;
    } else if (event === "tool") {
      add("note", "working: " + data.name.replace(/_/g, " "));
      state.reply = null;
    } else if (event === "pane") {
      showPane(data);
    } else if (event === "end") {
      markStrip(data);
    } else if (event === "error") {
      add("note", data.detail);
    }
  }

  form.addEventListener("submit", function (submitted) {
    submitted.preventDefault();
    var box = form.elements.text;
    var text = box.value.trim();
    if (!text) return;
    add("owner", text);
    box.value = "";
    var button = form.querySelector("button");
    button.disabled = true;
    var state = { reply: null };
    fetch(form.action, { method: "POST", body: new URLSearchParams({ text: text }) })
      .then(function (response) {
        if (!response.ok) throw new Error("The guide could not be reached (" + response.status + ").");
        var reader = response.body.getReader();
        var decoder = new TextDecoder();
        var buffer = "";
        function read() {
          return reader.read().then(function (chunk) {
            if (chunk.done) return;
            buffer += decoder.decode(chunk.value, { stream: true });
            var parts = buffer.split("\n\n");
            buffer = parts.pop();
            parts.forEach(function (part) {
              var event = (part.match(/^event: (.*)$/m) || [])[1];
              var data = (part.match(/^data: (.*)$/m) || [])[1];
              if (event && data) handle(event, JSON.parse(data), state);
            });
            return read();
          });
        }
        return read();
      })
      .catch(function (error) { add("note", error.message); })
      .finally(function () { button.disabled = false; box.focus(); });
  });

  showPane(JSON.parse(pane.dataset.pane || "{}"));
  conversation.scrollTop = conversation.scrollHeight;
})();
