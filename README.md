# holzkit

A Claude Code plugin with these skills:

| Skill | Use |
| --- | --- |
| `manage-workqueue` | Assigned Forgejo, GitHub or Jira tickets: triage, order, what's next. Data in `~/workqueue`. |
| `simplify-design` | Find what a spec or design does not need |
| `write-itd` | Prepare or record an important technical decision |
| `write-runbook` | Operational instructions that another person carries out |

## Install

From the git repository (its URL, or a path to a clone):

```bash
claude plugin marketplace add <repository>
claude plugin install holzkit@holzkit
```

To work on the skills, link the clone into the skills folder instead. Claude Code
then loads it in place, so an edit needs no update step, only a new session:

```bash
ln -s ~/holzkit ~/.claude/skills/holzkit
```

The skills are then called `holzkit:<skill>`. The scripts need Python 3 with PyYAML.

## Test

```bash
claude plugin validate .
for d in skills/*/scripts; do (cd "$d" && python3 -m unittest discover -p 'test_*.py'); done
```

## License

[MIT](LICENSE)
