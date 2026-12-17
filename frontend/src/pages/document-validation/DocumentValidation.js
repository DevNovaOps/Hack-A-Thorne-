export function summarizeValidationChecks(checks = []) {
  const passed = checks.filter((c) => c.status === 'Passed').length;
  const review = checks.filter((c) => c.status === 'Review' || c.status === 'Failed').length;
  const na = checks.filter((c) => c.status === 'N/A').length;
  return { passed, review, na };
}
