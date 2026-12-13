<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/actaiusta/factai/main/docs/assets/factai-lockup-color-on-dark.svg">
    <img src="https://raw.githubusercontent.com/actaiusta/factai/main/docs/assets/factai-lockup-color-on-light.svg" alt="Factai" width="360">
  </picture>
</p>

<p align="center"><strong>Privacy-oriented Knowledge Versioning System</strong></p>

Factai builds knowledge about a repository versioned with git, such as code, documentation or notes, and keeps it tied to the version of the text it comes from. Every piece of knowledge is anchored to the lines it was read from, it stops being presented as true when those lines change, and the secrets it recognizes in the text never leave Factai.

Version 0.1.0, a public preview, is the first step: a command-line tool that answers questions about the repository. A language model reads the parts of the repository you point it to, and Factai keeps only the claims it can anchor to the text the model was shown. Each claim comes with the file and the lines it rests on, so you can check it in a few seconds. What Factai cannot anchor it does not present as an answer: it tells you what is missing and where to read next. Commands, options and JSON fields can still change between minor versions.

Before anything is sent to the model, Factai hides the secrets it recognizes, such as keys, tokens and passwords. With a model running on your machine, the text Factai reads never leaves it.

## Quick start

Install Factai and set a model, as described below. Then, in a git repository:

```bash
factai map                                         # the folders, documents and units Factai sees
factai ask "<your question>" --from <unit> --plan  # what would be sent, without sending it
factai ask "<your question>" --from <unit>         # the answer, anchored to the text
```

## What 0.1.0 supports

- **Files:** Python, divided into functions, classes and methods; Markdown, divided into sections; any other text file as a whole.
- **Models:** Anthropic, OpenAI and Gemini, or a model on your machine through a service compatible with OpenAI, such as Ollama or llama.cpp.
- **Secrets:** such as private keys, the tokens of common services, passwords and keys assigned in code and configuration, credentials in addresses and headers.
- **Questions:** one lens, `investigate`, which answers a question starting from the units you give.
- **Systems:** Linux and macOS, with Python 3.11 to 3.13.

## An example

The question behind [CVE-2018-18074](https://nvd.nist.gov/vuln/detail/CVE-2018-18074): after a redirect from https to http on the same host, does [requests](https://github.com/psf/requests) send the `Authorization` header? Here it is asked of requests at `v2.19.1`, the last version before the fix, with `gemini-3.5-flash-lite`, the model Factai 0.1.0 was evaluated with. requests is public code: with private code, a model on your machine keeps the text there.

A question starts from one or more units, the functions, classes and sections that `factai map` lists. Here it starts from `rebuild_auth`:

```bash
$ git switch --detach v2.19.1
$ factai ask "After a redirect from https to http on the same host, does requests send the Authorization header?" --from rebuild_auth
factai ask · O-9556 · state 883caaf145fb · lens investigate 0.1.0 · input question · policy direct · 288/5,576 tokens · gemini:gemini-3.5-flash-lite
Question   After a redirect from https to http on the same host, does requests send the Authorization header?
From       requests/sessions.py::SessionRedirectMixin.rebuild_auth

[F-a8d1] answers · reading
    When a request is redirected, the SessionRedirectMixin.rebuild_auth method checks if the Authorization header is present in the prepared request headers.
    ↳ requests/sessions.py:239       if 'Authorization' in headers:
[F-5419] answers · reading
    If the hostname changes during a redirect, the Authorization header is removed from the prepared request headers.
    ↳ requests/sessions.py:245-246   if (original_parsed.hostname != redirect_parsed.hostname):
                                     (control line 239)
[F-a357] answers · reading
    After a redirect from https to http on the same host, the hostnames of the original request and the redirect are equal.
    → (model, not verified · O-9556) The condition to delete the Authorization header due to a hostname change is false, so requests does not strip the Authorization header for this reason.
    ↳ requests/sessions.py:245-246   if (original_parsed.hostname != redirect_parsed.hostname):
                                     (control line 239)

Coverage   1 of 1 starting point read · 1 unit read in full · 895 never shown · 3 excluded
```

Each **finding** (`F-…`) is a claim anchored to the lines the model read: you can check it without opening the file. Under an anchor, the **control lines** are the lines that decide whether the cited text runs, here the `if` on line 239: `factai why F-5419#1` shows them with the anchor. What the model deduces from a finding, after `→`, is shown as its deduction and is not verified. The `Coverage` line says what the model was shown and what it was not: one unit read in full, 895 units never shown, 3 documents excluded. Here the anchored lines show the flaw: at `v2.19.1` the header is removed only when the host name changes.

Findings are kept, and each one is valid as long as the text it was read from does not change. At `v2.20.0`, the version that fixes the flaw:

```bash
$ git switch --detach v2.20.0
$ factai status
State      bd840450c0d1
Archive    ~/.local/share/factai/corpora/64667178a6121930
Documents  85 · markdown 8 · python 35 · text 42 · excluded 3 (lockfile 1, not_for_reading 1, too_large 1) · not readable 0 · not documents 2 (binary 2)
Knowledge  valid 0 · decayed 3 · pending 0
           F-a8d1  changed: requests/sessions.py::SessionRedirectMixin.rebuild_auth
           F-5419  changed: requests/sessions.py::SessionRedirectMixin.rebuild_auth
           F-a357  changed: requests/sessions.py::SessionRedirectMixin.rebuild_auth
```

The three findings are decayed: `rebuild_auth` changed, and Factai no longer presents them as true. The same happens when a file is edited and not committed. Asking again:

```bash
$ factai ask "After a redirect from https to http on the same host, does requests send the Authorization header?" --from rebuild_auth
factai ask · O-afe5 · state bd840450c0d1 · lens investigate 0.1.0 · input question · policy direct · 256/5,576 tokens · gemini:gemini-3.5-flash-lite
Question   After a redirect from https to http on the same host, does requests send the Authorization header?
From       requests/sessions.py::SessionRedirectMixin.rebuild_auth

[F-fbfa] answers · reading
    When an Authorization header is present and the method should_strip_auth returns true for the old and new URLs, requests deletes the Authorization header during a redirect.
    ↳ requests/sessions.py:255   if 'Authorization' in headers and self.should_strip_auth(response.request.url, url):
    ↳ requests/sessions.py:258   del headers['Authorization']
                                 (control line 255)

Coverage   1 of 1 starting point read · 1 unit read in full · 1,040 never shown · 3 excluded
```

The decision has moved to `should_strip_auth`, which the model was not shown, and the model wrote nothing about it. Asking from it:

```bash
$ factai ask "When is the Authorization header removed on a redirect?" --from should_strip_auth
factai ask · O-d6de · state bd840450c0d1 · lens investigate 0.1.0 · input question · policy direct · 266/5,582 tokens · gemini:gemini-3.5-flash-lite
Question   When is the Authorization header removed on a redirect?
From       requests/sessions.py::SessionRedirectMixin.should_strip_auth

[F-c066] answers · reading
    The Authorization header is removed on a redirect if the hostname of the old URL is different from the hostname of the new URL.
    ↳ requests/sessions.py:122-123   if old_parsed.hostname != new_parsed.hostname:
[F-af35] answers · reading
    The Authorization header is removed on a redirect if the scheme of the old URL does not match the scheme of the new URL and the hostname check does not allow keeping it.
    ↳ requests/sessions.py:132       return old_parsed.port != new_parsed.port or old_parsed.scheme != new_parsed.scheme
                                     (control lines 122, 128, 129)
[F-fa01] answers · reading
    The Authorization header is removed on a redirect if the port of the old URL does not match the port of the new URL and the hostname check does not allow keeping it.
    ↳ requests/sessions.py:132       return old_parsed.port != new_parsed.port or old_parsed.scheme != new_parsed.scheme
                                     (control lines 122, 128, 129)

Coverage   1 of 1 starting point read · 1 unit read in full · 1,040 never shown · 3 excluded
```

The last two findings name the exception loosely, as a "hostname check". Their control lines give it exactly: lines 128 and 129 keep the header on an upgrade from http to https on the standard ports, and only there. A redirect from https to http changes the scheme, so at `v2.20.0` the header is removed.

### What to do with a pending claim

A claim that Factai cannot anchor to the text the model was shown is **pending**. It is not an answer: it is a lead. `factai findings --pending` lists the pending claims, grouped by what they need:

| Need | What it means | What to do |
|---|---|---|
| `show <unit>` | the cited text is in a unit the model was not shown | ask again `--from` that unit; with `over budget`, the unit did not fit in what was left of the budget: start from it alone |
| `precise_quote` | the cited text appears in several places of what was shown | see the claim and its citations with `factai why A-…` and read the unit with `factai show`, or ask from a smaller unit |
| `source` | no citation, or a citation that cannot be found in the repository | treat the claim as unsupported: the model wrote it without the text that shows it |

A pending claim stays in the list as long as the text its question read does not change, even when a later question anchors the same claim.

## Installing

Factai runs on Linux and macOS, with Python 3.11 to 3.13 and `git`; Windows is not supported yet. Install it with [pipx](https://pipx.pypa.io) or [uv](https://docs.astral.sh/uv/), with the extra of the model provider you use:

```bash
pipx install "factai[anthropic]"        # or factai[openai], factai[gemini]
uv tool install "factai[anthropic]"
```

A model served on your own machine needs no extra: `pipx install factai`.

## Configuring a model

The model is set in `~/.config/factai/config.yml`. A model on your machine, through any service compatible with the OpenAI chat completions interface, such as [Ollama](https://ollama.com) or llama.cpp:

```yaml
version: 1
model:
  provider: local
  name: qwen2.5-coder:7b
  context_tokens: 32768       # the context the service runs the model with
  base_url: http://localhost:11434/v1
  timeout_s: 1800
```

With a local model, the text read never leaves your machine. `context_tokens` must be the context the service actually uses, not the maximum of the model: Ollama, for example, sets it with `OLLAMA_CONTEXT_LENGTH`.

A hosted model:

```yaml
version: 1
model:
  provider: anthropic         # anthropic | openai | gemini
  name: <model name>
  context_tokens: 200000      # the context of the model
```

The key is read from `ANTHROPIC_API_KEY`, `OPENAI_API_KEY` or `GEMINI_API_KEY`, and is never written to a file. For one run, `--model <provider>:<name>` chooses another model, and a variable such as `FACTAI_MODEL_CONTEXT_TOKENS` replaces a key of the file.

## Commands

| Command | What it does |
|---|---|
| `factai status` | the state of the repository, its documents and the knowledge recorded on it |
| `factai map [<where>]` | folders, documents and units, as a tree |
| `factai show <unit>` | the text of a unit, with secrets replaced |
| `factai ask "<question>" --from <unit>` | asks the model, reading the units given; `--plan` shows what would be sent |
| `factai findings` | the findings on the current state, with `--pending` and `--decayed` |
| `factai why <F-…>` | what a finding rests on: the observations, the readings, the text the model saw; `F-…#2` shows its second anchor with the control lines, `A-…` where a claim comes from, `O-…` what an observation read |
| `factai rm` | removes the data Factai keeps on the repository, or one observation |

A unit can be written as the end of its name: `Session.__init__`, `session.py::Session` and `src/client/session.py` all work. Every command takes `--format json`. Factai keeps its data in `~/.local/share/factai/`, never in the repository.

## What Factai guarantees

- A secret it recognizes does not leave Factai: not to the model, not in what it prints, records or keeps.
- A claim is published only if it is anchored to text the model was shown.
- Every reading is recorded: you can see what the model was given for each answer.
- Every absence is declared: what was not read, and why, is in the coverage of the answer.
- No git command runs code of the repository: hooks and filters it configures are not executed.

## Limits

- The provider of a hosted model sees the text that is read. To keep it on your machine, use a local model.
- A secret in a form Factai does not recognize, such as a password written in a sentence, is sent like any other text. Factai also hides example secrets written on purpose, in tests or documentation: in this version they cannot be declared public.
- The consequences the model draws from a finding, marked with `→`, are shown as the model's deductions and are not verified.
- A decayed finding is not taken up again in the new state: to know what holds there, ask the question again. Taking decayed findings up again is the next feature.
- The model can follow an instruction written in the text it reads. Factai does not stop that, but anything it publishes is still anchored, and the anchor shows the text that produced it.
- Files larger than 2 MiB and files Factai cannot read safely are not read, and the coverage says so.

## Security and contributing

To report a vulnerability, follow [SECURITY.md](https://github.com/actaiusta/factai/blob/main/SECURITY.md) and do not open a public issue. How to propose a change is in [CONTRIBUTING.md](https://github.com/actaiusta/factai/blob/main/CONTRIBUTING.md).

## License

Apache-2.0. See [LICENSE](https://github.com/actaiusta/factai/blob/main/LICENSE).