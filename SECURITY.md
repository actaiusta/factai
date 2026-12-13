# Security

## What counts as a vulnerability

A vulnerability is a case where Factai breaks one of these guarantees:

- **A secret that Factai recognizes stays in Factai.** It is not sent to the model, printed, logged, or written to its store or to a file. A vulnerability includes a secret of a recognized kind that is missed because of how it is written, for example next to non-ASCII letters, and a text recorded before it is obscured.
- **A document whose secret detection fails or does not finish is withheld whole.** It is neither shown nor sent.
- **No code of the analysed repository runs.** For example, no git command applies a filter or a hook configured by that repository.
- **No file outside the corpus is read.** No symbolic link is followed, and no path leaves the root of the repository.

A dependency, in a version Factai accepts, that makes one of these guarantees fail through a known vulnerability or a compromised release is a vulnerability too. The fix is a patch version of Factai that excludes those versions of the dependency. Report it to that project as well.

## What is not a vulnerability

These are known limits of Factai. Report them as feature requests, if at all:

- **A secret in a form Factai does not recognize:** a password written in a sentence, a token format it does not know, or a value you do not want to send that is not a secret. Recognizing a new format is a feature: give the name of the format and a link to its public description, never a real value.
- **The model follows an instruction written in the text it reads**, as long as nothing outside the corpus is read or run.
- **A delimiter imitated with characters Factai does not compare**, for example letters from another alphabet that look alike.
- **What Factai says about a withheld part:** the path of the document, the number and kind of the withheld parts, and how many lines each holds. For a private key, this tells roughly its size, never its text.
- **The provider of a hosted model sees the text that is read.** To keep it on your machine, use a local model.
- **A file built to defeat Factai is not read**, for example a name that would add lines to the prompt, a file too large to read, or a detection that does not finish. The coverage of the answer says so.

If you are not sure, report privately: a maintainer moves the report to a public issue when it is not a vulnerability.

## Reporting

Report a vulnerability privately with GitHub private vulnerability reporting: open the Security tab of this repository and choose "Report a vulnerability". Do not open a public issue.

## Disclosure

A vulnerability is published together with its fix, in a security advisory, at the latest 90 days after the report.

## Supported versions

Fixes are released as a patch version of the latest minor version. Earlier minor versions do not receive fixes.
