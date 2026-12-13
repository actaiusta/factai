# The line coverage of each of these packages must reach the threshold on its own.
COVERED_PACKAGES = store packs corpus findings reading knowledge
COVERAGE_THRESHOLD = 90
# The check of known vulnerabilities, at a fixed version: not a dependency of the project.
PIP_AUDIT = pip-audit==2.10.1
# The static analysis of the defences of factai, at a fixed version: not a dependency either.
SEMGREP = semgrep==1.188.0
# The evaluation: the folder of its copies, archives and results, and the cases it runs.
# EVAL_SEED has no default: it is chosen, and written in the results, before the run.
EVAL_WORKDIR ?= ../eval/eval-data
EVAL_CASES ?= eval/cases

.PHONY: check sync format format-check lint types sast test coverage performance distribution audit \
	eval eval-explore eval-seed eval-run eval-check eval-report eval-pack

check: format-check lint types sast coverage

sync:
	uv sync --locked

format:
	uv run --locked ruff format

format-check:
	uv run --locked ruff format --check

lint:
	uv run --locked ruff check

types:
	uv run --locked mypy

# Local rules only: nothing is downloaded and no usage data is sent.
sast:
	uvx --from '$(SEMGREP)' semgrep scan --config dev/scripts/sast.yml --error \
		--metrics=off --disable-version-check --quiet src dev/src

test:
	uv run --locked pytest

# The times on the largest inputs: slower, and meaningful only on a quiet machine.
# The copies of the repositories of reference are those of the evaluation.
performance:
	PERFORMANCE_CORPORA=$(abspath $(EVAL_WORKDIR)) uv run --locked pytest -m performance

coverage:
	uv run --locked coverage run -m pytest
	@for package in $(COVERED_PACKAGES); do \
		uv run --locked coverage report --include="src/factai/$$package/*" \
			--fail-under=$(COVERAGE_THRESHOLD) || exit 1; \
	done

# The two packages of a release, built once and checked before they are published.
distribution:
	rm -rf dist
	uv build --out-dir dist
	uv run --locked python -I dev/scripts/check_distribution.py dist

# Known vulnerabilities in what an installed factai depends on, extras included.
audit:
	@requirements=$$(mktemp) && \
	uv export --locked --no-dev --all-extras --no-emit-project \
		--format requirements-txt --output-file $$requirements >/dev/null && \
	uvx --from '$(PIP_AUDIT)' pip-audit --strict --disable-pip --requirement $$requirements; \
	status=$$?; rm -f $$requirements; exit $$status

# The evaluation in its steps, with the model of the configuration: run, check, report, pack.
# make eval runs every case, and is the measure of a release.
eval: eval-seed eval-run eval-check eval-report eval-pack

# Only the cases of development: the cases of control are run once, by make eval.
eval-explore:
	$(MAKE) eval EVAL_CASES=eval/cases/dev

eval-seed:
	@test -n "$(EVAL_SEED)" || { echo "make: the evaluation needs EVAL_SEED=<n>." >&2; exit 1; }

# A case not complete (code 2) is a result to report: the steps after it still run.
eval-run:
	@uv run --locked factai-dev eval run $(EVAL_CASES) --workdir $(EVAL_WORKDIR); \
	status=$$?; [ $$status -le 2 ] || exit $$status

eval-check:
	uv run --locked python -I dev/scripts/eval_check.py $(EVAL_WORKDIR)

eval-report: eval-seed
	uv run --locked factai-dev eval report --workdir $(EVAL_WORKDIR) --seed $(EVAL_SEED)

# What the judge reads: the report, the items to judge, the judgments, each observation.
eval-pack:
	cd $(EVAL_WORKDIR) && python3 -I -m zipfile -c to-send.zip \
		report.md to-judge.md judgments.yml runs.json check
