// 作品画像：画面に入ったら一度だけゆっくり表示する
const shown = (img) => img.classList.add('is-shown');
const io = 'IntersectionObserver' in window
  ? new IntersectionObserver((entries) => {
      entries.forEach((e) => {
        if (!e.isIntersecting) return;
        const img = e.target;
        if (img.complete) shown(img); else img.addEventListener('load', () => shown(img), { once: true });
        io.unobserve(img);
      });
    }, { rootMargin: '0px 0px -10% 0px' })
  : null;
document.querySelectorAll('.plate img, .stack img').forEach((img) => (io ? io.observe(img) : shown(img)));

// 作品画像の拡大表示
const lightbox = document.querySelector('.lightbox');
if (lightbox) {
  const big = lightbox.querySelector('img');
  document.querySelectorAll('[data-zoom]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const img = btn.querySelector('img');
      big.src = img.currentSrc || img.src;
      big.alt = img.alt;
      lightbox.showModal();
    });
  });
  lightbox.querySelector('.lightbox-close').addEventListener('click', () => lightbox.close());
  lightbox.addEventListener('click', (e) => { if (e.target === lightbox) lightbox.close(); });
}

// Worksの分類メニュー：今見ている分類のボタンを塗る
(() => {
  const links = [...document.querySelectorAll(".works-nav a")];
  if (!links.length) return;
  const groups = links.map((a) => document.querySelector(a.getAttribute("href")));
  let ticking = false;
  const update = () => {
    ticking = false;
    let current = -1;
    groups.forEach((g, i) => { if (g.getBoundingClientRect().top <= 180) current = i; });
    links.forEach((a, i) => (i === current ? a.setAttribute("aria-current", "true") : a.removeAttribute("aria-current")));
  };
  addEventListener("scroll", () => { if (!ticking) { ticking = true; requestAnimationFrame(update); } }, { passive: true });
  update();
})();

// タブ切り替え（作品内の資料）
document.querySelectorAll('.tabs').forEach((box) => {
  const tabs = [...box.querySelectorAll('[role="tab"]')];
  const select = (t) => {
    tabs.forEach((x) => {
      const on = x === t;
      x.setAttribute('aria-selected', on);
      x.tabIndex = on ? 0 : -1;
      box.querySelector('#' + x.getAttribute('aria-controls')).hidden = !on;
    });
  };
  tabs.forEach((t, i) => {
    t.addEventListener('click', () => select(t));
    t.addEventListener('keydown', (e) => {
      const d = e.key === 'ArrowRight' ? 1 : e.key === 'ArrowLeft' ? -1 : 0;
      if (!d) return;
      const n = tabs[(i + d + tabs.length) % tabs.length];
      select(n); n.focus();
    });
  });
});
