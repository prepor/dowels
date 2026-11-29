// The only script on the page. It never listens to wheel, touch-move or scroll and never moves the page.
(function () {
  var doc = document.documentElement;

  // 1. a single, quiet fade-in the first time a drawing comes into view (skipped with reduced motion: no .fx)
  var items = document.querySelectorAll('.reveal');
  if (doc.classList.contains('fx') && 'IntersectionObserver' in window) {
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (e) {
        if (e.isIntersecting) { e.target.classList.add('in'); io.unobserve(e.target); }
      });
    }, { rootMargin: '0px 0px -8% 0px' });
    items.forEach(function (el) { io.observe(el); });
  } else {
    items.forEach(function (el) { el.classList.add('in'); });
  }

  // 2. the hero switch is native radios + CSS. Without JS the two other drawings are plain markup inside
  //    <noscript>; with JS they are added only when wanted: first hover, focus or touch on the switch, or when
  //    the browser is idle after the page has loaded.
  var seg = document.querySelector('.seg');
  var alt = document.querySelector('noscript.alt-states');
  function addStates() {
    if (!alt) return;
    alt.insertAdjacentHTML('beforebegin', alt.textContent);
    alt.parentNode.removeChild(alt);
    alt = null;
  }
  if (seg) {
    ['pointerover', 'focusin', 'change'].forEach(function (t) { seg.addEventListener(t, addStates); });
    seg.addEventListener('touchstart', addStates, { passive: true });
  }
  window.addEventListener('load', function () {
    var idle = window.requestIdleCallback || function (f) { return setTimeout(f, 1500); };
    idle(addStates, { timeout: 4000 });
  });

  // 3. say which drawing is shown (the visible caption changes with CSS; this is for screen readers)
  var status = document.getElementById('hero-status');
  document.querySelectorAll('.seg .st').forEach(function (r) {
    r.addEventListener('change', function () {
      var label = document.querySelector('label[for="' + r.id + '"]');
      if (status && label) status.textContent = label.textContent + ' drawing shown.';
    });
  });
})();
