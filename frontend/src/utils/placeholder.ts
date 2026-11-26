export function getCategoryPlaceholderDataUri(category: string): string {
  const label = (category || "Buy Smart").slice(0, 22);
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="400" height="400" viewBox="0 0 400 400">
  <defs><linearGradient id="g" x1="0%" y1="0%" x2="100%" y2="100%"><stop offset="0%" stop-color="#6366f1" stop-opacity="0.18"/><stop offset="100%" stop-color="#ec4899" stop-opacity="0.22"/></linearGradient></defs>
  <rect width="400" height="400" rx="24" fill="url(#g)"/>
  <circle cx="200" cy="165" r="54" fill="#6366f1" fill-opacity="0.22"/>
  <text x="200" y="260" text-anchor="middle" font-family="Inter,system-ui,sans-serif" font-size="20" font-weight="700" fill="#312e81">${label}</text>
  <text x="200" y="290" text-anchor="middle" font-family="Inter,system-ui,sans-serif" font-size="13" fill="#6366f1">Buy Smart India</text>
</svg>`;
  return `data:image/svg+xml;utf8,${encodeURIComponent(svg)}`;
}
