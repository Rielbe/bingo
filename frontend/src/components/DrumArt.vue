<script setup lang="ts">
const colors = ['#ffd23f', '#ff7a59', '#7fd1e8', '#ffffff', '#ffa3b8']
const balls = [
  [130, 262, 7], [172, 280, 22], [216, 284, 90], [258, 268, 15], [288, 238, 48],
  [112, 226, 33], [150, 226, 61], [192, 240, 5], [234, 236, 77], [268, 204, 18],
  [128, 190, 84], [172, 196, 29], [212, 200, 50], [248, 170, 66], [186, 158, 12],
].map(([x, y, n], i) => ({ x: x!, y: y!, n, color: colors[i % colors.length] }))
const bars = [-80, 0, 80].map((y) => {
  const w = Math.sqrt(136 * 136 - y * y)
  return `M${200 - w} ${190 + y}Q200 ${216 + y} ${200 + w} ${190 + y}`
})
</script>

<template>
  <svg viewBox="0 0 400 420" role="img" aria-label="Bombo de bingo lleno de bolas">
    <ellipse cx="200" cy="398" rx="150" ry="14" fill="#7a0820" />
    <path d="M92 396 L70 190 M308 396 L330 190" stroke="#ffd23f" stroke-width="16" stroke-linecap="round" />
    <rect x="66" y="380" width="268" height="20" rx="10" fill="#e09a12" />
    <circle cx="200" cy="190" r="136" fill="#7a0820" />
    <g v-for="b in balls" :key="b.n" :transform="`translate(${b.x} ${b.y})`">
      <circle r="25" :fill="b.color" />
      <path d="M-17 18A25 25 0 0 0 24 -7A30 30 0 0 1 -17 18" fill="#2a041033" />
      <circle r="14" fill="#fff" />
      <text y="6" text-anchor="middle">{{ b.n }}</text>
    </g>
    <g fill="none" stroke="#ffe9a6" stroke-width="4">
      <ellipse v-for="r in [136, 92, 40]" :key="r" cx="200" cy="190" :rx="r" ry="136" :stroke-width="r > 130 ? 9 : 4" />
      <path v-for="d in bars" :key="d" :d="d" />
    </g>
    <circle cx="68" cy="190" r="14" fill="#ffd23f" />
    <circle cx="332" cy="190" r="14" fill="#ffd23f" />
    <path d="M332 190h34v-44" fill="none" stroke="#ffd23f" stroke-width="10" stroke-linecap="round" stroke-linejoin="round" />
    <circle cx="366" cy="138" r="15" fill="#fff" />
  </svg>
</template>

<style scoped>
svg { width: 100%; max-height: 560px; display: block; }
text { font: 17px var(--display); fill: #2a0410; }
@media (max-width: 640px) { svg { max-height: 210px; } }
</style>
