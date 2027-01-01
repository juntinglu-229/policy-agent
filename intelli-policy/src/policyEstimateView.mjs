// Keep unknown amounts distinct from zero, and accept only the explicit historical output contract.
export function isReviewedHistoricalEstimate(result) {
  return result?.policy_provenance?.status === 'reviewed_historical_estimate'
    && result.policy_provenance.scope === 'archived_arithmetic_only'
    && result.eligible === null
    && typeof result.subsidy === 'number'
    && Number.isFinite(result.subsidy)
    && result.subsidy >= 0;
}

