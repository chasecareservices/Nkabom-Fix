// Shared building blocks for the flyers and the video: icons, logo, kente stripe, QR footer.
window.BRAND = {
  icon: (name) => (window.ICONS[name] || '').replace('<svg', '<svg class="i" aria-hidden="true"'),
  mark: (light = false) => `<svg viewBox="0 0 64 64" aria-hidden="true"><rect width="64" height="64" rx="16" fill="${light ? '#e8a317' : '#0e6b57'}"/>
    <path d="M18 44V20l14 14 14-14v24" fill="none" stroke="${light ? '#062a22' : '#fff'}" stroke-width="6" stroke-linecap="round" stroke-linejoin="round"/>
    <circle cx="32" cy="48" r="4.5" fill="${light ? '#062a22' : '#e8a317'}"/></svg>`,
  logo: (light = true) => `<div class="logo-row">${BRAND.mark(light)}<div><div class="wordmark">Nkabom Fix</div><small>Neighbourhood repairs, tracked</small></div></div>`,
  stripe: () => '<div class="stripe"><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i></div>',
  foot: (f, host) => `<footer class="foot">
      <img class="qr" src="assets/qr-${f.qr}.svg" alt="">
      <div class="foot-text">
        <div class="foot-title">${f.footTitle}</div>
        <div class="foot-url">${host}${f.path === '/' ? '' : f.path}</div>
        <p>${f.footNote}</p>
      </div>
      <div class="foot-mark">${BRAND.mark()}<span>Nkabom means unity</span></div>
    </footer>`,
}
