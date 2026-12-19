/* icon set — one stroke family, 24px grid */
const I = {
  chat: '<path d="M21 11.5a8.4 8.4 0 0 1-9 8.4 9.9 9.9 0 0 1-4.2-.9L3 21l1.9-4.6A8.4 8.4 0 0 1 12 3.1a8.4 8.4 0 0 1 9 8.4z"/>',
  graph: '<circle cx="6" cy="6" r="2.6"/><circle cx="18" cy="6" r="2.6"/><circle cx="12" cy="18" r="2.6"/><path d="M8.4 7.4 11 15.6M15.6 7.4 13 15.6M8.6 6h6.8"/>',
  book: '<path d="M4 5.5A2.5 2.5 0 0 1 6.5 3H20v15H6.5A2.5 2.5 0 0 0 4 20.5z"/><path d="M4 20.5A2.5 2.5 0 0 1 6.5 18H20v3H6.5A2.5 2.5 0 0 1 4 20.5z"/>',
  search: '<circle cx="11" cy="11" r="6.5"/><path d="m16 16 4 4"/>',
  chevL: '<path d="m14 6-6 6 6 6"/>',
  chevR: '<path d="m10 6 6 6-6 6"/>',
  chevUp: '<path d="m6 14 6-6 6 6"/>',
  check: '<path d="m4.5 12.5 5 5 10-11"/>',
  x: '<path d="M6 6l12 12M18 6 6 18"/>',
  alert: '<path d="M12 4.5 2.8 20h18.4z"/><path d="M12 10v4.2M12 17.4v.1"/>',
  info: '<circle cx="12" cy="12" r="8.5"/><path d="M12 11v5.5M12 7.8v.1"/>',
  send: '<path d="M12 19V5M6 11l6-6 6 6"/>',
  quote: '<path d="M9.5 6C6.9 7.4 5.5 9.7 5.5 12.8V18h5.2v-5.6H8.4c0-2 .5-3.4 2.1-4.4zM19.5 6c-2.6 1.4-4 3.7-4 6.8V18h5.2v-5.6h-2.3c0-2 .5-3.4 2.1-4.4z"/>',
  layers: '<path d="m12 3 8.5 4.5L12 12 3.5 7.5z"/><path d="m3.5 12.5 8.5 4.5 8.5-4.5"/>',
  clock: '<circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3.2 2"/>',
  file: '<path d="M6 3.5h7l5 5V20a.5.5 0 0 1-.5.5h-11A.5.5 0 0 1 6 20z"/><path d="M13 3.5V9h5"/>',
  arrowL: '<path d="M19 12H5M11 6l-6 6 6 6"/>',
  dot: '<circle cx="12" cy="12" r="3.2"/>',
  route: '<circle cx="6" cy="18" r="2.4"/><circle cx="18" cy="6" r="2.4"/><path d="M8.4 18h4.1a3 3 0 0 0 0-6H11a3 3 0 0 1 0-6h4.6"/>',
  scale: '<path d="M12 4v16M6 20h12M4 8h16"/><path d="m4 8 2.5 5h-5zM20 8l2.5 5h-5z"/>',
  eye: '<path d="M2.8 12S6 6.5 12 6.5 21.2 12 21.2 12 18 17.5 12 17.5 2.8 12 2.8 12z"/><circle cx="12" cy="12" r="2.6"/>',
  external: '<path d="M14 4h6v6M20 4l-8.5 8.5"/><path d="M18 14v4.5A1.5 1.5 0 0 1 16.5 20h-11A1.5 1.5 0 0 1 4 18.5v-11A1.5 1.5 0 0 1 5.5 6H10"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  minus: '<path d="M5 12h14"/>',
  fit: '<path d="M4 9V5.5A1.5 1.5 0 0 1 5.5 4H9M15 4h3.5A1.5 1.5 0 0 1 20 5.5V9M20 15v3.5A1.5 1.5 0 0 1 18.5 20H15M9 20H5.5A1.5 1.5 0 0 1 4 18.5V15"/>',
  spark: '<path d="M12 3.5 13.7 9l5.5 1.7-5.5 1.7L12 18l-1.7-5.6L4.8 10.7 10.3 9z"/>',
  shield: '<path d="M12 3.5 19 6v6c0 4-3 7-7 8.5C8 19 5 16 5 12V6z"/><path d="m9 12 2 2 4-4"/>',
};
function icon(name, size = 16, extra = '') {
  return `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor"
    stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" ${extra}>${I[name] || ''}</svg>`;
}
function hydrateIcons(root = document) {
  root.querySelectorAll('span[data-icon]').forEach((node) => {
    const span = document.createElement('span');
    span.style.display = 'inline-flex';
    span.innerHTML = icon(node.dataset.icon, Number(node.dataset.size || 16));
    node.replaceWith(span);
  });
}

/* second family for the navy/purple surface: same 24px grid, same stroke weight */
Object.assign(I, {
  home: '<path d="M4 10.5 12 4l8 6.5V20a1 1 0 0 1-1 1h-4v-6H9v6H5a1 1 0 0 1-1-1z"/>',
  bell: '<path d="M18 9a6 6 0 1 0-12 0c0 4.2-1.6 5.6-1.6 5.6h15.2S18 13.2 18 9z"/><path d="M10 18.2a2.2 2.2 0 0 0 4 0"/>',
  chevDown: '<path d="m6 9.5 6 6 6-6"/>',
  cap: '<path d="M2.6 9.2 12 5l9.4 4.2L12 13.4z"/><path d="M6 11.2v4.3c0 1.4 2.7 2.6 6 2.6s6-1.2 6-2.6v-4.3"/>',
  chart: '<path d="M5 20V11M10 20V6M15 20v-6M20 20v-3"/>',
  compass: '<circle cx="12" cy="12" r="8.6"/><path d="m15.4 8.6-2 5.4-5.4 2 2-5.4z"/>',
  pin: '<path d="M12 21s6.5-6 6.5-11a6.5 6.5 0 1 0-13 0C5.5 15 12 21 12 21z"/><circle cx="12" cy="10" r="2.4"/>',
  star: '<path d="m12 4 2.3 4.9 5.2.7-3.8 3.7.9 5.3-4.6-2.5-4.6 2.5.9-5.3L4.5 9.6l5.2-.7z"/>',
  sparkle: '<path d="M12 3.5 13.6 9l5.4 1.6-5.4 1.6L12 17.8l-1.6-5.6L5 10.6 10.4 9z"/><path d="M18.5 16.5 19 18.5l2 .5-2 .5-.5 2-.5-2-2-.5 2-.5z"/>',
  robot: '<rect x="4" y="7.5" width="16" height="12" rx="4"/><path d="M12 3.5v4"/><circle cx="9" cy="13" r="1.3"/><circle cx="15" cy="13" r="1.3"/><path d="M9.6 16.4h4.8"/>',
  attach: '<path d="M20 11.5 12.3 19a4.6 4.6 0 0 1-6.5-6.5l7.9-7.9a3.1 3.1 0 0 1 4.4 4.4l-7.9 7.9a1.6 1.6 0 0 1-2.2-2.2l7.3-7.3"/>',
  doc: '<path d="M7 3.5h6l4.5 4.5V20a.6.6 0 0 1-.6.6H7a.6.6 0 0 1-.6-.6V4.1A.6.6 0 0 1 7 3.5z"/><path d="M13 3.6V8h4.4M9.5 12h5M9.5 15.5h5"/>',
  bookOpen: '<path d="M12 6.5C10.4 5.2 8.3 4.6 5.5 4.6H4v13h1.5c2.8 0 4.9.6 6.5 1.9 1.6-1.3 3.7-1.9 6.5-1.9H20v-13h-1.5c-2.8 0-4.9.6-6.5 1.9z"/><path d="M12 6.5v13"/>',
  grid: '<rect x="4" y="4" width="7" height="7" rx="1.6"/><rect x="13" y="4" width="7" height="7" rx="1.6"/><rect x="4" y="13" width="7" height="7" rx="1.6"/><rect x="13" y="13" width="7" height="7" rx="1.6"/>',
  paperclip: '<path d="M20 11.5 12.3 19a4.6 4.6 0 0 1-6.5-6.5l7.9-7.9a3.1 3.1 0 0 1 4.4 4.4l-7.9 7.9a1.6 1.6 0 0 1-2.2-2.2l7.3-7.3"/>',
});
