document.addEventListener("DOMContentLoaded", function () {
  const btn = document.getElementById("menuToggle");
  const body = document.body;
  const sideNav = document.getElementById("sideNav");

  if (!btn || !sideNav) return;

  // Open/close when clicking the hamburger
  btn.addEventListener("click", function (e) {
    e.stopPropagation();
    body.classList.toggle("menu-open");
  });

  // Prevent clicks inside the nav from closing it
  sideNav.addEventListener("click", function (e) {
    e.stopPropagation();
  });

  // Click anywhere else closes the menu
  document.addEventListener("click", function () {
    body.classList.remove("menu-open");
  });
});