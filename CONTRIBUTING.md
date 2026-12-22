# Contributing

Thank you for your interest in Factai. Bug reports, questions and pull requests are welcome.

Everyone who takes part in the project follows the [Code of Conduct](CODE_OF_CONDUCT.md).

## Reporting a problem

- **A bug, a feature request or a question:** open an issue with the matching form. The bug form asks for the version you run (`factai --version`), your operating system, Python and git versions, the command you ran and what you expected. Do not paste text from a private repository: describe the document by type, path and line.
- **A security vulnerability:** do not open a public issue. Follow [SECURITY.md](SECURITY.md), which also says what is not a vulnerability, such as a secret format Factai does not recognize.

## Proposing a change

The maintainers decide what enters Factai: only they can write to the repository and merge a pull request. You work in your fork.

- A pull request from a contributor names the issue it resolves, with `Fixes #<number>` in its description. A pull request without an issue is labelled `needs-issue` and waits for one.
- A new feature or a change of behaviour needs an issue that a maintainer has labelled `accepted`. Open the issue first and agree on the approach there; a pull request for a feature whose issue is not accepted is closed. A maintainer labels an issue `needs-info` when something is missing to decide.
- A pull request makes one change and targets `main`.
- The branch is named after the issue: `42-watch-list` for issue 42.

```
gh repo fork actaiusta/factai --clone
cd factai
git switch -c 42-watch-list upstream/main
# commits
make check
git push -u origin 42-watch-list
gh pr create --base main
```

When `main` moves on, rebase the branch on it and push again:

```
git fetch upstream
git rebase upstream/main
git push --force-with-lease
```

For a first-time contributor, the pipeline runs after a maintainer approves it.

## Setting up

Factai is developed with [uv](https://docs.astral.sh/uv/). The lock file fixes the version of every development tool.

```
uv sync --locked
```

## Checks every change must pass

```
make check
```

It runs the formatter, the linter, the type checker and the tests with their coverage. Each one has its own target in the `Makefile`, and the pipeline runs the same targets.

On a pull request the pipeline runs these checks on Linux with Python 3.11, 3.12 and 3.13, and builds the packages. macOS runs on every commit of `main`, once a week and before a release; on a pull request it runs when a maintainer adds the label `test:macos`, for a change that touches git, processes or files, where Linux and macOS behave differently. A pull request can be merged when the job `check`, which sums up the others, is green. A new push to the branch cancels the run of the previous commit.

The times on the largest inputs are measured apart, on a quiet machine, before a release:

```
make performance
```

## Tests

- A fix for a defect comes with a test that fails without the fix.
- Tests need no network: a repository used by a test is created by the test.
- Everything except the model is deterministic and is tested without a model.

## Rules for the code

- Code, comments, docstrings, messages and tests are in English.
- A comment says why a choice was made. Where it fixes a measured defect, it reports the measure.
- Code, comments, docstrings, messages and test names do not refer to requirement codes, to sections of other documents or to documents outside this repository. Write the rule in full instead.
- A message, an exception or a log line never contains text from the corpus, from the question or from the model. About a document it says type, path, line and column.
- Source files carry no license header.
- A package imports another package only where the table in `tests/test_architecture.py` admits it.
- The line coverage of each package listed in the `Makefile` stays at 90% or more.

## License of contributions

Factai is licensed under the [Apache License 2.0](LICENSE). As section 5 of the license states, a contribution you submit for inclusion in Factai is licensed under the same terms, with no additional terms or conditions. By opening a pull request you confirm that you have the right to submit your contribution under this license.

For now Factai asks for neither a contributor license agreement (CLA) nor a Developer Certificate of Origin sign-off (DCO). Before the first contribution from outside the maintainers is merged, the maintainers decide whether to ask for one, write the rule here and say so in that pull request.
