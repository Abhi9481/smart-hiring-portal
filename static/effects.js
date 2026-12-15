// Visual effects and instant search. No libraries needed.
const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;

// 3D tilt on cards that follow the mouse
if (!calm && matchMedia("(hover: hover)").matches) {
  document.querySelectorAll(".tile, .stat").forEach(card => {
    card.addEventListener("mousemove", e => {
      const box = card.getBoundingClientRect();
      const x = (e.clientX - box.left) / box.width - 0.5;
      const y = (e.clientY - box.top) / box.height - 0.5;
      card.style.transform = `perspective(700px) rotateX(${-y * 12}deg) rotateY(${x * 12}deg) translateY(-4px)`;
    });
    card.addEventListener("mouseleave", () => { card.style.transform = ""; });
  });
}

// Cards rise into view while scrolling
if (!calm && "IntersectionObserver" in window) {
  const seen = new IntersectionObserver(entries => entries.forEach(entry => {
    if (entry.isIntersecting) { entry.target.classList.add("shown"); seen.unobserve(entry.target); }
  }), { threshold: 0.05 });
  document.querySelectorAll(".card").forEach((card, i) => {
    card.classList.add("reveal");
    card.style.animationDelay = `${Math.min(i % 9, 8) * 60}ms`;
    seen.observe(card);
  });
}

// Full-screen loader while the resume uploads
document.querySelectorAll("form[data-loading]").forEach(form => {
  form.addEventListener("submit", () => {
    const loader = document.createElement("div");
    loader.className = "loader";
    loader.innerHTML = "<span></span><p></p>";
    loader.querySelector("p").textContent = form.dataset.loading;
    document.body.append(loader);
    form.querySelector("button").disabled = true;
  });
});
addEventListener("pageshow", e => { if (e.persisted) location.reload(); });

// Instant candidate search
const search = document.getElementById("search");
if (search) {
  const rows = [...document.querySelectorAll("#candidates tr[data-search]")];
  const found = document.getElementById("found");
  const apply = () => {
    const words = search.value.toLowerCase().split(/\s+/).filter(Boolean);
    let shown = 0;
    rows.forEach(row => {
      const match = words.every(word => row.dataset.search.includes(word));
      row.hidden = !match;
      shown += match;
    });
    if (found) found.textContent = words.length ? `${shown} matching candidate${shown === 1 ? "" : "s"}` : "";
    const url = new URL(location);
    search.value ? url.searchParams.set("q", search.value) : url.searchParams.delete("q");
    history.replaceState(null, "", url);
    document.querySelectorAll(".stats a").forEach(a => {
      const link = new URL(a.href);
      search.value ? link.searchParams.set("q", search.value) : link.searchParams.delete("q");
      a.href = link;
    });
  };
  search.addEventListener("input", apply);
  apply();
}

// Confetti on the thank-you screen
const canvas = document.getElementById("confetti");
if (canvas && !calm) {
  const ctx = canvas.getContext("2d");
  canvas.width = innerWidth;
  canvas.height = innerHeight;
  const colors = ["#5b3f8c", "#8a6bbf", "#cdb8ea", "#f4a6c1", "#ffd36e"];
  const bits = Array.from({ length: 160 }, () => ({
    x: Math.random() * canvas.width, y: -Math.random() * canvas.height,
    size: 5 + Math.random() * 7, speed: 2 + Math.random() * 3,
    spin: Math.random() * 6, color: colors[Math.floor(Math.random() * colors.length)],
  }));
  const start = performance.now();
  (function draw(time) {
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    if (time - start > 6000) return;
    bits.forEach(b => {
      b.y += b.speed; b.spin += 0.08; b.x += Math.sin(b.spin);
      ctx.fillStyle = b.color;
      ctx.fillRect(b.x, b.y, b.size, b.size * Math.abs(Math.cos(b.spin)));
    });
    requestAnimationFrame(draw);
  })(start);
}
