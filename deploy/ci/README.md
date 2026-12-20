# CI with security scans (to install by hand)

`ci.yml` here is `.github/workflows/ci.yml` plus two security checks:

- a passive OWASP ZAP baseline scan of the Docker stack (report uploaded as the
  `zap-baseline-report` build artifact; FAIL-level findings fail the build), and
- a gitleaks secret scan of the whole git history (settings in `/.gitleaks.toml`).

It is kept here because the tool that pushed this branch was not allowed to change workflow
files. To switch it on, replace the workflow with this file, either on GitHub (open
`.github/workflows/ci.yml`, Edit, paste this file's contents, Commit) or locally:

    cp deploy/ci/ci.yml .github/workflows/ci.yml
    git commit -am "CI: add ZAP baseline and secret scan"
    git push

Then delete this folder.
