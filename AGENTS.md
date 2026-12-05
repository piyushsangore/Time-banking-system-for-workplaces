# Time Banking System – Development Guidelines

## Agent change history and code review

- Read [AGENT_CHANGELOG.md](AGENT_CHANGELOG.md) and inspect the affected code paths before substantial changes.
- Reuse existing code where it fits. Review affected files for duplication and unnecessary complexity, verify consumers before removing code, and add focused regression tests.
- Append a dated entry for each meaningful completed change. Explain the technical decisions, verification results, any failures or gaps, and remaining manual actions. Preserve earlier entries.

## Technology Stack

- Backend: Python and Flask
- Database: MongoDB Atlas
- Frontend: HTML, CSS, Bootstrap and JavaScript
- Development environment: Windows, PowerShell, Python 3.12 and .venv

## Development Rules

1. Never directly modify the main branch.
2. Work on development or an approved feature branch.
3. Analyze existing functionality before modifying code.
4. Preserve backward compatibility wherever possible.
5. Do not remove working features without approval.
6. Follow clean coding practices and maintain modular architecture.
7. Explain important changes in simple technical language.
8. Do not expose credentials, environment variables or secret keys.
9. Never commit virtual environments or confidential files.
10. Use a separate test database for destructive or integration tests.
11. Test modified functionality before declaring a task complete.
12. Never commit, push, merge or deploy without explicit user approval.
13. Avoid unnecessary dependencies and major architectural changes.
14. Report failed tests and unresolved issues honestly.

## Workflow

For every substantial task:

1. Inspect the relevant source files.
2. Explain the existing implementation.
3. Propose an implementation plan.
4. Obtain approval.
5. Implement the approved changes.
6. Run relevant tests.
7. Show modified files and summarize the Git diff.
8. Explain how to manually verify the changes.

## Core Business Rules

- Maintain secure user authentication.
- Protect user credit balances.
- Prevent duplicate credit transfers.
- Validate task ownership and permissions.
- Preserve accurate task lifecycle states.
- Maintain database consistency.
- Never modify production database records during testing.
- Obtain explicit authorization before modifying production data.
