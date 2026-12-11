"""kg-automation repository label scheme: taxonomy loader and migration helper.

``docs/design/architecture/data/label-taxonomy.json`` is the single source of
truth; :mod:`scripts.repo_labels.taxonomy` loads and validates it and
:mod:`scripts.repo_labels.migrate` is the only tool that changes the real
repository's labels (``python3 -m scripts.repo_labels.migrate --help``).
"""
