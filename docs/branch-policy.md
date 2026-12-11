# Branch policy

main is the stable default branch and sole future production deployment source. A production release requires an explicit qualified release; being on main is not sufficient. No direct experimental commits or automatic deployment. Review changes and run local tests before promotion.

dev is the permanent development branch. Keep experimental material under experiments/; stage production candidates in the canonical module layout. Do not merge experiments, research datasets, credentials, unqualified weights or test-only execution into main. Promote reviewed component changes selectively, normally using a focused PR from a temporary release branch based on main, then incorporate main into dev.

archive freezes every original branch tip and tree at the restructuring checkpoint. See archive/manifest.json and snapshots/<branch>. Do not develop or deploy there. Historical refs remain until their preservation and retirement are approved/verified; no force pushes or history rewriting. No GitHub Actions. Branch protections should enforce the policy when repository administration supports them.
