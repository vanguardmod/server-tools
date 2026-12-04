# CLAUDE.md — server-tools

Utilities and helper applications for VanguardMod server administrators (see README.md).

## Session end rule
Before ending any session: if there are uncommitted changes or unpushed commits, commit them to a branch named wip/<short-topic>-<YYYYMMDD> and push it. Never leave work only on the local machine.
