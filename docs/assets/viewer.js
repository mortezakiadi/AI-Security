/* Step-by-step diagram pages: show one more step each time the reader presses Next.
   Hand-written, no dependencies. Without this script every step is shown as a plain list. */
(function () {
  "use strict";

  var steps = Array.prototype.slice.call(document.querySelectorAll(".flow .step"));
  var controls = document.querySelector(".controls");
  if (!steps.length || !controls) {
    return;
  }
  var back = controls.querySelector(".back");
  var next = controls.querySelector(".next");
  var restart = controls.querySelector(".restart");
  var status = controls.querySelector(".status");
  var total = steps.length;
  var current = 1;
  var reduceMotion = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  document.documentElement.classList.add("js");

  function setOpen(step, open) {
    step.classList.toggle("open", open);
    step.querySelector(".node").setAttribute("aria-expanded", open ? "true" : "false");
  }

  function go(n, scroll) {
    var before = current;
    current = Math.max(1, Math.min(total, n));
    steps.forEach(function (step, i) {
      var k = i + 1;
      step.classList.toggle("shown", k <= current);
      step.classList.toggle("current", k === current);
      step.classList.remove("new");
      setOpen(step, k === current);
    });
    var now = steps[current - 1];
    if (current > before && !reduceMotion) {
      void now.offsetWidth; // restart the fade-in
      now.classList.add("new");
    }
    var focused = document.activeElement;
    back.disabled = current === 1;
    next.disabled = current === total;
    restart.hidden = current !== total;
    status.textContent = "Step " + current + " of " + total;
    // A disabled button drops keyboard focus, so hand it to the button that still works.
    if (focused === next && next.disabled) {
      restart.focus();
    } else if ((focused === back && back.disabled) || (focused === restart && restart.hidden)) {
      next.focus();
    }
    if (scroll) {
      now.scrollIntoView({ block: "nearest", behavior: reduceMotion ? "auto" : "smooth" });
    }
  }

  next.addEventListener("click", function () { go(current + 1, true); });
  back.addEventListener("click", function () { go(current - 1, true); });
  restart.addEventListener("click", function () { go(1, true); });

  steps.forEach(function (step, i) {
    step.querySelector(".node").addEventListener("click", function () {
      if (i + 1 <= current) {
        setOpen(step, !step.classList.contains("open"));
      }
    });
  });

  document.addEventListener("keydown", function (event) {
    if (event.altKey || event.ctrlKey || event.metaKey) {
      return;
    }
    var keys = {
      ArrowRight: current + 1,
      PageDown: current + 1,
      ArrowLeft: current - 1,
      PageUp: current - 1,
      Home: 1,
      End: total
    };
    if (!Object.prototype.hasOwnProperty.call(keys, event.key)) {
      return;
    }
    event.preventDefault();
    go(keys[event.key], true);
  });

  go(1, false);
})();
