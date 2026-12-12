// Thanh điều hướng dùng chung cho 2 trang. Sửa menu ở một nơi duy nhất.
(function () {
  const MENU = [
    {
      title: "Mã hóa và đánh giá", page: "index.html",
      items: [
        ["1. Mã hóa MPEG-1", "#section-encoding"],
        ["2. Đánh giá", "#section-evaluation"],
        ["3. Phân tích", "#section-analysis"],
      ],
    },
    {
      title: "Streaming", page: "streaming.html",
      items: [
        ["1. Cấu hình luồng phát", "#section-stream-config"],
        ["2. Giám sát & Client", "#section-stream-monitor"],
      ],
    },
  ];

  const current = location.pathname.endsWith("streaming.html") ? "streaming.html" : "index.html";

  function group(g) {
    const active = g.page === current;
    const links = g.items
      .map(([label, hash]) => `<li><a href="${g.page}${hash}" data-hash="${hash}">${label}</a></li>`)
      .join("");
    return `<div class="nav-group${active ? " active" : ""}">
      <a class="nav-parent" href="${g.page}" aria-haspopup="true">${g.title}</a>
      <ul class="nav-menu">${links}</ul>
    </div>`;
  }

  const groups = MENU.map(group).join("");
  const nav = document.getElementById("app-nav");
  nav.className = "top-nav";
  nav.innerHTML = `<div class="nav-left"><span class="nav-brand">Web Studio</span>${groups}</div>`;

  // Chạm/bấm để mở dropdown (màn hình cảm ứng, không có hover)
  nav.querySelectorAll(".nav-parent").forEach((btn) => {
    btn.addEventListener("click", (event) => {
      if (!window.matchMedia("(max-width: 900px), (hover: none)").matches) return; // desktop: bấm là chuyển trang
      const g = btn.parentElement;
      if (g.classList.contains("open")) return; // bấm lần 2 -> chuyển trang
      event.preventDefault();
      const wasOpen = g.classList.contains("open");
      nav.querySelectorAll(".nav-group.open").forEach((x) => x.classList.remove("open"));
      if (!wasOpen) g.classList.add("open");
      event.stopPropagation();
    });
  });
  document.addEventListener("click", () =>
    nav.querySelectorAll(".nav-group.open").forEach((x) => x.classList.remove("open")));

  // Đánh dấu mục con đang xem khi cuộn trong trang hiện tại
  const links = [...nav.querySelectorAll(".nav-group.active .nav-menu a")];
  const byId = new Map(links.map((a) => [a.dataset.hash.slice(1), a]));
  const observer = new IntersectionObserver(
    (entries) => {
      entries.forEach((e) => {
        if (e.isIntersecting) {
          links.forEach((a) => a.classList.remove("current"));
          byId.get(e.target.id)?.classList.add("current");
        }
      });
    },
    { rootMargin: "-30% 0px -60% 0px" }
  );
  byId.forEach((_, id) => {
    const el = document.getElementById(id);
    if (el) observer.observe(el);
  });
})();
