export function computeAverageConfidence(fields = []) {
  const numeric = fields.filter((f) => typeof f.confidence === 'number');
  if (numeric.length === 0) return 0;
  const total = numeric.reduce((acc, f) => acc + f.confidence, 0);
  return Number((total / numeric.length).toFixed(1));
}
