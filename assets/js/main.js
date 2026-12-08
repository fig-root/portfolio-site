// 作品画像（ファーストビュー以外）：画面に入る少し手前で、読み込み後に一度だけ静かに表示する
const shown = (img) => img.classList.add('is-shown');
const io = 'IntersectionObserver' in window
  ? new IntersectionObserver((entries) => {
      entries.forEach((e) => {
        if (!e.isIntersecting) return;
        const img = e.target;
        if (img.complete) shown(img); else img.addEventListener('load', () => shown(img), { once: true });
        io.unobserve(img);
      });
    }, { rootMargin: '0px 0px 15% 0px' })
  : null;
document.querySelectorAll('.plate img:not(.is-eager), .stack img:not(.is-eager)').forEach((img) => (io ? io.observe(img) : shown(img)));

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

// タブ切り替え（作品内の資料）：タブ・前後ボタン・スワイプ・矢印キー
document.querySelectorAll('.tabs').forEach((box) => {
  const tabs = [...box.querySelectorAll('[role="tab"]')];
  const count = box.querySelector('.tab-count');
  let cur = 0;
  const select = (k, focus) => {
    cur = (k + tabs.length) % tabs.length;
    tabs.forEach((x, i) => {
      const on = i === cur;
      x.setAttribute('aria-selected', on);
      x.tabIndex = on ? 0 : -1;
      box.querySelector('#' + x.getAttribute('aria-controls')).hidden = !on;
    });
    if (count) count.textContent = `${cur + 1} / ${tabs.length}`;
    if (focus) tabs[cur].focus();
  };
  tabs.forEach((t, i) => {
    t.addEventListener('click', () => select(i));
    t.addEventListener('keydown', (e) => {
      const d = e.key === 'ArrowRight' ? 1 : e.key === 'ArrowLeft' ? -1 : 0;
      if (d) select(i + d, true);
    });
  });
  box.querySelector('.tab-prev')?.addEventListener('click', () => select(cur - 1));
  box.querySelector('.tab-next')?.addEventListener('click', () => select(cur + 1));
  const stage = box.querySelector('.tab-stage');
  let x0 = null, y0 = null;
  stage?.addEventListener('touchstart', (e) => { x0 = e.touches[0].clientX; y0 = e.touches[0].clientY; }, { passive: true });
  stage?.addEventListener('touchend', (e) => {
    if (x0 === null) return;
    const dx = e.changedTouches[0].clientX - x0, dy = e.changedTouches[0].clientY - y0;
    x0 = null;
    if (Math.abs(dx) > 50 && Math.abs(dx) > Math.abs(dy) * 1.5) select(cur + (dx < 0 ? 1 : -1));
  });
});

// お問い合わせフォーム：Formspree へ送信し、結果をその場に表示する
document.querySelectorAll('.contact-form').forEach((form) => {
  const status = form.querySelector('.form-status');
  const button = form.querySelector('.form-submit');
  const say = (msg, kind) => { status.textContent = msg; status.className = 'form-status' + (kind ? ' is-' + kind : ''); };
  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    const fields = [...form.querySelectorAll('[required]')];
    let firstBad = null;
    fields.forEach((f) => {
      // メールは「@」の後ろに「.」を含むドメインまで必要（abc@example のような形は通さない）
      const bad = !f.value.trim() || (f.type === 'email' && !/^[^\s@]+@[^\s@]+\.[^\s@.]{2,}$/.test(f.value.trim()));
      f.setAttribute('aria-invalid', bad);
      if (bad && !firstBad) firstBad = f;
    });
    if (firstBad) {
      const msg = firstBad.type === 'email' && firstBad.value.trim()
        ? 'メールアドレスの形式が正しくありません（例：name@example.com）。'
        : '未入力または形式が正しくない項目があります。';
      say(msg, 'error'); firstBad.focus(); return;
    }
    if (!form.action || !form.getAttribute('action')) { say('現在フォームは準備中です。お手数ですが、下のメールアドレスへご連絡ください。', 'error'); return; }
    button.disabled = true; say('送信しています…');
    try {
      const res = await fetch(form.action, { method: 'POST', body: new FormData(form), headers: { Accept: 'application/json' } });
      if (!res.ok) {
        // Formspree が入力内容を受け付けなかった場合は、その項目を示す
        const data = await res.json().catch(() => ({}));
        const emailErr = (data.errors || []).some((x) => x.field === 'email');
        if (emailErr) {
          const f = form.querySelector('[name="email"]');
          f.setAttribute('aria-invalid', 'true'); f.focus();
          say('メールアドレスを確認してください。受け付けられない形式です。', 'error');
          return;
        }
        throw new Error(res.status);
      }
      form.reset();
      say('送信しました。内容を確認のうえ、ご連絡いたします。', 'ok');
    } catch {
      say('送信できませんでした。時間をおいて再度お試しいただくか、下のメールアドレスへご連絡ください。', 'error');
    } finally { button.disabled = false; }
  });
});

/* 経歴：在籍中の会社に「◯年目」を今日の日付で表示する（ビルド時の値が古くならないように） */
document.querySelectorAll('.timeline-dur[data-since]').forEach((el) => {
  const [y, m] = el.dataset.since.split('-').map(Number);
  const now = new Date();
  const months = (now.getFullYear() - y) * 12 + (now.getMonth() + 1) - m;
  if (months >= 0) el.textContent = `${Math.floor(months / 12) + 1}年目`;
});
