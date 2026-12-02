"""Secret stores outside the repository (R6): the Windows Credential Manager (ADR-073, ADR-077).

Named ``keystore``, not ``secrets``: the hooks refuse any path under a ``secrets/`` folder, so
that Claude Code could neither read nor maintain the code."""
