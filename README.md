# Advanced Networking Technologies (MSc)

Coursework, implementations, and experimental evaluations for the **Advanced Networking Technologies** MSc course.

## Repository Structure

This repository uses a **branch-per-assignment** workflow. The `main` branch serves as the course index, while each assignment lives in its own dedicated branch with complete source code, documentation, and experimental artifacts.

| Branch | Topic | Language / Stack | Status |
|---|---|---|---|
| `main` | Course overview and branch index | Markdown | Active |
| `assignment-1-netperf` | End-to-End Client–Server Network Performance Measurement Tool | Python 3 (stdlib), Matplotlib, NumPy | Completed |

*(Adjust the branch name above if you name it differently.)*

## Navigating Assignments

Clone the repository and check out the branch for a specific assignment:

```bash
git clone <repository-url>
cd <repository-name>
git branch -a
git checkout assignment-1-netperf
```

Each assignment branch contains its own `README.md` with architecture notes, build/run instructions, and experimental findings.
