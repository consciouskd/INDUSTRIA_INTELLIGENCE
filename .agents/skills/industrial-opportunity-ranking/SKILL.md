---
name: industrial-opportunity-ranking
description: >-
  Implements and audits the 9-dimension versioned opportunity scoring model,
  confidence separation, and insufficient_evidence gates. Use when building
  opportunity ranking logic, Opportunity Explorer filters, or scenario weight tools.
---

# Industrial Opportunity Ranking

Use this skill when implementing or testing opportunity scoring, ranking, comparison, or scenario weight adjustments.

## Workflow
1. **Apply Baseline 9-Dimension Model**:
   - Use the versioned baseline weights: Market demand & growth (15%), Profitability potential (20%), Technology advantage (15%), Import substitution potential (15%), Environmental impact (10%), Manufacturing feasibility (10%), Export potential (5%), Capital efficiency (5%), Government support (5%).
2. **Enforce Evidence Gates & Dealbreakers**:
   - Lock overall status to `insufficient_evidence` if >= 2 core dimensions (`Profitability potential`, `Import substitution potential`, `Technology advantage`) or >= 3 total dimensions lack sourced evidence.
   - Emit blocking risk flags requiring human review for negative unit gross margin at benchmark prices, banned/restricted feedstock, or lab-only TRL (TRL 1–3) lacking pilot validation.
   - Report **confidence** separately from **opportunity attractiveness** so high-potential/weak-evidence ideas are clearly distinguished from validated opportunities.
3. **Explain Every Score**:
   - Return each dimension's score, weight, linked evidence IDs, rationale, `score_model_version`, and `calculated_at`.
4. **Support Scenario Weight Overrides**:
   - Allow authorised users to adjust weights and assumptions in scenario mode without mutating the underlying evidence or baseline score history.

## Validation Checks
- Verify weights sum to 100% (or normalized 1.0) in baseline and scenario configs.
- Test that removing critical evidence triggers `insufficient_evidence` rather than an optimistic default score.
