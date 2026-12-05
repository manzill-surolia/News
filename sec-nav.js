/* Header section nav (every page of news.manzill.com: News, /breaking, /editor).
   Fills the section's "पुराने …" dropdown (select.sec-pick) from its data-src
   editions.json — [{url, label}], newest first — and opens the page picked.
   Markup: gen-daily.js sectionNav and scripts/breaking/render.py section_nav. */
(function () {
  var picks = document.querySelectorAll('select.sec-pick');
  for (var i = 0; i < picks.length; i++) (function (s) {
    s.addEventListener('change', function () { if (s.value) location.href = s.value; });
    // Back/forward cache restores the last pick; show the label again.
    addEventListener('pageshow', function () { s.selectedIndex = 0; });
    var src = s.getAttribute('data-src');
    if (!src || !window.fetch) return;
    fetch(src).then(function (r) { return r.json(); }).then(function (list) {
      list.forEach(function (e) {
        var o = document.createElement('option');
        o.value = e.url; o.textContent = e.label;
        s.appendChild(o);
      });
    }).catch(function () {});
  })(picks[i]);
})();
