// Qualidade da imagem: no 4G, imagens mais leves chegam antes.
// quality = JPEG do noVNC (0 a 9); compression = zlib (0 a 9, mais alto = menos dados, mais CPU no PC).
export const QUALITY = {
  rapida: { label: "Rápida", quality: 2, compression: 9 },
  equilibrada: { label: "Equilibrada", quality: 5, compression: 6 },
  nitida: { label: "Nítida", quality: 8, compression: 3 },
};

export function pickQuality(saved) {
  return Object.hasOwn(QUALITY, saved ?? "") ? saved : "equilibrada";
}
